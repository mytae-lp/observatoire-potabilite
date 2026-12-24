# -*- coding: utf-8 -*-
"""
Un lot de pages de substance, de la liste à l'aperçu. Lancé en LOCAL.

    py -X utf8 outils/lot_substances.py --etat
    py -X utf8 outils/lot_substances.py --preparer 5          # ou --substances "Arsenic,Cuivre"
        → des agents remplissent un fichier par substance (consigne versionnée)
    py -X utf8 outils/lot_substances.py --verifier            # extraits et nombres, contre l'original
    py -X utf8 outils/lot_substances.py --integrer            # vers referentiel/substances/, en brouillon
    py -X utf8 outils/lot_substances.py --apercu [--ouvrir]   # pages locales, contrôles
    py -X utf8 outils/lot_substances.py --valider             # lève le brouillon, APRÈS l'accord de Yannick

Rien ici ne construit ni ne publie le site. Le serveur n'est que lu. Le dossier
de travail (`data/etudes/`, hors git) garde les originaux cités.
"""
import argparse
import csv
import datetime
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

RACINE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.chdir(RACINE)
for _d in ("sortie", "src", "site", "tests"):
    sys.path.insert(0, os.path.join(RACINE, _d))
FICHES = "referentiel/substances"
LOTS = "data/etudes/substances_enrichies/lots"
APERCU = "site/apercu"
RUBRIQUES = {"bref", "aujourdhui", "usage", "statut", "molecule", "nature", "sante"}


def lire(p):
    with open(p, encoding="utf-8-sig") as fh:
        return json.load(fh)


def ecrire(p, d):
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)


def fiches():
    return {os.path.basename(p)[:-5]: lire(p) for p in sorted(glob.glob(FICHES + "/*.json"))}


