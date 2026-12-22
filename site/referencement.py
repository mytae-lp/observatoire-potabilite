# -*- coding: utf-8 -*-
"""
Le référencement : ce qu'un moteur lit et que le lecteur ne voit pas.

Une règle éditoriale tient tout : **le titre et la description n'annoncent rien
que la page ne démontre**. Ni alarme, ni promesse ; les nombres y sont ceux des
lignes figées, avec leur dénominateur (§2.8, §2.11).

Pas de balisage « FAQ » : Google n'affiche plus ces résultats depuis mai 2026.
"""
import json
import os
import re
from html import escape
from urllib.parse import quote

RACINE = "https://eau.yannick-mytae.fr/"
NOM_SITE = "Observatoire de la potabilité réglementaire"
TITRE_MAX, DESC_MIN, DESC_MAX = 60, 70, 158


def url(chemin):
    return RACINE + quote("" if chemin == "index.html" else chemin)


def fil_jsonld(fil):
    """`fil` : [(nom, chemin)], la page elle-même en dernier."""
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": url(c)}
                                for i, (n, c) in enumerate(fil, 1)]}


def substance_jsonld(nom, autres, cas, titre, description, chemin, modifie, sources):
    org = {"@type": "Organization", "name": "Éditions Mytae", "url": RACINE}
    ident = [{"@type": "PropertyValue", "propertyID": "CAS", "value": cas}] if cas else []
    return {"@context": "https://schema.org", "@type": "Article", "inLanguage": "fr",
            "headline": titre, "description": description, "mainEntityOfPage": url(chemin),
            "image": url("assets/partage.png"), "dateModified": modifie,
            "author": org, "publisher": org,
            "isPartOf": {"@type": "WebSite", "name": NOM_SITE, "url": RACINE},
            "about": {"@type": "ChemicalSubstance", "name": nom, "alternateName": autres,
                      "identifier": ident},
            "citation": sources}


def tete(seo):
    """Les balises du <head> propres à la page. `seo` : chemin, jsonld."""
    o = [f'<link rel="canonical" href="{url(seo["chemin"])}">',
         f'<meta property="og:url" content="{url(seo["chemin"])}">']
    for j in seo.get("jsonld", []):
        # « </ » ne doit jamais fermer le script depuis une donnée.
        o.append('<script type="application/ld+json">'
                 + json.dumps(j, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    return "\n".join(o)


def controler(html, chemin):
    """Les défauts mécaniques d'une page. Une liste vide vaut conforme."""
    d = []
    un = lambda m: re.findall(m, html, re.S)
    t = re.findall(r"<title>(.*?)</title>", html.split("</head>")[0], re.S)   # pas ceux des SVG
    desc = un(r'<meta name="description" content="(.*?)"')
    decode = lambda s: re.sub(r"&#x27;|&#39;", "'", s).replace("&quot;", '"').replace("&amp;", "&")
    if len(t) != 1 or len(decode(t[0])) > TITRE_MAX:
        d.append(f"titre : {len(decode(t[0])) if t else 0} caractères (max {TITRE_MAX})")
    if len(desc) != 1 or not DESC_MIN <= len(decode(desc[0])) <= DESC_MAX:
        d.append(f"description : {len(decode(desc[0])) if desc else 0} caractères ({DESC_MIN}-{DESC_MAX})")
    if len(un(r"<h1[ >]")) != 1:
        d.append("il faut un seul h1")
    if un(r'<link rel="canonical" href="(.*?)"') != [url(chemin)]:
        d.append("adresse canonique absente ou fausse")
    if not un(r'property="og:image" content="https://'):
        d.append("image de partage sans adresse complète")
    if "noindex" in html:
        d.append("noindex")
    for j in un(r'<script type="application/ld\+json">(.*?)</script>'):
        try:
            json.loads(j)
        except ValueError as e:
            d.append(f"données structurées illisibles : {e}")
    ids = set(un(r'\bid="([^"]+)"'))
    d += [f"ancre morte #{a}" for a in set(un(r'href="#([^"]+)"')) - ids]
    niveaux = [int(n) for n in un(r"<h([1-6])[ >]")]
    d += [f"saut de titre h{a} vers h{b}" for a, b in zip(niveaux, niveaux[1:]) if b > a + 1]
    return d


def seo_brief(libelle, f):
    """Titre, description et adresse d'une page de substance non enrichie."""
    long = f"{libelle} dans l'eau du robinet"
    titre = long if len(long) <= TITRE_MAX and "eau" not in re.findall(r"\w+", libelle.lower()) else libelle
    n = lambda x: f"{x:,}".replace(",", "\u202f")
    desc = (f"{libelle} : cherché dans l'eau du robinet de {n(f['communes'])} communes, quantifié dans "
            f"{n(f['communes_quantifiee'])}. À quoi ce paramètre est comparé, et depuis quand.")
    chemin = f"substance/{f['slug']}.html"
    fil = [("Accueil", "index.html"), ("Substances", "substances.html"), (libelle, chemin)]
    return dict(titre=titre, chemin=chemin, jsonld=[fil_jsonld(fil)]), desc


def plan_du_site(public, exclus=("404.html",), par_fichier=45000):
    """Écrit sitemap.xml (et ses parties) et robots.txt. Rend le nombre d'adresses.

    Pas de `lastmod` : une date fausse fait ignorer toutes les autres, et la
    date d'écriture d'un fichier n'est pas celle d'un changement de contenu.
    Une page qui se déclare copie d'une autre (canonique ailleurs) n'y entre pas.
    Les bulletins anciens (`commune/82125-….html`) non plus : ils restent
    accessibles et indexables, mais la page à présenter est celle de la commune.
    """
    adresses = []
    for d, _, fs in os.walk(public):
        for f in sorted(fs):
            c = os.path.relpath(os.path.join(d, f), public).replace(os.sep, "/")
            if not f.endswith(".html") or c in exclus:
                continue
            if c.startswith("commune/"):          # 190 000 fichiers : ne pas les lire
                if "-" not in f:
                    adresses.append(url(c))
                continue
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                m = re.search(r'<link rel="canonical" href="(.*?)"', fh.read(6000))
            if not m or m.group(1) == url(c):
                adresses.append(url(c))
    adresses.sort()
    ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    lots = [adresses[i:i + par_fichier] for i in range(0, len(adresses), par_fichier)]

    def ecrire(nom, texte):
        with open(os.path.join(public, nom), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(texte)

    def lot(l):
        return (f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset {ns}>\n'
                + "\n".join(f"<url><loc>{escape(a)}</loc></url>" for a in l) + "\n</urlset>\n")
    if len(lots) <= 1:
        ecrire("sitemap.xml", lot(adresses))
    else:
        for i, l in enumerate(lots, 1):
            ecrire(f"sitemap-{i}.xml", lot(l))
        ecrire("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex {ns}>\n'
               + "\n".join(f"<sitemap><loc>{url(f'sitemap-{i}.xml')}</loc></sitemap>"
                           for i in range(1, len(lots) + 1)) + "\n</sitemapindex>\n")
    ecrire("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {url('sitemap.xml')}\n")
    return len(adresses)
