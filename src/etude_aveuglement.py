"""Dossier 01 — cesser de VOIR sans cesser de mesurer.

Un paramètre peut rester au programme d'un département alors que la limite de
quantification (LQ) du laboratoire remonte au-dessus de la limite de qualité :
l'analyse continue, mais elle ne peut plus conclure (§2.4, §8bis.11). Ce n'est
pas un retrait, c'est un aveuglement — et il n'est visible que dans la LQ.

Pour chaque (département, paramètre pesticide ou métabolite, année), sur les
bulletins complets figés (`verdicts_figes`, version de référentiel courante) :
mesures, quantifiées, LQ médiane, part des mesures `lq_aveugle`. On signale
les passages d'une année à la suivante où :

- la part aveugle passe de < 20 % à ≥ 50 % (seuil appliqué), OU
- la LQ médiane est multipliée par ≥ 10 (fait d'instrument, même sans seuil :
  un paramètre que le référentiel ne juge pas peut perdre sa visibilité) ;

et où l'année d'avant comptait au moins une quantification (sinon on ne perd
rien qu'on voyait). Aucun verdict n'est recalculé ; rien n'est publié.
Une LQ élevée est une capacité d'instrument, jamais une négligence (§2.1).

    py -X utf8 src/etude_aveuglement.py [--db data/eau.duckdb] [--sortie data/etudes/aveuglement]
"""
import argparse
import csv
import os
import time

import duckdb

ICI = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ICI, "..", "data", "eau.duckdb")
SORTIE = os.path.join(ICI, "..", "data", "etudes", "aveuglement")
FAMILLES = ("pesticide", "metabolite")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--sortie", default=SORTIE)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--min-mesures", type=int, default=20)
    a = ap.parse_args()
    t0 = time.time()
    os.makedirs(a.sortie, exist_ok=True)
    con = duckdb.connect(a.db, read_only=True)
    try:
        con.execute(f"SET threads={int(a.threads)}")
        version = con.execute("""SELECT version_referentiel FROM analyses_figees
            GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1""").fetchone()[0]
        fam = ",".join(f"'{f}'" for f in FAMILLES)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE t_an AS
            SELECT c.code_departement AS dept, v.code_parametre,
                   ANY_VALUE(v.libelle_parametre) AS libelle,
                   ANY_VALUE(v.famille) AS famille,
                   YEAR(p.date_prelevement) AS annee,
                   COUNT(*) AS n,
                   COUNT(*) FILTER (WHERE v.est_quantifie) AS nq,
                   MEDIAN(v.lq) FILTER (WHERE v.lq > 0) AS lq_med,
                   ANY_VALUE(v.unite) AS unite,
                   MAX(v.seuil_applicable) AS seuil,
                   AVG(CASE WHEN v.lq_aveugle THEN 1.0 ELSE 0.0 END) AS part_aveugle
            FROM verdicts_figes v
            JOIN prelevements p USING (code_prelevement)
            JOIN communes c ON c.code_insee = p.code_insee
            WHERE v.version_referentiel = '{version}' AND v.famille IN ({fam})
              AND v.code_parametre IS NOT NULL
            GROUP BY 1, 2, 5
        """)
        rows = con.execute(f"""
            SELECT a.dept, a.code_parametre, a.libelle, a.famille,
                   a.annee AS annee_avant, a.n AS n_avant, a.nq AS nq_avant,
                   a.lq_med AS lq_avant, round(a.part_aveugle, 3) AS aveugle_avant,
                   b.annee AS annee_apres, b.n AS n_apres, b.nq AS nq_apres,
                   b.lq_med AS lq_apres, round(b.part_aveugle, 3) AS aveugle_apres,
                   round(b.lq_med / NULLIF(a.lq_med, 0), 1) AS facteur_lq,
                   a.unite, a.seuil
            FROM t_an a JOIN t_an b
              ON a.dept = b.dept AND a.code_parametre = b.code_parametre
             AND b.annee = a.annee + 1
            WHERE a.n >= {a.min_mesures} AND b.n >= {a.min_mesures} AND a.nq > 0
              AND ((a.part_aveugle < 0.2 AND b.part_aveugle >= 0.5)
                   OR b.lq_med >= 10 * a.lq_med)
            ORDER BY a.nq DESC, facteur_lq DESC
        """).fetchall()
        cols = [d[0] for d in con.description]
        an = con.execute("SELECT * FROM t_an ORDER BY dept, code_parametre, annee").fetchall()
        cols_an = [d[0] for d in con.description]
    finally:
        con.close()
    for nom, c, r in (("aveuglements.csv", cols, rows), ("lq_par_annee.csv", cols_an, an)):
        with open(os.path.join(a.sortie, nom), "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(c)
            w.writerows(r)
    print(f"version {version} — {len(rows)} passages à l'aveugle, "
          f"{len(an)} lignes annuelles — {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
