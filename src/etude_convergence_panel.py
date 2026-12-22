"""
Les listes de paramètres d'une région convergent-elles d'une année à l'autre ?

Matériau du dossier 04 (« La liste change, pas l'eau »). Le Tarn perd 278
paramètres à la charnière 2019-2020 ; lu seul, il fait croire à un retrait. Ce
script pose la question à toute la région : chaque département avait-il sa
liste, et ont-ils ensuite la même ?

Lit les EXPORTS PUBLIÉS (`bulletins.csv`, `verdicts_XX.csv.gz`), jamais la
base : il tourne pendant un figeage, et n'importe qui peut le rejouer depuis
les fichiers téléchargeables du site.

Définitions, et elles commandent les chiffres :
- « au programme » : cherché dans au moins 50 % des bulletins complets du
  département cette année-là ;
- ressemblance de deux listes : paramètres communs / paramètres de l'une ou
  l'autre (indice de Jaccard, 1 = listes identiques) ;
- un paramètre est reconnu par son code SANDRE, à défaut par son libellé ;
- « sorti » / « entré » : au programme une année, plus l'autre. Une sortie du
  programme n'est pas toujours un zéro : le paramètre peut rester cherché
  dans moins de la moitié des bulletins.

Ce que ça ne dit pas : pourquoi. Une convergence datée n'établit pas sa cause
(CLAUDE.md §2.11).

    py -X utf8 src/etude_convergence_panel.py --exports DOSSIER \
        --depts 09,11,12,30,31,32,34,46,48,65,66,81,82 --avant 2019 --apres 2020
"""
import argparse
import csv
import itertools
import os

import duckdb

TAUX = 0.5


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exports", required=True)
    ap.add_argument("--depts", required=True)
    ap.add_argument("--avant", type=int, default=2019)
    ap.add_argument("--apres", type=int, default=2020)
    ap.add_argument("--sortie", default="data/etudes/convergence_panel")
    a = ap.parse_args()
    depts = a.depts.split(",")
    os.makedirs(a.sortie, exist_ok=True)
    con = duckdb.connect()

    con.execute(f"""
        CREATE TABLE b AS
        SELECT code_prelevement, dept, CAST(date_prelevement AS DATE) AS j,
               year(CAST(date_prelevement AS DATE)) AS an,
               CAST(nb_parametres AS INTEGER) AS nbp, code_insee
        FROM read_csv('{a.exports}/bulletins.csv', delim=';', header=true,
                      all_varchar=true)
        WHERE lower(est_complet) IN ('1', 'true')""")
    fichiers = [f"{a.exports}/verdicts_{d}.csv.gz" for d in depts]
    con.execute("""
        CREATE TABLE m AS
        SELECT b.dept, b.an, b.code_prelevement AS k, b.code_insee,
               coalesce(nullif(v.code_parametre, ''), v.libelle_parametre) AS p,
               any_value(v.libelle_parametre) AS lib,
               any_value(v.famille) AS famille,
               max(CASE WHEN lower(v.est_quantifie) IN ('1', 'true')
                        THEN 1 ELSE 0 END) AS q,
               max(CASE WHEN lower(v.depasse_applicable) IN ('1', 'true')
                        THEN 1 ELSE 0 END) AS dep
        FROM read_csv(?, delim=';', header=true, all_varchar=true) v
        JOIN b USING (code_prelevement)
        GROUP BY ALL""", [fichiers])

    # --- la taille des bulletins, année par année -------------------------
    print("Paramètres par bulletin complet (médiane ; nombre de bulletins)")
    annees = list(range(2016, 2027))
    tailles = {(d, y): (md, n) for d, y, md, n in con.execute(
        "SELECT dept, an, median(nbp), count(*) FROM b GROUP BY ALL").fetchall()}
    print("dept " + "".join(f"{y:>10}" for y in annees))
    with open(f"{a.sortie}/tailles.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["dept", "annee", "mediane_parametres", "bulletins"])
        for d in depts:
            ligne = ""
            for y in annees:
                md, n = tailles.get((d, y), (None, 0))
                ligne += f"{'—' if md is None else f'{md:.0f} ({n})':>10}"
                w.writerow([d, y, "" if md is None else md, n])
            print(f"{d:<5}{ligne}")

    # --- les listes -------------------------------------------------------
    prog = {}
    for d, y, p in con.execute(f"""
            WITH n AS (SELECT dept, an, count(DISTINCT k) n FROM m GROUP BY ALL)
            SELECT m.dept, m.an, m.p FROM m JOIN n USING (dept, an)
            GROUP BY m.dept, m.an, m.p, n.n
            HAVING count(DISTINCT m.k) >= {TAUX} * n.n""").fetchall():
        prog.setdefault((d, y), set()).add(p)

    print("\nRessemblance des listes entre départements, année par année")
    with open(f"{a.sortie}/ressemblance.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["annee", "departements", "liste_min", "liste_max",
                    "communs_a_tous", "union", "jaccard_moyen", "jaccard_min"])
        for y in annees:
            s = {d: prog[d, y] for d in depts if (d, y) in prog}
            if len(s) < 2:
                continue
            j = [jaccard(s[x], s[z]) for x, z in itertools.combinations(s, 2)]
            r = [y, len(s), min(map(len, s.values())), max(map(len, s.values())),
                 len(set.intersection(*s.values())), len(set.union(*s.values())),
                 round(sum(j) / len(j), 3), round(min(j), 3)]
            w.writerow(r)
            print(f"  {y} : {r[1]} dépts, listes de {r[2]} à {r[3]}, "
                  f"{r[4]} communs à tous sur {r[5]}, "
                  f"ressemblance moyenne {r[6]}, minimale {r[7]}")

    # --- ce qui sort et ce qui entre --------------------------------------
    print(f"\nSorties et entrées, {a.avant} → {a.apres}")
    with open(f"{a.sortie}/mouvements_{a.avant}_{a.apres}.csv", "w",
              encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["dept", "sens", "parametre", "libelle", "famille",
                    "mesures", "quantifiees", "depassements", "communes_quantifiees"])
        for d in depts:
            if (d, a.avant) not in prog or (d, a.apres) not in prog:
                print(f"  {d} : une des deux années manque")
                continue
            sort = prog[d, a.avant] - prog[d, a.apres]
            entre = prog[d, a.apres] - prog[d, a.avant]
            bilan = {}
            for sens, ens, cond in (("sort", sort, f"an <= {a.avant}"),
                                    ("entre", entre, f"an >= {a.apres}")):
                lignes = con.execute(f"""
                    SELECT p, any_value(lib), any_value(famille), count(*),
                           sum(q), sum(dep),
                           count(DISTINCT CASE WHEN q = 1 THEN code_insee END)
                    FROM m WHERE dept = ? AND {cond} AND p IN (SELECT unnest(?))
                    GROUP BY p ORDER BY 5 DESC, 1""", [d, list(ens)]).fetchall()
                for l in lignes:
                    w.writerow([d, sens, *l])
                bilan[sens] = (len(ens), sum(l[3] for l in lignes),
                               sum(l[4] for l in lignes), sum(l[5] for l in lignes),
                               sum(1 for l in lignes if l[4]))
            print(f"  {d} : {len(prog[d, a.avant])} → {len(prog[d, a.apres])} ; "
                  + " ; ".join(f"{s} {b[0]} (mesures {b[1]}, quantifiées {b[2]}, "
                               f"dépassements {b[3]}, paramètres trouvés {b[4]})"
                               for s, b in bilan.items()))


if __name__ == "__main__":
    main()