def liste():
    """Les substances à traiter, les plus souvent en dépassement d'abord."""
    import dossier_page as DP
    faites = {l for d in fiches().values() for l in d["libelles"]}
    longs = {l for _s, l, _o in DP.publiables()}
    en_cours = {r["substance"] for _d, l in lots() for r in l}
    with open("referentiel/identite_substances.csv", encoding="utf-8-sig") as fh:
        meres = {r["libelle_norm"] for r in csv.DictReader(fh, delimiter=";") if r["molecule_mere"]}
    out = []
    with open(FICHES + "/_liste.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            r["libelles"] = r["libelles_source"].split("|")
            r["slug"] = DP.slug(r["substance"])
            r["metabolite"] = r["famille"] == "metabolite" or r["substance"] in meres
            r["etat"] = ("faite" if faites & set(r["libelles"]) else
                         "dossier long" if longs & set(r["libelles"]) else
                         "en cours" if r["substance"] in en_cours else
                         "à trancher" if len(r["libelles"]) > 1 else "à faire")
            out.append(r)
    return sorted(out, key=lambda r: (-int(r["depassements"]), -int(r["communes_trouvee"])))


def lots(nom=None, ouverts=True):
    """[(dossier, substances)] : le lot nommé, ou tous ceux qui restent à intégrer.
    Plusieurs lots peuvent être en cours à la fois."""
    out = []
    for p in sorted(glob.glob(LOTS + "/*/lot.json")):
        d = os.path.dirname(p).replace(os.sep, "/")
        l = lire(p)
        fini = all(os.path.exists(f'{FICHES}/{r["slug"]}.json') for r in l)
        if os.path.basename(d) == nom or (nom is None and not (ouverts and fini)):
            out.append((d, l))
    return out


def un_lot(nom, ouverts=True):
    l = lots(nom, ouverts)
    if len(l) != 1:
        sys.exit("préciser --lot : " + (", ".join(os.path.basename(d) for d, _l in l) or "aucun lot ne correspond"))
    return l[0]


def etat():
    L = liste()
    for e in ("faite", "en cours", "dossier long", "à trancher", "à faire"):
        l = [r["substance"] for r in L if r["etat"] == e]
        print(f"{e} ({len(l)}) : {', '.join(l[:12])}{' …' if len(l) > 12 else ''}")
    print("en brouillon :", ", ".join(k for k, d in fiches().items() if d.get("brouillon")) or "aucune")


EXTRACTION = '''
import duckdb, os, json
c = duckdb.connect(os.path.expanduser("~/observatoire-potabilite/data/eau.duckdb"), read_only=True,
                   config={"threads": 1, "memory_limit": "1500MB"})
import sys; sys.path.insert(0, os.path.expanduser("~/observatoire-potabilite/src")); sys.path.insert(0, os.path.expanduser("~/observatoire-potabilite/sortie"))
import build_fiche as BF
V = BF.version_a_publier(c)[0]
L = json.loads(%r)
q = ",".join("'" + l.replace("'", "''") + "'" for l in L)
D = %r
os.makedirs(D, exist_ok=True)
def f(n, s): c.execute(f"copy ({s}) to '{D}/{n}.parquet' (format parquet)")
f("verdicts_figes", f"select * from verdicts_figes where version_referentiel='{V}' and libelle_parametre in ({q})")
f("analyses_figees", f"select * from analyses_figees where version_referentiel='{V}'")
f("referentiel_seuils", "select * from referentiel_seuils")
f("alias_parametres", "select * from alias_parametres")
f("v_regle_famille_appliquee", f"select libelle_parametre, any_value(regle) regle from v_regle_famille_appliquee where libelle_parametre in ({q}) group by 1")
print("version", V)
'''


def preparer(n, noms):
    L = liste()
    if noms:
        par = {r["substance"].lower(): r for r in L}
        inconnus = [x for x in noms if x.lower() not in par]
        if inconnus:
            sys.exit(f"hors de la liste : {', '.join(inconnus)}")
        choix = [par[x.lower()] for x in noms]
        for r in choix:
            if r["etat"] in ("faite", "en cours"):   # un « dossier long » se refait si on le nomme
                sys.exit(f'{r["substance"]} : {r["etat"]}')
    else:
        # Au plus deux métabolites par lot : le grand public cherche d'abord les autres.
        choix = []
        for r in L:
            if r["etat"] == "à faire" and len(choix) < n and not (
                    r["metabolite"] and sum(c["metabolite"] for c in choix) >= 2):
                choix.append(r)
    jour = datetime.date.today().isoformat()
    k = len(glob.glob(f"{LOTS}/{jour}-*")) + 1
    d = f"{LOTS}/{jour}-{k}"
    for r in choix:
        os.makedirs(f'{d}/src_{r["slug"]}')
    identites = {}
    with open("referentiel/identite_substances.csv", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            identites[r["libelle_norm"]] = r
    ecrire(f"{d}/lot.json", [dict(slug=r["slug"], substance=r["substance"], libelles=r["libelles"],
                                  codes=r["codes"], famille=r["famille"],
                                  identite=identites.get(r["substance"])) for r in choix])
    # Les chiffres du serveur, lus et rapatriés ; seul le lot y est extrait.
    dist = f"/tmp/obs_lot_{jour}_{k}"
    libs = json.dumps([l for r in choix for l in r["libelles"]] + [l for f in fiches().values() for l in f["libelles"] if f.get("brouillon")])
    subprocess.run(["ssh", "observatoire", "nice -n 15 timeout 500 ~/venv/bin/python -X utf8 -"],
                   input=(EXTRACTION % (libs, dist)).encode(), check=True)
    os.makedirs(f"{d}/donnees")
    subprocess.run(["scp", "-q", f"observatoire:{dist}/*.parquet", f"{d}/donnees/"], check=True)
    subprocess.run(["ssh", "observatoire", f"rm -r {dist}"], check=True)
    print(f"lot : {RACINE.replace(os.sep, '/')}/{d}")
    for r in choix:
        print(f'  {r["slug"]}.json  ←  {r["substance"]} (SANDRE {r["codes"]}, {r["famille"]}), originaux dans src_{r["slug"]}/')


def _nz(t):
    t = unicodedata.normalize("NFKC", html.unescape(t)).lower().replace("\u00ad", "")
    return re.sub(r"[^0-9a-zà-ÿα-ω]+", "", re.sub(r"-\s*\n\s*", "", t))


def _original(p):
    t = ""
    for q in {p, p + ".txt", os.path.splitext(p)[0] + ".txt"}:
        if os.path.isfile(q) and not q.endswith(".pdf"):
            with open(q, encoding="utf-8", errors="ignore") as fh:
                t += fh.read() + " "
    return t + re.sub(r"(?s)<[^>]+>", " ", t)


def verifier(nom=None):
    """Ce qui bloque : un fait non sourcé ou un extrait introuvable. Un nombre
    du texte introuvable dans l'original est signalé, à relire à la main."""
    bloque = 0
    for d, r in [(d, r) for d, l in lots(nom, nom is None) for r in l]:
        p = f'{d}/{r["slug"]}.json'
        if not os.path.exists(p):
            print(f'== {r["slug"]} : PAS RENDU')
            bloque += 1
            continue
        f = lire(p)
        print(f'== {r["slug"]} : {len(f["faits"])} faits, '
              f'{sum(x["fiabilite"] == "a_verifier" for x in f["faits"])} à astérisque')
        manque = [k for k in ("libelles", "nom", "le", "du", "question_droit", "titre", "accroche") if not f.get(k)]
        if manque or f.get("libelles") != r["libelles"] or len(f.get("titre", "")) > 60:
            print("   BLOQUE identité :", manque or "libelles ou titre")
            bloque += 1
        for x in f["faits"]:
            t = _original(f'{d}/src_{r["slug"]}/{x.get("fichier") or "?"}')
            nt = _nz(t)
            bouts = [b for b in re.split(r"\[?…\]?|\[\.\.\.\]", x.get("citation") or "") if len(_nz(b)) > 1]
            pb = []
            if not (x.get("source") and x.get("url") and bouts) or x.get("rubrique") not in RUBRIQUES:
                pb.append("BLOQUE champ manquant")
            elif not all(_nz(b) in nt for b in bouts):
                pb.append("BLOQUE extrait introuvable")
            colle = lambda s: re.sub(r"(?<=\d)[ \u202f\u00a0](?=\d{3}\b)", "", s)
            plat = colle(t)
            nb = [n for n in re.findall(r"\d+(?:[.,]\d+)?", colle(x["texte"]))
                  if n not in plat and n.replace(",", ".") not in plat]
            if nb:
                pb.append("nombres à relire : " + ", ".join(nb))
            bloque += any(q.startswith("BLOQUE") for q in pb)
            if pb:
                print(f'   {x["rubrique"]} | {x.get("cle")} | {" ; ".join(pb)} | {x["texte"][:90]}')
    print("RIEN NE BLOQUE" if not bloque else f"{bloque} point(s) bloquant(s)")
    return bloque


def integrer(nom):
    d, lot = un_lot(nom)
    if verifier(os.path.basename(d)):
        sys.exit("intégration refusée")
    import dossier_page as DP
    noms = {f["libelles"][0]: f["nom"] for f in fiches().values()}
    L = sorted(liste(), key=lambda r: -int(r["communes_trouvee"]))
    for r in lot:
        f = lire(f'{d}/{r["slug"]}.json')
        for x in f["faits"]:
            x.pop("fichier", None)
            x["date"], x["date_fin"] = x.get("date") or "", x.get("date_fin") or ""
            if x["cle"] in ("N° CAS", "CAS"):
                x["cle"] = "Numéro CAS"
        # Substances proches : celles qui ont déjà leur page, puis la même famille.
        proches = sorted((o for o in L if o["famille"] == r["famille"] and o["substance"] != r["substance"]),
                         key=lambda o: o["etat"] != "faite")
        faits = f.pop("faits")
        f.setdefault("voisines", [[DP.slug(o["libelles"][0]), noms.get(o["libelles"][0], o["substance"])] for o in proches[:5]])
        f = {"brouillon": True, **f, "mis_a_jour": datetime.date.today().isoformat(), "faits": faits}
        ecrire(f'{FICHES}/{r["slug"]}.json', f)
        print("intégrée, en brouillon :", r["slug"])


def apercu(ouvrir, nom):
    import duckdb
    import fiche_substance as F
    import referencement as RF
    import test_sorties as T
    d, lot = un_lot(nom, ouverts=False)
    c = duckdb.connect()
    for p in glob.glob(d + "/donnees/*.parquet"):
        c.execute(f"CREATE TABLE {os.path.basename(p)[:-8]} AS SELECT * FROM read_parquet('{p}')".replace("\\", "/"))
    version = c.execute("SELECT ANY_VALUE(version_referentiel) FROM analyses_figees").fetchone()[0]
    depts = F.B.departements_publies()
    rep = F.DP.repertoire(c, version)
    dedans = {f["libelle"] for f in rep}
    du_lot = {r["libelles"][0] for r in lot}
    fs = [f for f in F.charger(brouillons=True) if f["libelles"][0] in dedans & du_lot]
    pages = F.pages(c, version, rep, F.B.h, depts, {v[0] for f in fs for v in f["voisines"]}, fs)
    os.makedirs(APERCU + "/substance", exist_ok=True)
    shutil.copytree("site/public/assets", APERCU + "/assets", dirs_exist_ok=True)
    for g in glob.glob("site/gabarits/*.css") + glob.glob("site/gabarits/*.js"):
        shutil.copy(g, APERCU + "/assets/")
    urls = []
    for slug, s in pages.items():
        s = re.sub(r'href="\.\./(?!assets/)', f'href="{RF.RACINE}', s.replace(F.B.GOATCOUNTER, ""))
        p = f"{APERCU}/substance/{slug}.html"
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(s)
        t = re.sub("<[^>]+>", " ", re.sub(r"(?s)<(script|style).*?</\1>", "", s))
        print(f'{slug} | {re.search("<title>(.*?)</title>", s)[1]} | {re.search("<p class=.chapo.*?</p>|On a trouvé.*?<", s, re.S)[0][:140]}')
        for quoi, l in (("prescription", T.prescrit(t)), ("comparaison anonyme", T.comparaison_anonyme(t))):
            for x in l:
                print("   À CORRIGER", quoi, x)
        urls.append(os.path.abspath(p))
    # Débordement à l'écran, ordinateur et téléphone.
    try:
        import pathlib
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            nav = pw.chromium.launch()
            for largeur in (1280, 390):
                pg = nav.new_page(viewport={"width": largeur, "height": 900})
                for u in urls:
                    pg.goto(pathlib.Path(u).as_uri())
                    x = pg.evaluate("document.documentElement.scrollWidth - innerWidth")
                    if x > 0:
                        print(f"   À CORRIGER débordement de {x} px à {largeur} px : {os.path.basename(u)}")
                    pg.screenshot(path=f"{d}/{os.path.basename(u)[:-5]}_{largeur}.png", full_page=True)
            nav.close()
    except ImportError:
        print("   playwright manque : débordements NON contrôlés")
    if ouvrir:
        import pathlib
        brave = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
        subprocess.Popen([brave] + [pathlib.Path(u).as_uri() for u in urls])


def valider():
    for k, f in fiches().items():
        if f.pop("brouillon", None):
            ecrire(f"{FICHES}/{k}.json", f)
            print("prête à construire :", k)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Un lot de pages de substance")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--etat", action="store_true")
    g.add_argument("--preparer", type=int, metavar="N")
    g.add_argument("--substances", help="noms de la liste, séparés par des virgules")
    for o in ("verifier", "integrer", "apercu", "valider"):
        g.add_argument("--" + o, action="store_true")
    p.add_argument("--ouvrir", action="store_true", help="avec --apercu : ouvrir dans Brave")
    p.add_argument("--lot", metavar="AAAA-MM-JJ-N", help="le lot visé, s'il y en a plusieurs en cours")
    a = p.parse_args()
    if a.etat:
        etat()
    elif a.preparer or a.substances:
        preparer(a.preparer, [x.strip() for x in (a.substances or "").split(",") if x.strip()])
    elif a.verifier:
        sys.exit(1 if verifier(a.lot) else 0)
    elif a.integrer:
        integrer(a.lot)
    elif a.apercu:
        apercu(a.ouvrir, a.lot)
    elif a.valider:
        valider()
