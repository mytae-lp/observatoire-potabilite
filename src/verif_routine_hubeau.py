"""Dossier 01 — un paramètre sorti des bulletins complets est-il encore mesuré
en contrôle de routine ?

La base ne contient que des bulletins complets (> 200 paramètres). Pour chaque
couple (commune, paramètre) en dépassement listé par
`etude_retraits_depassement.py`, on demande à Hub'Eau (`resultats_dis`) toutes
les mesures du paramètre dans la commune APRÈS la date du dernier dépassement,
quel que soit le bulletin. Une requête par couple, via `hubeau._pages`
(User-Agent du projet, pause, retentatives) : quelques dizaines d'appels.

Lecture seule de la base : aucune. Entrée : le CSV des mesures en dépassement.
Sortie : `verif_routine.csv` dans le même dossier.

    py -X utf8 src/verif_routine_hubeau.py data/etudes/retraits_depassement_vps \
        --cas 08:2612,08:2977,...
"""
import argparse
import csv
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hubeau  # noqa: E402

CHAMPS = ("code_prelevement,date_prelevement,code_parametre,resultat_numerique,"
          "resultat_alphanumerique,libelle_unite,limite_qualite_parametre,"
          "conclusion_conformite_prelevement")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dossier")
    ap.add_argument("--cas", help="dept:code_parametre,… (défaut : tous)")
    a = ap.parse_args()
    cas = set(a.cas.split(",")) if a.cas else None

    src = os.path.join(a.dossier, "retraits_depassement_mesures.csv")
    ret = {(r["dept"], r["code_parametre"]): r for r in csv.DictReader(
        open(os.path.join(a.dossier, "retraits_depassement.csv"), encoding="utf-8"),
        delimiter=";")}
    couples = {}
    for r in csv.DictReader(open(src, encoding="utf-8"), delimiter=";"):
        k = (r["dept"], r["code_parametre"])
        if cas and f"{k[0]}:{k[1]}" not in cas:
            continue
        c = (k[0], k[1], r["code_insee"], r["commune"], r["libelle"])
        couples[c] = max(couples.get(c, ""), r["date_prelevement"])

    out = []
    for (dept, code, insee, commune, lib), dmax in sorted(couples.items()):
        params = {"code_commune": insee, "code_parametre": code,
                  "date_min_prelevement": dmax[:10], "fields": CHAMPS}
        rows = [x for page in hubeau._pages(hubeau.BASE, params) for x in page]
        rows = [x for x in rows if x.get("date_prelevement", "")[:10] > dmax[:10]]
        retrait = ret[(dept, code)]["derniere_recherche_complets"]
        apres = [x for x in rows if x["date_prelevement"][:10] > retrait]
        quant = [x for x in rows if x.get("resultat_numerique") not in (None, 0, 0.0)
                 and not str(x.get("resultat_alphanumerique", "")).startswith("<")]
        out.append((dept, code, lib, insee, commune, dmax[:10], retrait,
                    len(rows), len(apres),
                    max((x["date_prelevement"][:10] for x in rows), default=""),
                    len(quant),
                    " | ".join(f"{x['date_prelevement'][:10]}={x.get('resultat_alphanumerique')}"
                               for x in sorted(rows, key=lambda x: x["date_prelevement"])[-6:])))
        time.sleep(hubeau.PAUSE if hasattr(hubeau, "PAUSE") else 0.3)

    dest = os.path.join(a.dossier, "verif_routine.csv")
    with open(dest, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["dept", "code_parametre", "libelle", "code_insee", "commune",
                    "dernier_depassement", "retrait_bulletins_complets",
                    "mesures_hubeau_apres_depassement", "dont_apres_retrait",
                    "derniere_mesure_hubeau", "valeurs_non_nulles",
                    "six_dernieres_valeurs"])
        w.writerows(out)
    print(f"{len(out)} couples interrogés → {dest}")


if __name__ == "__main__":
    main()
