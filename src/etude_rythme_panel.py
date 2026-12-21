# -*- coding: utf-8 -*-
"""
Le rythme des programmes d'analyse — par vagues, et à quel pas ?

    py -X utf8 src/etude_rythme_panel.py [--db ...] [--sortie ...] [--threads 1]

Question du dossier 01 (« une conformité peut s'obtenir en cessant de
mesurer ») : les programmes d'analyse du contrôle sanitaire changent-ils par
VAGUES datées, département par département, et ces vagues ont-elles une
périodicité ? Hypothèse de Yannick : ~3 ans, ce qui évoquerait le renouvellement
des marchés pluriannuels d'analyses des ARS [REG-05].

MATÉRIAU D'ÉTUDE, pas une sortie publique. On DÉNOMBRE, on n'interprète pas.
Une périodicité observée ne dit rien de sa cause ; et une vague n'est pas une
perte d'information (cf. le Tarn, CLAUDE.md §2.11).

Méthode (lecture seule, une passe agrégée sur `mesures`) :

 1. Univers : bulletins complets (§2.3), unité = `code_prelevement`,
    département = `communes.code_departement`.
 2. Pour chaque (département, paramètre) — clé `COALESCE(code_parametre,
    libelle_norm)`, comme `v_parametre_presence_dept` — : nombre de bulletins qui
    le cherchent, première et dernière date, taux sur sa PÉRIODE ACTIVE (les
    bulletins du département entre sa première et sa dernière date). Un
    paramètre « de programme » est cherché dans ≥ SEUIL_TAUX de ces bulletins et
    sur ≥ SEUIL_BULLETINS bulletins.
 3. SORTIE = dernière date de recherche antérieure d'au moins DELAI_MOIS à la
    dernière date de bulletin complet du département. ENTRÉE = première date
    postérieure d'au moins DELAI_MOIS à la première date du département
    (sinon, tout paramètre déjà là au premier bulletin serait une « entrée »,
    et tout paramètre encore là au dernier une « non-sortie » : les bords du
    corpus ne sont pas des événements). Agrégé par (département, mois).
 4. VAGUE = un mois dont nb_sorties + nb_entrees ≥ SEUIL_VAGUE, ou deux mois
    consécutifs dont la somme l'atteint (fusion en fenêtre de 2 mois). Les mois
    retenus qui se suivent sont fusionnés en une seule vague.
 5. Pour chaque mois : combien de paramètres sortants avaient été QUANTIFIÉS au
    moins une fois dans le département, et combien ont porté un dépassement à
    la date (`verdicts_figes.depasse_applicable`, lu tel que figé : aucun
    verdict n'est recalculé ici, §8bis). Un retrait sans quantification est
    sans perte d'information (Tarn) ; un retrait qui avait trouvé quelque chose
    compte.

Limites à connaître :
 - le décompte « dépassement » ne couvre que les bulletins figés et les
   paramètres qui ont un `code_parametre` (verdicts_figes n'a pas
   `libelle_norm`). Dans un département non figé il vaut 0 sans que ce 0 soit
   une absence de dépassement : la colonne `figes_dans_dept` le dit.
 - un intervalle entre vagues mesure l'écart entre DÉBUTS de vagues successives.
 - la sortie par DERNIÈRE date et l'entrée par PREMIÈRE date supposent qu'un
   paramètre quitté ne revient pas ; un paramètre qui revient est compté une
   fois, à ses dates extrêmes. Le dénombrement ne voit pas les trous.
"""
import argparse
import csv
import datetime as dt
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402
from common import DB_PATH  # noqa: E402

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SORTIE = os.path.join(RACINE, "data", "etudes", "rythme_panel")

# Constantes de méthode — paramétrables en CLI, jamais retouchées pour faire
# passer un contrôle.
SEUIL_TAUX = 0.50        # part des bulletins de la période active
SEUIL_BULLETINS = 20     # bulletins qui cherchent le paramètre
DELAI_MOIS = 12          # écart minimal aux bords du corpus du département
SEUIL_VAGUE = 10         # nb_sorties + nb_entrees pour qu'un mois compte

