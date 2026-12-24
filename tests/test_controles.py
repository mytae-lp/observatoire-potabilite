# -*- coding: utf-8 -*-
"""
Contrôle du contrôle : ce que `test_sorties.py` laisse passer, et ce qu'il bloque.

    python3 tests/test_controles.py

Écrit le 24 décembre 2026, en retirant les fausses alertes des contrôles 5 et 6.
Chaque exception ajoutée à un garde-fou est une porte : à chaque cas désormais
admis répond donc ici le cas voisin qui doit rester bloqué. Sans réseau, sans
base, sans site construit.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_sorties as T  # noqa: E402

BF = T.BF
RATES = []


def verifier(cond, msg):
    print(("  ok    " if cond else "  ECHEC ") + msg)
    if not cond:
        RATES.append(msg)


CONCL = ("Le taux de déséthyl atrazine dépasse la limite de qualité. Le charbon "
         "actif est possiblement saturé et doit être renouvelé.")
NOM = "FILTRATION+CHARBON+ CHLORATION TAUTAVEL"
REPERE = ("<p>Ce sont les repères que doit respecter une eau <b>embouteillée</b> "
          "pour porter la mention « convient à l'alimentation »</p>")


def page(corps, concl=CONCL, **champs):
    d = {"name": "Essai", "meta": [["Ressource", "FORAGE DE L'ESSAI"]],
         "official": {"concl": concl, "axes": []}, "origines": {}, **champs}
    return (f"<html><body>{corps}</body><script>\n"
            f"{BF.js_donnees({'k': d}, {})}\n</script></html>")


def prescriptions(corps, noms=(NOM,), **k):
    prose, lisible = T.prose_d_une_page("essai.html", page(corps, **k), noms)
    assert lisible, "la page d'essai doit être relisible"
    return [mot for *_, texte in prose for mot, _ in T.prescrit(texte)]


def main():
    print("\ncontrôle 5 — ce qui charge, et ce qui ne charge pas")
    for balise in ('<a href="https://www.boe.es/x">BOE</a>',
                   '<link rel="canonical" href="https://eau.yannick-mytae.fr/a.html">',
                   '<img src="photos/a.webp">', '<svg xmlns="http://www.w3.org/2000/svg">'):
        verifier(not T.chargements_distants(balise), f"admis  : {balise}")
    for balise in ('<script src="https://cdn.exemple.fr/a.js"></script>',
                   "<img alt='x' src='https://exemple.fr/a.png'>",
                   '<img srcset="https://exemple.fr/a.png 2x">',
                   '<link rel="stylesheet" href="//fonts.exemple.fr/css">',
                   '<link rel="preconnect" href="https://fonts.exemple.fr">',
                   '<iframe src="https://exemple.fr/"></iframe>',
                   '<form action="https://exemple.fr/recu" method="post">',
                   "<style>@import 'https://exemple.fr/a.css';</style>",
                   "<style>a{background:url(https://exemple.fr/a.png)}</style>"):
        verifier(T.chargements_distants(balise), f"bloqué : {balise}")

    print("\ncontrôle 5 — la mesure d'audience, et sa déclaration")
    verifier(not T.chargements_distants(T.AUDIENCE), "admise : la balise exacte")
    verifier(T.chargements_distants(T.AUDIENCE.replace("mytae-eau", "autre")),
             "bloquée : la même vers un autre compte")
    corps = open(os.path.join(T.RACINE, "site", "gabarits",
                              "mentions-legales-corps.html"), encoding="utf-8").read()
    verifier(T.audience_declaree(T.AUDIENCE, corps), "les mentions du dépôt la déclarent")
    verifier(not T.audience_declaree(T.AUDIENCE, "<p>Rien à dire.</p>"),
             "bloquée : la balise sans la mention")
    verifier(not T.audience_declaree(T.AUDIENCE, "<!-- GoatCounter --><p>Rien.</p>"),
             "bloquée : une mention que le lecteur ne voit pas")
    source = open(os.path.join(T.RACINE, "site", "build_site.py"), encoding="utf-8").read()
    verifier(all(b in source for b in T.AUDIENCE.split("async ")),
             "la balise admise est celle que le site écrit")

    print("\ncontrôle 6 — la citation de l'ARS, entière ou coupée")
    coupee = f"<h3>{BF._extrait(CONCL, 90)}</h3>"
    verifier("charbon actif" in coupee and "…" in coupee,
             "l'essai coupe bien la conclusion après le terme interdit")
    verifier(not prescriptions(coupee + f"<p>« {CONCL} »</p>"), "admise")
    verifier(prescriptions(coupee + "<p>Un filtre à charbon actif suffit.</p>"),
             "bloqué : la même matière, dans une phrase de nous")

    print("\ncontrôle 6 — les noms de la source")
    verifier(not prescriptions(f"<span>{NOM}</span>"), "admis tel que la source l'écrit")
    verifier(prescriptions(f"<p>{NOM.lower()}</p>"),
             "bloqué : les mêmes mots, dans notre casse")
    verifier(prescriptions(f"<span>{NOM}</span><p>La filtration règle cela.</p>"),
             "bloqué : une prescription à côté du nom")

    print("\ncontrôle 6 — la phrase relue sur les repères")
    verifier(not prescriptions(REPERE), "admise mot pour mot")
    verifier(prescriptions(REPERE.replace("Ce sont les repères que doit respecter",
                                          "Préférez")),
             "bloquée dès qu'elle change")
    verifier(prescriptions(REPERE + "<p>Buvez une eau embouteillée.</p>"),
             "bloqué : un conseil à côté d'elle")
    source = open(os.path.join(T.RACINE, "sortie", "build_fiche.py"),
                  encoding="utf-8").read()
    verifier('"Ce sont les repères que doit respecter une eau <b>embouteillée</b> "'
             in source, "elle est toujours celle que la fiche écrit")

    print("\ncontrôles 6 et 8 — la prose de la charge utile reste examinée")
    verifier(prescriptions("", verdict={"t": "Installez un osmoseur."}),
             "bloqué : une prescription dans le verdict")

    print("\nl'examen en parallèle voit ce que voit l'examen d'une seule fiche")
    with tempfile.TemporaryDirectory() as d:
        for i in range(450):
            corps = "<p>Rien à signaler.</p>"
            if i == 7:
                corps = "<p>Installez un osmoseur.</p>"
            if i == 230:
                corps = '<img src="https://exemple.fr/a.png">'
            if i == 449:
                corps = "<p>Ailleurs, c'est mieux.</p>"
            with open(os.path.join(d, f"{i:05d}.html"), "w", encoding="utf-8") as f:
                f.write("<p>illisible</p>" if i == 300 else page(corps))
        b, n = T.examiner_toutes(d, [NOM], 2)
        verifier((n, b["lues"], b["illisibles"]) == (450, 449, 1),
                 "450 fiches : 449 lues, 1 illisible, aucune perdue entre les lots")
        verifier({c[0] for c in b["prescrits"]} == {"00007.html"}
                 and [c[0] for c in b["distants"]] == ["00230.html"]
                 and [c[0] for c in b["anonymes"]] == ["00449.html"],
                 "chaque faute est retrouvée, sur sa fiche")

    print("\n" + "=" * 66)
    if RATES:
        print(f"{len(RATES)} ÉCHEC(S)")
        sys.exit(1)
    print("les exceptions sont étroites : chaque cas voisin reste bloqué")


if __name__ == "__main__":
    main()
