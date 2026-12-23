# -*- coding: utf-8 -*-
"""
Avant de lancer la recherche d'un lot : ce que les lots passés ont DÉJÀ
téléchargé et qui nomme nos substances. Rien n'est recherché ni cité ici, on
évite seulement de retélécharger et de relire en entier les textes partagés.

    py -X utf8 outils/textes_communs.py 2026-12-23-5 motifs.json

`motifs.json` : {"slug": "expression régulière"}. Écrit `<lot>/communs_<slug>.txt` :
pour chaque texte, le chemin à recopier dans `fichier`, l'adresse déjà connue, et
les passages. Un passage qui ne nomme pas la substance n'est pas une source (§2.7).
"""
import collections
import glob
import hashlib
import json
import os
import re
import sys

LOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data/etudes/substances_enrichies/lots")
MARGE, PAR_TEXTE = 260, 7
lot, motifs = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
os.chdir(LOTS)

# L'adresse d'un texte est celle que les fiches relues lui ont donnée.
urls = collections.defaultdict(collections.Counter)
for p in glob.glob("*/*.json"):
    d = json.load(open(p, encoding="utf-8-sig"))
    for x in d.get("faits", []) if isinstance(d, dict) else []:
        base = os.path.splitext(f'{os.path.dirname(p)}/src_{os.path.basename(p)[:-5]}/{x.get("fichier")}')[0]
        urls[base.replace("\\", "/")][(x.get("source"), x.get("url"))] += 1

textes = {}
for p in sorted(glob.glob("*/src_*/*")):
    p = p.replace("\\", "/")
    if p.startswith(lot + "/") or not p.endswith((".txt", ".flat")):
        continue
    t = re.sub(r"\s+", " ", open(p, encoding="utf-8", errors="ignore").read())
    cle = hashlib.md5(re.sub(r"\W+", "", t).encode()).hexdigest()
    # Parmi les copies identiques, garder celle dont on connaît l'adresse.
    if cle not in textes or (urls[os.path.splitext(p)[0]] and not urls[os.path.splitext(textes[cle][0])[0]]):
        textes[cle] = (p, t)

for slug, motif in motifs.items():
    blocs = []
    for p, t in textes.values():
        plages = []
        for m in re.finditer(motif, t, re.I):
            a, b = max(0, m.start() - MARGE), m.end() + MARGE
            if plages and a <= plages[-1][1]:
                plages[-1][1] = min(b, plages[-1][0] + 1500)
            else:
                plages.append([a, b])
        if not plages:
            continue
        s = urls[os.path.splitext(p)[0]].most_common(1)
        blocs.append((not s, f"### fichier : ../../{p}\n" + (f"source : {s[0][0][0]}\nurl : {s[0][0][1]}\n" if s else
                      "url : non enregistrée, à retrouver avant de citer\n")
                      + f"passages : {len(plages)}, dont {min(len(plages), PAR_TEXTE)} ici\n"
                      + "\n".join("- …" + t[a:b] + "…" for a, b in plages[:PAR_TEXTE])))
    blocs.sort(key=lambda b: b[0])
    with open(f"{lot}/communs_{slug}.txt", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n\n".join(b for _, b in blocs))
    print(slug, ":", len(blocs), "textes,", sum(len(b) for _, b in blocs) // 1000, "k caractères")
