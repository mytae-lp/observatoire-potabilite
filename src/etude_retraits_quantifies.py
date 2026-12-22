"""Dossier 01 — pesticides retirés du programme d'un département alors qu'ils y
avaient été QUANTIFIÉS.

Matériau d'étude, hors chaîne de publication. Lecture seule.

Le programme d'analyses applicable de 2017 à 2025 (arrêté du 11/01/2007,
annexe I, colonne P2, lu sur Légifrance le 22/12/2026) ne fixe aucune liste de
pesticides : « les substances susceptibles d'être présentes doivent être
recherchées en priorité ». Le seul critère textuel est donc la présence
possible. Une substance déjà quantifiée dans une installation l'est par
construction. Ce script liste, pour chaque retrait de pesticide ou de
métabolite (sélection identique à `etude_rythme_panel.py`, importée), les
installations amont où il avait été quantifié, et ce qu'on en savait au
moment du retrait.

Aucun verdict recalculé : la quantification est `mesures.est_quantifie`, la
famille et le seuil applicable sont lus dans `verdicts_figes` (version de
production). Base : bulletins complets seulement — la vérification en routine
se fait ensuite avec `verif_routine_hubeau.py`.

Sorties (data/etudes/retraits_quantifies/) :
- `retraits_quantifies.csv` — une ligne par (dépt, paramètre) retiré et
  quantifié au moins une fois ;
- `retraits_quantifies_installations.csv` — une ligne par (dépt, paramètre,
  installation amont) : nb de mesures, nb quantifiées, dernière
  quantification, valeur max, seuil applicable, nb de dépassements.
"""
import argparse
import csv
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402
from common import DB_PATH  # noqa: E402
import etude_rythme_panel as erp  # noqa: E402

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SORTIE = os.path.join(RACINE, "data", "etudes", "retraits_quantifies")
FAMILLES = ("pesticide", "metabolite")


def ecrire(path, entetes, lignes):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(entetes)
        w.writerows(lignes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--sortie", default=SORTIE)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--seuil-taux", type=float, default=erp.SEUIL_TAUX)
    ap.add_argument("--seuil-bulletins", type=int, default=erp.SEUIL_BULLETINS)
    ap.add_argument("--delai-mois", type=int, default=erp.DELAI_MOIS)
    a = ap.parse_args()

    t0 = time.time()
    os.makedirs(a.sortie, exist_ok=True)
    con = duckdb.connect(a.db, read_only=True)
    try:
        con.execute(f"SET threads={int(a.threads)}")
        erp.charger_mouvements(con, a)
        version = con.execute("""
            SELECT version_referentiel FROM analyses_figees
            GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1""").fetchone()[0]
        fam = ",".join(f"'{f}'" for f in FAMILLES)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE t_fam AS
            SELECT code_parametre, ANY_VALUE(famille) AS famille,
                   ANY_VALUE(libelle_parametre) AS libelle
            FROM verdicts_figes
            WHERE version_referentiel = '{version}' AND famille IN ({fam})
            GROUP BY 1
        """)
        d = int(a.delai_mois)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE t_ret AS
            SELECT p.dept, p.cle_param, f.famille, f.libelle, p.premiere,
                   p.derniere, p.nb_cherche, p.dmax
            FROM t_prog p JOIN t_fam f ON f.code_parametre = p.cle_param
            WHERE p.a_quantifie AND p.derniere <= p.dmax - INTERVAL {d} MONTH
        """)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE t_inst AS
            SELECT r.dept, r.cle_param, pr.code_installation_amont AS inst,
                   ANY_VALUE(pr.nom_installation_amont) AS nom_inst,
                   COUNT(DISTINCT pr.code_insee) AS nb_communes,
                   COUNT(*) AS nb_mesures,
                   COUNT(*) FILTER (WHERE m.est_quantifie) AS nb_quantif,
                   MAX(pr.date_prelevement) FILTER (WHERE m.est_quantifie) AS derniere_quantif,
                   MAX(pr.date_prelevement) AS derniere_mesure,
                   MAX(m.resultat_num) FILTER (WHERE m.est_quantifie) AS max_quantif,
                   ANY_VALUE(m.unite) AS unite,
                   MAX(v.seuil_applicable) AS seuil_applicable,
                   COUNT(*) FILTER (WHERE v.depasse_applicable) AS nb_depass
            FROM t_ret r
            JOIN mesures m ON m.code_parametre = r.cle_param
            JOIN prelevements pr ON pr.code_prelevement = m.code_prelevement
            JOIN communes co ON co.code_insee = pr.code_insee
            LEFT JOIN verdicts_figes v ON v.code_prelevement = m.code_prelevement
                 AND v.code_parametre = m.code_parametre
                 AND v.version_referentiel = '{version}'
            WHERE pr.est_complet AND co.code_departement = r.dept
            GROUP BY 1, 2, 3
        """)
        par = con.execute("""
            SELECT r.dept, r.cle_param, r.libelle, r.famille, r.premiere, r.derniere,
                   r.nb_cherche,
                   SUM(i.nb_quantif), COUNT(*) FILTER (WHERE i.nb_quantif > 0),
                   COUNT(*), MAX(i.derniere_quantif), MAX(i.max_quantif),
                   ANY_VALUE(i.unite), MAX(i.seuil_applicable), SUM(i.nb_depass),
                   COUNT(*) FILTER (WHERE i.nb_quantif > 0
                                      AND i.derniere_quantif = i.derniere_mesure)
            FROM t_ret r JOIN t_inst i ON i.dept = r.dept AND i.cle_param = r.cle_param
            GROUP BY 1, 2, 3, 4, 5, 6, 7
            ORDER BY 1, 2
        """).fetchall()
        inst = con.execute("""
            SELECT i.dept, i.cle_param, r.libelle, i.inst, i.nom_inst, i.nb_communes,
                   i.nb_mesures, i.nb_quantif, i.derniere_quantif, i.derniere_mesure,
                   i.max_quantif, i.unite, i.seuil_applicable, i.nb_depass, r.derniere
            FROM t_inst i JOIN t_ret r ON r.dept = i.dept AND r.cle_param = i.cle_param
            WHERE i.nb_quantif > 0
            ORDER BY 1, 2, 4
        """).fetchall()
    finally:
        con.close()

    ecrire(os.path.join(a.sortie, "retraits_quantifies.csv"),
           ["dept", "code_parametre", "libelle", "famille", "premiere_recherche",
            "derniere_recherche", "nb_bulletins_cherche", "nb_quantif",
            "nb_installations_quantifiees", "nb_installations_mesurees",
            "derniere_quantif", "max_quantif", "unite", "seuil_applicable_max",
            "nb_depassements", "nb_installations_derniere_mesure_quantifiee"], par)
    ecrire(os.path.join(a.sortie, "retraits_quantifies_installations.csv"),
           ["dept", "code_parametre", "libelle", "code_installation_amont",
            "installation", "nb_communes", "nb_mesures", "nb_quantif",
            "derniere_quantif", "derniere_mesure", "max_quantif", "unite",
            "seuil_applicable", "nb_depassements", "retrait_dept"], inst)
    print(f"version {version} — {len(par)} retraits de pesticides/métabolites "
          f"quantifiés, {len(inst)} installations — {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
