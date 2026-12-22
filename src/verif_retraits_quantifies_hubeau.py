"""Dossier 01, étape A — un pesticide sorti des bulletins complets d'un
département est-il encore mesuré ailleurs (contrôle de routine, bulletins
de moins de 200 paramètres) ?

Entrée : `retraits_quantifies.csv` produit par `etude_retraits_quantifies.py`.
Par défaut, seule la liste courte : au moins un dépassement figé, ou une
dernière mesure quantifiée sur au moins une installation.

Pour chaque couple (département, paramètre), UNE requête Hub'Eau
`resultats_dis` (code_departement + code_parametre, toutes dates), via
`hubeau._pages` (User-Agent du projet, pause, contrôle du compte).
On en tire, en comptes absolus (avertissement : le seuil de 200 paramètres
peut faire paraître retiré un paramètre qui reste mesuré) :

- par année : mesures, mesures avec valeur non nulle, communes ;
- après la dernière recherche en bulletin complet : mesures, dont non nulles,
  date de la dernière mesure, communes.

« Non nulle » est une heuristique (résultat numérique > 0 et alphanumérique
ne commençant pas par « < »), pas un `est_quantifie` : à relire au cas par cas.

Aucune lecture de la base. Sortie : `verif_hubeau.csv` dans le dossier.

    py -X utf8 src/verif_retraits_quantifies_hubeau.py data/etudes/retraits_quantifies_vps [--tous] [--cas 63:2094,...]
"""
import argparse
import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hubeau  # noqa: E402

CHAMPS = ("code_prelevement,date_prelevement,code_commune,code_parametre,"
          "resultat_numerique,resultat_alphanumerique")


def non_nulle(x):
    v = x.get("resultat_numerique")
    a = str(x.get("resultat_alphanumerique") or "")
    return v not in (None, 0, 0.0) and not a.strip().startswith("<")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dossier")
    ap.add_argument("--tous", action="store_true")
    ap.add_argument("--cas", help="dept:code_parametre,…")
    a = ap.parse_args()
    cas = set(a.cas.split(",")) if a.cas else None
    f = lambda s: float(s or 0)  # noqa: E731

    lignes = list(csv.DictReader(open(os.path.join(a.dossier, "retraits_quantifies.csv"),
                                      encoding="utf-8"), delimiter=";"))
    if cas:
        lignes = [r for r in lignes if f"{r['dept']}:{r['code_parametre']}" in cas]
    elif not a.tous:
        lignes = [r for r in lignes if f(r["nb_depassements"]) > 0
                  or f(r["nb_installations_derniere_mesure_quantifiee"]) > 0]

    sortie = os.path.join(a.dossier, "verif_hubeau.csv")
    faits = set()
    if os.path.exists(sortie):  # idempotent : ce qui est écrit est fait
        faits = {(r["dept"], r["code_parametre"]) for r in
                 csv.DictReader(open(sortie, encoding="utf-8"), delimiter=";")}
    cols = ["dept", "code_parametre", "libelle", "derniere_recherche_complets",
            "hubeau_mesures", "hubeau_non_nulles", "apres_retrait_mesures",
            "apres_retrait_non_nulles", "apres_retrait_communes",
            "derniere_mesure_hubeau", "derniere_non_nulle_hubeau", "par_annee"]
    neuf = not os.path.exists(sortie)
    with open(sortie, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
        if neuf:
            w.writeheader()
        for i, r in enumerate(lignes, 1):
            k = (r["dept"], r["code_parametre"])
            if k in faits:
                continue
            print(f"[{i}/{len(lignes)}] {k[0]} {k[1]} {r['libelle']}", flush=True)
            params = {"code_departement": k[0], "code_parametre": k[1], "fields": CHAMPS}
            rows = [x for page in hubeau._pages(hubeau.BASE, params) for x in page]
            retrait = r["derniere_recherche"][:10]
            an = collections.defaultdict(lambda: [0, 0, set()])
            for x in rows:
                d = x["date_prelevement"][:4]
                an[d][0] += 1
                an[d][1] += non_nulle(x)
                an[d][2].add(x.get("code_commune"))
            apres = [x for x in rows if x["date_prelevement"][:10] > retrait]
            nn = [x for x in rows if non_nulle(x)]
            w.writerow({
                "dept": k[0], "code_parametre": k[1], "libelle": r["libelle"],
                "derniere_recherche_complets": retrait,
                "hubeau_mesures": len(rows), "hubeau_non_nulles": len(nn),
                "apres_retrait_mesures": len(apres),
                "apres_retrait_non_nulles": sum(non_nulle(x) for x in apres),
                "apres_retrait_communes": len({x.get("code_commune") for x in apres}),
                "derniere_mesure_hubeau": max((x["date_prelevement"][:10] for x in rows), default=""),
                "derniere_non_nulle_hubeau": max((x["date_prelevement"][:10] for x in nn), default=""),
                "par_annee": " ".join(f"{y}:{v[0]}/{v[1]}/{len(v[2])}c"
                                      for y, v in sorted(an.items())),
            })
            fh.flush()


if __name__ == "__main__":
    main()