# Contrôle de sanité : Tarn, décembre 2019 / janvier 2020, ~298 retraits
# (docs/CHANTIERS.md, chantier C2). Tolérance de lecture du contrôle seulement.
TARN = ("81", dt.date(2019, 12, 1), dt.date(2020, 1, 1), 298, 0.15)

TRANCHES = 6  # mois, pour l'histogramme


def charger_mouvements(con, a):
    """Une passe sur `mesures` ; tout le reste part de la table temporaire."""
    con.execute("""
        CREATE OR REPLACE TEMP TABLE t_bull AS
        SELECT p.code_prelevement, c.code_departement AS dept, p.date_prelevement AS d
        FROM prelevements p JOIN communes c ON c.code_insee = p.code_insee
        WHERE p.est_complet AND p.date_prelevement IS NOT NULL
          AND c.code_departement IS NOT NULL
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE t_dept AS
        SELECT dept, COUNT(*) AS nb_bull, MIN(d) AS dmin, MAX(d) AS dmax
        FROM t_bull GROUP BY dept
    """)
    # Cumul des bulletins par (dept, date) : permet de compter les bulletins
    # d'une période active sans jointure par intervalle.
    con.execute("""
        CREATE OR REPLACE TEMP TABLE t_cum AS
        SELECT dept, d,
               SUM(n) OVER (PARTITION BY dept ORDER BY d) AS c_le,
               SUM(n) OVER (PARTITION BY dept ORDER BY d) - n AS c_lt
        FROM (SELECT dept, d, COUNT(*) AS n FROM t_bull GROUP BY dept, d)
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE t_param AS
        SELECT b.dept,
               COALESCE(m.code_parametre, m.libelle_norm) AS cle_param,
               ANY_VALUE(m.code_parametre)                 AS code_parametre,
               COUNT(DISTINCT m.code_prelevement)          AS nb_cherche,
               MIN(b.d)                                    AS premiere,
               MAX(b.d)                                    AS derniere,
               BOOL_OR(COALESCE(m.est_quantifie, FALSE))   AS a_quantifie
        FROM mesures m JOIN t_bull b ON b.code_prelevement = m.code_prelevement
        WHERE COALESCE(m.code_parametre, m.libelle_norm) IS NOT NULL
        GROUP BY 1, 2
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE t_prog AS
        SELECT t.*, dd.dmin, dd.dmax,
               (cf.c_le - cd.c_lt) AS nb_bull_actif,
               t.nb_cherche * 1.0 / NULLIF(cf.c_le - cd.c_lt, 0) AS taux_actif
        FROM t_param t
        JOIN t_dept dd ON dd.dept = t.dept
        JOIN t_cum cd ON cd.dept = t.dept AND cd.d = t.premiere
        JOIN t_cum cf ON cf.dept = t.dept AND cf.d = t.derniere
        WHERE t.nb_cherche >= {int(a.seuil_bulletins)}
          AND t.nb_cherche * 1.0 / NULLIF(cf.c_le - cd.c_lt, 0) >= {float(a.seuil_taux)}
    """)
    # Dépassements figés, lus tels quels. Peut ne pas exister / être vide.
    figes = con.execute("""
        SELECT COUNT(*) FROM information_schema.tables
        WHERE table_name = 'verdicts_figes'""").fetchone()[0]
    # Une seule version de référentiel : celle qui porte le plus de bulletins
    # figés (la version de production). Mélanger les versions ferait l'OU de
    # verdicts rendus contre des grilles différentes.
    version = con.execute("""
        SELECT version_referentiel FROM analyses_figees
        GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1""").fetchone()
    version = version[0] if version else ""
    print(f"  version de référentiel lue : {version or '(aucune)'}")
    if figes:
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE t_dep AS
            SELECT b.dept, v.code_parametre AS cle_param,
                   BOOL_OR(COALESCE(v.depasse_applicable, FALSE)) AS a_depasse,
                   COUNT(DISTINCT v.code_prelevement)             AS nb_figes
            FROM verdicts_figes v JOIN t_bull b ON b.code_prelevement = v.code_prelevement
            WHERE v.code_parametre IS NOT NULL
              AND v.version_referentiel = '{version}'
            GROUP BY 1, 2
        """)
    else:
        con.execute("CREATE OR REPLACE TEMP TABLE t_dep (dept VARCHAR, cle_param VARCHAR, "
                    "a_depasse BOOLEAN, nb_figes BIGINT)")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE t_figes_dept AS
        SELECT b.dept, COUNT(DISTINCT f.code_prelevement) AS nb_figes
        FROM analyses_figees f JOIN t_bull b ON b.code_prelevement = f.code_prelevement
        WHERE f.version_referentiel = '{version}'
        GROUP BY 1
    """) if con.execute("SELECT COUNT(*) FROM information_schema.tables "
                        "WHERE table_name='analyses_figees'").fetchone()[0] else \
        con.execute("CREATE OR REPLACE TEMP TABLE t_figes_dept (dept VARCHAR, nb_figes BIGINT)")

    d = int(a.delai_mois)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE t_mouv AS
        WITH ev AS (
            SELECT p.dept, DATE_TRUNC('month', p.derniere)::DATE AS mois,
                   1 AS sortie, 0 AS entree, p.a_quantifie,
                   COALESCE(x.a_depasse, FALSE) AS a_depasse
            FROM t_prog p LEFT JOIN t_dep x ON x.dept = p.dept AND x.cle_param = p.cle_param
            WHERE p.derniere <= p.dmax - INTERVAL {d} MONTH
            UNION ALL
            SELECT p.dept, DATE_TRUNC('month', p.premiere)::DATE,
                   0, 1, FALSE, FALSE
            FROM t_prog p
            WHERE p.premiere >= p.dmin + INTERVAL {d} MONTH
        )
        SELECT dept, mois,
               SUM(sortie)::BIGINT AS nb_sorties,
               SUM(entree)::BIGINT AS nb_entrees,
               COUNT(*) FILTER (WHERE sortie = 1 AND a_quantifie)::BIGINT
                                   AS nb_sortants_quantifies,
               COUNT(*) FILTER (WHERE sortie = 1 AND a_depasse)::BIGINT
                                   AS nb_sortants_avec_depassement
        FROM ev GROUP BY dept, mois
    """)


def vagues_depuis(mouv, seuil):
    """mouv : {dept: {mois: (sorties, entrees, quant, dep)}} → liste de vagues."""
    def mois_suivant(m):
        return dt.date(m.year + (m.month == 12), m.month % 12 + 1, 1)

    sortie = []
    for dept, mois_tab in mouv.items():
        tot = {m: v[0] + v[1] for m, v in mois_tab.items()}
        retenus = set()
        for m, t in tot.items():
            if t >= seuil:
                retenus.add(m)
            s = mois_suivant(m)
            if t + tot.get(s, 0) >= seuil:      # fenêtre glissante de 2 mois
                # seuls les mois qui portent un mouvement sont retenus : un mois
                # vide accolé à un gros mois n'est pas une vague de deux mois.
                retenus.update(x for x in (m, s) if tot.get(x, 0) > 0)
        ordre = sorted(retenus)
        groupes, cur = [], []
        for m in ordre:
            if cur and m == mois_suivant(cur[-1]):
                cur.append(m)
            else:
                if cur:
                    groupes.append(cur)
                cur = [m]
        if cur:
            groupes.append(cur)
        for g in groupes:
            v = [mois_tab.get(m, (0, 0, 0, 0)) for m in g]
            sortie.append({
                "dept": dept, "mois_debut": g[0], "mois_fin": g[-1],
                "nb_mois": len(g),
                "nb_sorties": sum(x[0] for x in v),
                "nb_entrees": sum(x[1] for x in v),
                "nb_sortants_quantifies": sum(x[2] for x in v),
                "nb_sortants_avec_depassement": sum(x[3] for x in v),
            })
    sortie.sort(key=lambda r: (r["dept"], r["mois_debut"]))
    return sortie


def ecart_mois(a, b):
    return (b.year - a.year) * 12 + (b.month - a.month)


def ecrire_csv(chemin, entetes, lignes):
    with open(chemin, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", quotechar='"')
        w.writerow(entetes)
        for r in lignes:
            w.writerow(list(r))


def quartiles(xs):
    q = statistics.quantiles(xs, n=4, method="inclusive") if len(xs) >= 2 else [xs[0]] * 3
    return q


def main():
    ap = argparse.ArgumentParser(description="rythme des vagues de programme")
    ap.add_argument("--db", default=DB_PATH)
    ap.add_argument("--sortie", default=SORTIE)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--seuil-taux", type=float, default=SEUIL_TAUX)
    ap.add_argument("--seuil-bulletins", type=int, default=SEUIL_BULLETINS)
    ap.add_argument("--delai-mois", type=int, default=DELAI_MOIS)
    ap.add_argument("--seuil-vague", type=int, default=SEUIL_VAGUE)
    a = ap.parse_args()

    t0 = time.time()
    os.makedirs(a.sortie, exist_ok=True)
    con = duckdb.connect(a.db, read_only=True)
    try:
        con.execute(f"SET threads={int(a.threads)}")
        charger_mouvements(con, a)
        nb_dept, nb_bull = con.execute(
            "SELECT COUNT(*), SUM(nb_bull) FROM t_dept").fetchone()
        nb_prog = con.execute("SELECT COUNT(*) FROM t_prog").fetchone()[0]
        figes = dict(con.execute("SELECT dept, nb_figes FROM t_figes_dept").fetchall())
        lignes = con.execute("""
            SELECT m.dept, m.mois, m.nb_sorties, m.nb_entrees,
                   m.nb_sortants_quantifies, m.nb_sortants_avec_depassement
            FROM t_mouv m ORDER BY 1, 2""").fetchall()
    finally:
        con.close()

    mouv = {}
    for dept, mois, s, e, q, dp in lignes:
        mouv.setdefault(dept, {})[mois] = (s, e, q, dp)

    ecrire_csv(os.path.join(a.sortie, "mouvements_mensuels.csv"),
               ["dept", "mois", "nb_sorties", "nb_entrees",
                "nb_sortants_quantifies", "nb_sortants_avec_depassement",
                "figes_dans_dept"],
               [(d, m.isoformat(), s, e, q, dp, figes.get(d, 0))
                for d, m, s, e, q, dp in lignes])

    vagues = vagues_depuis(mouv, a.seuil_vague)
    ecrire_csv(os.path.join(a.sortie, "vagues.csv"),
               ["dept", "mois_debut", "mois_fin", "nb_mois", "nb_sorties",
                "nb_entrees", "nb_sortants_quantifies",
                "nb_sortants_avec_depassement", "figes_dans_dept"],
               [(v["dept"], v["mois_debut"].isoformat(), v["mois_fin"].isoformat(),
                 v["nb_mois"], v["nb_sorties"], v["nb_entrees"],
                 v["nb_sortants_quantifies"], v["nb_sortants_avec_depassement"],
                 figes.get(v["dept"], 0)) for v in vagues])

    par_dept = {}
    for v in vagues:
        par_dept.setdefault(v["dept"], []).append(v)
    intervalles = []
    for dept, vs in sorted(par_dept.items()):
        for v1, v2 in zip(vs, vs[1:]):
            intervalles.append((dept, v1["mois_debut"].isoformat(),
                                v2["mois_debut"].isoformat(),
                                ecart_mois(v1["mois_debut"], v2["mois_debut"])))
    ecrire_csv(os.path.join(a.sortie, "intervalles.csv"),
               ["dept", "vague_precedente", "vague_suivante", "intervalle_mois"],
               intervalles)

    # --- RESUME.md --------------------------------------------------------
    n2 = sum(1 for vs in par_dept.values() if len(vs) >= 2)
    iv = [r[3] for r in intervalles]
    out = []
    p = out.append
    p(f"# Rythme des vagues de programme — {dt.date.today().isoformat()}")
    p("")
    p(f"Base : `{a.db}` — {nb_dept} départements, {nb_bull} bulletins complets.")
    p(f"Paramètres de programme retenus : {nb_prog} couples (département, paramètre).")
    p(f"Constantes : taux ≥ {a.seuil_taux}, bulletins ≥ {a.seuil_bulletins}, "
      f"délai aux bords {a.delai_mois} mois, vague ≥ {a.seuil_vague} mouvements.")
    p("")
    p(f"- départements avec ≥ 1 vague : {len(par_dept)}")
    p(f"- départements avec ≥ 2 vagues : {n2}")
    p(f"- vagues au total : {len(vagues)} ; intervalles : {len(iv)}")
    if iv:
        q1, med, q3 = quartiles(iv)
        p(f"- intervalle (mois, début à début) : médiane {med:g}, "
          f"quartiles {q1:g} / {q3:g}, min {min(iv)}, max {max(iv)}")
        dans = sum(1 for x in iv if 30 <= x <= 42)
        p(f"- part des intervalles entre 30 et 42 mois : {dans}/{len(iv)} "
          f"({100.0 * dans / len(iv):.1f} %)")
        p("")
        p("Histogramme (tranches de 6 mois) :")
        p("```")
        haut = max(iv) // TRANCHES + 1
        for k in range(haut):
            lo, hi = k * TRANCHES, (k + 1) * TRANCHES - 1
            n = sum(1 for x in iv if lo <= x <= hi)
            p(f"{lo:>3}-{hi:<3} mois | {'#' * n} {n}")
        p("```")
    else:
        p("- aucun intervalle : aucun département n'a deux vagues dans ce corpus.")
    p("")
    # Contrôle Tarn
    dept, m1, m2, attendu, tol = TARN
    vt = [v for v in par_dept.get(dept, [])
          if v["mois_debut"] <= m2 and v["mois_fin"] >= m1]
    if vt:
        v = vt[0]
        ok = abs(v["nb_sorties"] - attendu) <= tol * attendu
        p(f"## Contrôle Tarn ({dept}) : {'OK' if ok else 'ÉCART'}")
        p(f"Vague {v['mois_debut']} → {v['mois_fin']} : {v['nb_sorties']} sorties "
          f"(attendu ~{attendu} ±{int(tol * 100)} %), {v['nb_entrees']} entrées, "
          f"{v['nb_sortants_quantifies']} sortants quantifiés au moins une fois, "
          f"{v['nb_sortants_avec_depassement']} avec dépassement figé "
          f"({figes.get(dept, 0)} bulletins figés dans le département).")
        tarn_ok = ok
    else:
        p(f"## Contrôle Tarn ({dept}) : ÉCART")
        p("Aucune vague trouvée en décembre 2019 / janvier 2020. "
          f"Mois du Tarn au plus fort : "
          f"{sorted(mouv.get(dept, {}).items(), key=lambda kv: -kv[1][0])[:3]}")
        tarn_ok = False
    p("")
    p("Matériau d'étude : il décrit ce qu'on a choisi de chercher, jamais la "
      "qualité de l'eau. Une périodicité n'établit pas sa cause.")
    resume = "\n".join(out)
    with open(os.path.join(a.sortie, "RESUME.md"), "w", encoding="utf-8") as f:
        f.write(resume + "\n")

    print(resume)
    print(f"\ndurée : {time.time() - t0:.1f} s — écrit dans {a.sortie}")
    return 0 if tarn_ok else 0


if __name__ == "__main__":
    sys.exit(main())
