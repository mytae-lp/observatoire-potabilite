# -*- coding: utf-8 -*-
"""
Bilan d'un rafraîchissement mensuel : ce que la base disait avant, ce qu'elle
dit après, département par département. **N'ouvre la base qu'en lecture.**

    python -X utf8 outils/bilan_rafraichissement.py instantane 09,23 avant.json
    python -X utf8 outils/bilan_rafraichissement.py comparer   09,23 avant.json

Écrit le 21 décembre 2026 pour l'essai qui précède le passage sur les 96
départements. Ce qu'on doit pouvoir lire avant de donner le feu vert :

  · combien de bulletins complets NOUVEAUX sont entrés, et de quand ;
  · combien sont figés — un bulletin ingéré et non figé n'est pas citable ;
  · quelles communes ont changé de statut, et dans quel sens. Un recul
    (analysée → rattachée, ou vers « non documentée ») doit valoir ZÉRO :
    c'est la garde `ingerer.serait_un_recul` qu'on vérifie ici sur pièces ;
  · combien de communes ont un bulletin plus récent qu'avant.

L'instantané garde aussi la ligne de couverture de chaque commune : c'est de
quoi rétablir l'état d'avant à la main si le bilan montrait un défaut.
"""
import json
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import duckdb  # noqa: E402
import figer  # noqa: E402

DB = os.path.join(RACINE, "data", "eau.duckdb")
RANG = {"analysee": 2, "rattachee_reseau": 1, "non_documentee": 0}


def instantane(depts):
    version = figer.version_referentiel()
    con = duckdb.connect(DB, read_only=True)
    out = {"version": version, "depts": {}}
    for d in depts:
        communes = {r[0]: {"statut": r[1], "code_prelevement": r[2],
                           "date": str(r[3]) if r[3] else None,
                           "commune_prelevement": r[4]}
                    for r in con.execute("""
            SELECT code_insee, statut, code_prelevement, date_prelevement, commune_prelevement
            FROM couverture_communes WHERE version_referentiel = ? AND dept = ?""",
                                         [version, d]).fetchall()}
        p = con.execute("""
            SELECT COUNT(*), MAX(date_prelevement) FROM prelevements
            WHERE est_complet AND LEFT(code_insee, 2) = ?""", [d]).fetchone()
        f = con.execute("""
            SELECT COUNT(*) FROM analyses_figees
            WHERE version_referentiel = ? AND LEFT(code_insee, 2) = ?""",
                        [version, d]).fetchone()
        prels = [r[0] for r in con.execute("""
            SELECT code_prelevement FROM prelevements
            WHERE est_complet AND LEFT(code_insee, 2) = ?""", [d]).fetchall()]
        out["depts"][d] = {"communes": communes, "complets": p[0],
                           "dernier": str(p[1]) if p[1] else None,
                           "figes": f[0], "prelevements": prels}
    con.close()
    return out


def comparer(depts, avant):
    apres = instantane(depts)
    if apres["version"] != avant["version"]:
        print(f"! version de référentiel différente : {avant['version']} -> "
              f"{apres['version']} — comparaison non significative")
    reculs_total = 0
    for d in depts:
        a, b = avant["depts"].get(d), apres["depts"][d]
        if a is None:
            print(f"\n{d} : absent de l'instantané d'avant")
            continue
        nouveaux = sorted(set(b["prelevements"]) - set(a["prelevements"]))
        print(f"\n=== département {d} ===")
        print(f"  bulletins complets en base : {a['complets']} -> {b['complets']} "
              f"(+{len(nouveaux)} nouveaux), dernier prélevé le {a['dernier']} -> {b['dernier']}")
        print(f"  bulletins figés            : {a['figes']} -> {b['figes']}"
              + ("" if b["figes"] - a["figes"] == len(nouveaux)
                 else "   ! l'écart ne correspond pas au nombre de nouveaux"))
        transitions, plus_recent, inchange, apparues = {}, 0, 0, 0
        for insee, cb in b["communes"].items():
            ca = a["communes"].get(insee)
            if ca is None:
                apparues += 1
                continue
            if ca["statut"] != cb["statut"]:
                cle = f"{ca['statut']} -> {cb['statut']}"
                transitions.setdefault(cle, []).append(insee)
            elif ca["date"] != cb["date"] and (cb["date"] or "") > (ca["date"] or ""):
                plus_recent += 1
            else:
                inchange += 1
        n_a = {s: sum(1 for c in a["communes"].values() if c["statut"] == s) for s in RANG}
        n_b = {s: sum(1 for c in b["communes"].values() if c["statut"] == s) for s in RANG}
        print(f"  communes (avant -> après)  : "
              + ", ".join(f"{s} {n_a[s]} -> {n_b[s]}" for s in RANG))
        print(f"  même statut, bulletin plus récent : {plus_recent}")
        print(f"  inchangées                        : {inchange}")
        if apparues:
            print(f"  communes sans ligne avant         : {apparues}")
        for cle, insees in sorted(transitions.items()):
            s0, s1 = cle.split(" -> ")
            recul = RANG[s1] < RANG[s0]
            reculs_total += len(insees) if recul else 0
            print(f"  {'! RECUL ' if recul else 'progrès '} {cle} : {len(insees)} "
                  f"(ex. {', '.join(insees[:5])})")
        if nouveaux:
            print(f"  nouveaux bulletins (5 premiers) : {', '.join(nouveaux[:5])}")
    print(f"\nreculs de statut, tous départements : {reculs_total}"
          + ("  — la garde a tenu" if reculs_total == 0 else "  — ! À EXAMINER AVANT TOUT AUTRE PASSAGE"))
    return reculs_total


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("instantane", "comparer"):
        print(__doc__)
        sys.exit(2)
    geste, depts, fichier = sys.argv[1], sys.argv[2].split(","), sys.argv[3]
    if geste == "instantane":
        s = instantane(depts)
        with open(fichier, "w", encoding="utf-8") as fh:
            json.dump(s, fh, ensure_ascii=False)
        for d, v in s["depts"].items():
            print(f"  {d} : {len(v['communes'])} communes en couverture, "
                  f"{v['complets']} bulletins complets, {v['figes']} figés, dernier {v['dernier']}")
    else:
        with open(fichier, encoding="utf-8") as fh:
            avant = json.load(fh)
        sys.exit(1 if comparer(depts, avant) else 0)


if __name__ == "__main__":
    main()
