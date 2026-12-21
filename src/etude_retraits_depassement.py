"""Dossier 01 — les paramètres retirés du programme d'un département alors
qu'ils y avaient été trouvés en dépassement.

Matériau d'étude, hors chaîne de publication (écrit dans data/etudes/).
Lecture seule. Reprend EXACTEMENT la sélection de `etude_rythme_panel.py`
(fonction `charger_mouvements` importée, pas recopiée) : un « retrait » est un
paramètre de programme (cherché sur ≥ 50 % des bulletins complets de sa
période active, ≥ 20 bulletins) dont la dernière recherche dans le
département précède d'au moins 12 mois la fin du corpus de ce département.

Pour chacun de ceux qui portent un dépassement figé (`depasse_applicable`,
lu tel que figé, version de référentiel de production), on écrit :

- `retraits_depassement.csv` — une ligne par (département, paramètre) :
  période de recherche, nb de bulletins, quantifications, dépassements, date
  du dernier dépassement, puis trois questions qui séparent un retrait anodin
  d'un retrait qui compte :
    * ce qui a été mesuré **après le dernier dépassement**, dans les communes
      où il a eu lieu (combien de mesures, combien quantifiées) ;
    * le même code est-il encore cherché **dans d'autres départements** après
      la date du retrait ? (retrait local ou national) ;
    * quels paramètres **entrent** au programme du département à ± 2 mois
      (un code remplacé par un autre n'est pas un retrait).
  ATTENTION : la base ne contient que des bulletins complets (> 200
  paramètres). Qu'un paramètre soit encore mesuré en contrôle de routine
  après son retrait ne se lit PAS ici : il faut interroger Hub'Eau ;
- `retraits_depassement_mesures.csv` — chaque mesure en dépassement : commune,
  installation amont, date, valeur, seuil applicable, unité ; puis, pour la
  même commune, la dernière date à laquelle le paramètre y a été mesuré, quel
  que soit le bulletin.

Aucun verdict n'est recalculé : les dépassements sont lus dans
`verdicts_figes`. Les mesures « hors complets » sont lues dans `mesures`
brutes, sans verdict (on ne compte que leur existence et leur valeur max).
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
SORTIE = os.path.join(RACINE, "data", "etudes", "retraits_depassement")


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
        d = int(a.delai_mois)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE t_ret AS
            SELECT p.dept, p.cle_param, p.code_parametre, p.premiere, p.derniere,
                   p.nb_cherche, p.nb_bull_actif, p.dmin, p.dmax
            FROM t_prog p JOIN t_dep x ON x.dept = p.dept AND x.cle_param = p.cle_param
            WHERE x.a_depasse AND p.derniere <= p.dmax - INTERVAL {d} MONTH
        """)
        # Dépassements figés de ces paramètres, dans ces départements.
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE t_dmes AS
            SELECT r.dept, r.cle_param, v.libelle_parametre, v.code_prelevement,
                   pr.date_prelevement, pr.code_insee, co.nom AS commune,
                   pr.nom_installation_amont, pr.nom_uge,
                   v.resultat_num, v.unite, v.seuil_applicable, v.grille_applicable,
                   v.attribution
            FROM t_ret r
            JOIN verdicts_figes v ON v.code_parametre = r.cle_param
                 AND v.version_referentiel = '{version}' AND v.depasse_applicable
            JOIN prelevements pr ON pr.code_prelevement = v.code_prelevement
            JOIN communes co ON co.code_insee = pr.code_insee
            WHERE co.code_departement = r.dept AND pr.est_complet
        """)
        # Mesures brutes du paramètre dans le département, tous bulletins.
        con.execute("""
            CREATE OR REPLACE TEMP TABLE t_tout AS
            SELECT r.dept, r.cle_param, pr.code_insee, pr.date_prelevement AS d,
                   pr.est_complet, m.est_quantifie, m.resultat_num
            FROM t_ret r
            JOIN mesures m ON m.code_parametre = r.cle_param
            JOIN prelevements pr ON pr.code_prelevement = m.code_prelevement
            JOIN communes co ON co.code_insee = pr.code_insee
            WHERE co.code_departement = r.dept
        """)
        par = con.execute("""
            SELECT r.dept, r.cle_param,
                   (SELECT ANY_VALUE(libelle_parametre) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS libelle,
                   r.premiere, r.derniere, r.nb_cherche, r.nb_bull_actif,
                   r.dmax,
                   (SELECT COUNT(*) FROM t_tout t WHERE t.dept=r.dept AND t.cle_param=r.cle_param
                      AND t.est_complet AND t.est_quantifie) AS nb_quantif_complets,
                   (SELECT COUNT(DISTINCT code_prelevement) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS nb_depass,
                   (SELECT COUNT(DISTINCT code_insee) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS nb_communes_depass,
                   (SELECT MAX(date_prelevement) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS dernier_depass,
                   (SELECT ANY_VALUE(unite) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS unite,
                   (SELECT MAX(resultat_num) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS max_depass,
                   (SELECT MIN(seuil_applicable) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS seuil_min,
                   (SELECT MAX(seuil_applicable) FROM t_dmes x
                     WHERE x.dept=r.dept AND x.cle_param=r.cle_param) AS seuil_max,
                   (SELECT COUNT(*) FROM t_tout t WHERE t.dept=r.dept AND t.cle_param=r.cle_param
                      AND t.code_insee IN (SELECT code_insee FROM t_dmes x
                          WHERE x.dept=r.dept AND x.cle_param=r.cle_param)
                      AND t.d > (SELECT MAX(date_prelevement) FROM t_dmes x
                          WHERE x.dept=r.dept AND x.cle_param=r.cle_param)) AS mes_apres_dernier_depass,
                   (SELECT COUNT(*) FROM t_tout t WHERE t.dept=r.dept AND t.cle_param=r.cle_param
                      AND t.est_quantifie
                      AND t.code_insee IN (SELECT code_insee FROM t_dmes x
                          WHERE x.dept=r.dept AND x.cle_param=r.cle_param)
                      AND t.d > (SELECT MAX(date_prelevement) FROM t_dmes x
                          WHERE x.dept=r.dept AND x.cle_param=r.cle_param)) AS dont_quantifiees,
                   (SELECT COUNT(DISTINCT b.dept) FROM mesures m2
                      JOIN t_bull b ON b.code_prelevement = m2.code_prelevement
                      WHERE m2.code_parametre = r.cle_param AND b.dept <> r.dept
                        AND b.d > r.derniere) AS autres_depts_cherchant_apres,
                   (SELECT STRING_AGG(DISTINCT COALESCE(a2.libelle_norm, p2.cle_param), ' | ')
                      FROM t_prog p2
                      LEFT JOIN (SELECT code_parametre, ANY_VALUE(libelle_norm) AS libelle_norm
                                 FROM mesures GROUP BY 1) a2 ON a2.code_parametre = p2.cle_param
                      WHERE p2.dept = r.dept
                        AND p2.premiere BETWEEN r.derniere - INTERVAL 2 MONTH
                                            AND r.derniere + INTERVAL 2 MONTH
                        AND p2.premiere >= p2.dmin + INTERVAL 12 MONTH) AS entrees_a_2_mois,
                   (SELECT COUNT(*) FROM t_bull b WHERE b.dept=r.dept AND b.d > r.derniere)
                      AS bull_complets_apres
            FROM t_ret r ORDER BY r.dept, r.cle_param
        """).fetchall()
        mes = con.execute("""
            SELECT x.dept, x.cle_param, x.libelle_parametre, x.commune, x.code_insee,
                   x.nom_installation_amont, x.nom_uge, x.date_prelevement,
                   x.resultat_num, x.seuil_applicable, x.unite, x.grille_applicable,
                   x.attribution, x.code_prelevement,
                   (SELECT MAX(t.d) FROM t_tout t WHERE t.dept=x.dept
                      AND t.cle_param=x.cle_param AND t.code_insee=x.code_insee)
                      AS derniere_mesure_commune
            FROM t_dmes x ORDER BY x.dept, x.cle_param, x.date_prelevement
        """).fetchall()
    finally:
        con.close()

    ecrire(os.path.join(a.sortie, "retraits_depassement.csv"),
           ["dept", "code_parametre", "libelle", "premiere_recherche",
            "derniere_recherche_complets", "nb_bulletins_cherche", "nb_bulletins_periode",
            "fin_corpus_dept", "nb_quantif_complets", "nb_depassements",
            "nb_communes_depassement", "dernier_depassement", "unite",
            "max_depassement", "seuil_applicable_min", "seuil_applicable_max",
            "mesures_apres_dernier_depass_memes_communes", "dont_quantifiees",
            "autres_depts_cherchant_apres", "entrees_meme_dept_a_2_mois",
            "bulletins_complets_apres_retrait"],
           par)
    ecrire(os.path.join(a.sortie, "retraits_depassement_mesures.csv"),
           ["dept", "code_parametre", "libelle", "commune", "code_insee",
            "installation_amont", "uge", "date_prelevement", "resultat",
            "seuil_applicable", "unite", "grille_applicable", "attribution",
            "code_prelevement", "derniere_mesure_commune"],
           mes)
    print(f"version {version} — {len(par)} retraits avec dépassement, "
          f"{len(mes)} mesures en dépassement — {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
