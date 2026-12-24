# -*- coding: utf-8 -*-
"""
La page enrichie d'une substance : ce qu'elle est, d'abord ; nos chiffres, ensuite.

Deux matières, jamais mélangées :
  · les FAITS (usage, molécule, devenir, statut, santé) viennent d'une liste
    sourcée fait par fait — un fait sans source ne s'affiche pas (§2.7) ;
  · les CHIFFRES viennent des lignes figées, jamais recalculés (§8bis).

Les départements se rangent par part de communes où la substance est trouvée
PARMI celles où elle est cherchée, avec les deux termes et la LQ (§2.11). Les
communes sont données par date de prélèvement, jamais par valeur.
"""
import json
import math
import os
import re
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
for _d in (ICI, os.path.join(ICI, "..", "src"), os.path.join(ICI, "..", "site")):
    sys.path.insert(0, _d)

import build_fiche as BF        # noqa: E402
import build_site as B          # noqa: E402
import dossier_page as DP       # noqa: E402
import referencement as RF      # noqa: E402

DOSSIER = os.path.join(ICI, "..", "referentiel", "substances")

MIN_COMMUNES = 20   # en dessous, le département n'est ni classé ni colorié

CSS = """<style>
.fs{display:grid;grid-template-columns:minmax(0,1fr);gap:var(--e-7)} .fs h2{font-size:var(--t-xl);margin:0 0 var(--e-4)}
.fs p{max-width:var(--mesure)}
.fs .grille{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:var(--e-4);align-items:start}
.fs .grille+p{margin-top:var(--e-4)}
.fs .u{text-transform:none;letter-spacing:0}
.fs .bloc{background:var(--card);border:1px solid var(--line);border-radius:var(--r-md);padding:var(--e-5)}
.fs .bloc h3{font-size:var(--t-base);margin:0 0 var(--e-2)} .fs .bloc p{margin:0 0 var(--e-2);font-size:var(--t-sm)}
.fs .bloc p:last-child{margin:0}
.fs .bloc p.grand{font-family:var(--f-titre);font-size:var(--t-xl);font-weight:600;line-height:1.1;margin:0 0 var(--e-2)}
.fs sup{line-height:0} .fs sup a{text-decoration:none;font-size:var(--t-xs);padding:0 2px}
.fs .ast{text-decoration:none;font-weight:700;color:var(--ink-soft);padding:0 2px}
.fs .frise{list-style:none;margin:0;padding:0;border-left:2px solid var(--line)}
.fs .frise li{position:relative;padding:0 0 var(--e-5) var(--e-5)} .fs .frise li:last-child{padding-bottom:0}
.fs .frise li::before{content:"";position:absolute;left:-7px;top:8px;width:12px;height:12px;border-radius:50%;background:var(--eau)}
.fs .frise .fr::before{background:var(--bascule)} .fs .frise .int::before{background:var(--ink-faint)}
.fs .frise b.d{display:block} .fs .frise .ou{font-size:var(--t-sm);color:var(--ink-soft)} .fs .frise p{margin:var(--e-1) 0 0}
.fs dl.mol{display:grid;grid-template-columns:minmax(120px,220px) 1fr;margin:0}
.fs dl.mol>*{padding:var(--e-3) 0;border-bottom:1px solid var(--line-soft);margin:0} .fs dl.mol dt{color:var(--ink-soft)}
.fs .deux{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:var(--e-6);align-items:start}
.fs .deux>*{min-width:0}
.fs .carte-bloc path.nc{fill:var(--card-alt);stroke-dasharray:2 2}
.fs .leg{display:flex;flex-wrap:wrap;gap:var(--e-2) var(--e-4);font-size:var(--t-sm);color:var(--ink-soft);margin-top:var(--e-3)}
.fs .leg i{display:inline-block;width:16px;height:12px;border-radius:3px;margin-right:6px;border:1px solid var(--line)}
.fs .suite{margin-top:var(--e-5)} .fs .suite .frise{margin-top:var(--e-4)}
.fs .auj{background:var(--eau-bg);border-radius:var(--r-md);padding:var(--e-4) var(--e-5)} .fs .auj b{display:block}
.fs .somm{display:flex;flex-wrap:wrap;gap:var(--e-2);max-width:none;margin:0} .fs .somm a{border:1px solid var(--line);background:var(--card);border-radius:var(--r-pastille);padding:var(--e-2) var(--e-4);font-size:var(--t-sm);text-decoration:none}
h1,.fs h2,.fs h3{hyphens:none}
@media(max-width:600px){.accroche h1{max-width:100%} h1,.fs h2,.fs h3{hyphens:manual;overflow-wrap:break-word}}
.fs dl{min-width:0} .fs dd{min-width:0;overflow-wrap:anywhere}
.fs section{scroll-margin-top:90px}
.fs #bouge h3{margin:var(--e-5) 0 var(--e-2)}
.fs td.n,.fs th.n{text-align:right;font-variant-numeric:tabular-nums}
.fs ol.src{padding-left:var(--e-5);font-size:var(--t-sm)} .fs ol.src li{margin-bottom:var(--e-3);overflow-wrap:anywhere}
.fs blockquote{margin:var(--e-1) 0 0;color:var(--ink-soft);font-style:italic}
.fs summary{cursor:pointer;color:var(--eau);font-weight:600}
</style>"""


def charger(dossier=DOSSIER, brouillons=False):
    """Les fiches rédigées : un fichier JSON par substance, versionné.

    `libelles` : les noms sous lesquels la source publie cette MÊME substance.
    Le premier donne l'adresse de la page ; les autres y renvoient.
    `brouillon: true` : pas encore relue par Yannick, donc jamais construite.
    """
    out = []
    for n in sorted(os.listdir(dossier) if os.path.isdir(dossier) else []):
        if n.endswith(".json"):
            with open(os.path.join(dossier, n), encoding="utf-8") as fh:
                m = json.load(fh)
            if brouillons or not m.get("brouillon"):
                out.append(m)
    return out


def pages(con, version, rep, h, depts=None, slugs=(), fiches=None):
    """{slug: html} des pages enrichies, y compris les adresses en double.

    La base n'est balayée qu'UNE fois : les lignes utiles partent dans une base
    en mémoire, où deux libellés d'une même substance n'en font plus qu'un. Les
    comptes y sont refaits par `DP.repertoire`, la fonction des autres pages.
    `depts` : départements publiés, pour ne lier aucune page inexistante.
    """
    import duckdb
    par = {f["libelle"]: f for f in rep}
    fiches = [m for m in (charger() if fiches is None else fiches) if m["libelles"][0] in par]
    if not fiches:
        return {}
    principal = {l: m["libelles"][0] for m in fiches for l in m["libelles"]}
    mem = duckdb.connect()
    with tempfile.TemporaryDirectory() as d:
        def copier(nom, sql, params=()):
            p = os.path.join(d, nom + ".parquet").replace("\\", "/").replace("'", "''")
            con.execute(f"COPY ({sql}) TO '{p}' (FORMAT parquet)", list(params))
            mem.execute(f"CREATE TABLE {nom} AS SELECT * FROM read_parquet('{p}')")
        copier("verdicts_figes", "SELECT * FROM verdicts_figes WHERE version_referentiel = ? AND libelle_parametre IN ("
               + ",".join("?" * len(principal)) + ")", [version, *principal])
        copier("analyses_figees", "SELECT * FROM analyses_figees WHERE version_referentiel = ?"
               + (" AND dept IN (" + ",".join("?" * len(depts)) + ")" if depts else ""), [version, *(depts or ())])
        copier("referentiel_seuils", "SELECT * FROM referentiel_seuils")
        copier("alias_parametres", "SELECT * FROM alias_parametres")
    for l, p in principal.items():
        if l != p:
            mem.execute("UPDATE verdicts_figes SET libelle_parametre = ? WHERE libelle_parametre = ?", [p, l])

    def q(sql, lib):
        r = mem.execute(sql.replace("DEPUIS", "FROM verdicts_figes v JOIN analyses_figees a USING "
                                    "(code_prelevement, version_referentiel) WHERE v.libelle_parametre = ?"), [lib])
        cols = [c[0] for c in r.description]
        return [dict(zip(cols, x)) for x in r.fetchall()]

    calc = {f["libelle"]: f for f in DP.repertoire(mem, version)}
    out = {}
    for m in fiches:
        lib = m["libelles"][0]
        if lib not in calc:
            continue
        # La règle de famille se lit dans une vue de la base entière.
        f = dict(calc[lib], slug=par[lib]["slug"], origine_seuil=par[lib]["origine_seuil"],
                 note_seuil=m.get("note_seuil"), note_futur=m.get("note_futur"))
        if m.get("note_plus") and not m.get("libelle_a_part"):
            f["note_plus"] = m["note_plus"]
        elif m.get("note_plus"):
            part = par.get(m.get("libelle_a_part"))
            f["note_plus"] = m["note_plus"].replace("{n}", _n(part["mesures"])) if part else None
        if m.get("limite_partielle"):
            # Seule une partie des bulletins déclare une limite : le dénominateur des
            # dépassements est ce qui a été JUGÉ, pas tout ce qui a été mesuré (§2.8).
            f["jugees"] = q("SELECT COUNT(*) n DEPUIS AND v.seuil_applicable IS NOT NULL", lib)[0]["n"]
        d = q("SELECT a.dept, COUNT(DISTINCT code_insee) cherchee, COUNT(DISTINCT code_insee) "
              "FILTER (WHERE est_quantifie) trouvee, MEDIAN(lq) lq DEPUIS GROUP BY 1", lib)
        com = q("SELECT commune, code_insee, a.dept, date_prelevement, resultat_num, depasse_applicable DEPUIS "
                "AND est_quantifie QUALIFY ROW_NUMBER() OVER (PARTITION BY code_insee ORDER BY date_prelevement DESC, "
                "code_prelevement) = 1 ORDER BY date_prelevement DESC, code_insee LIMIT 15", lib)
        if m.get("bouge") and f["date_applicabilite"] and f["seuil_2016"] is not None:
            f["bouge"] = _bouge(q, f, lib)
        chemin = f'substance/{f["slug"]}.html'
        titre, desc, chapo = textes(f, m)
        fil = [("Accueil", "index.html"), ("Substances", "substances.html"), (m["nom"], None)]
        seo = dict(titre=titre, chemin=chemin, jsonld=[
            RF.substance_jsonld(m["nom"], m.get("autres_noms", []), f["cas"], titre, desc, chemin,
                                m["mis_a_jour"], list(dict.fromkeys(x["url"] for x in m["faits"] if x.get("url")))),
            RF.fil_jsonld([(n, c or chemin) for n, c in fil])])
        html = B.page(
            f'{m["nom"]} dans l\'eau du robinet',
            corps(f, m["faits"], d, com, h, m, modifie=m["mis_a_jour"],
                  voisines=[(s, n) for s, n in m.get("voisines", []) if s in slugs]),
            "substances.html", desc, version, m["mis_a_jour"], prefixe="../", formule=False,
            cle_bandeau="", sous_titre=h(chapo), fil=fil, seo=seo)
        # Un mot de plus de 20 lettres se coupe au bon endroit, sur téléphone seulement (cf. CSS).
        html = re.sub(r"(?<=<h[12]>)[^<]+", lambda t: re.sub(r"\w{21,}", lambda w: re.sub(r"(?<=\w)(?=m[ée]thane)", "&shy;", w[0]), t[0]), html)
        for defaut in RF.controler(html, chemin):
            print(f"  RÉFÉRENCEMENT {chemin} : {defaut}")
        for l in m["libelles"]:
            if l in par:
                out[par[l]["slug"]] = html
    mem.close()
    return out


def _n(x):
    return f"{x:,}".replace(",", "\u202f")


def _periode(f, de, a):
    """« entre 2016 et 2026 », ou « en 2026 » quand tout tient dans une année."""
    x, y = str(f["premiere"])[:4], str(f["derniere"])[:4]
    return f"en {x}" if x == y else f"{de} {x} {a} {y}"


def _pct(a, b):
    p = 100 * a / b if b else 0
    return "0 %" if not a else ("< 1 %" if p < 1 else f"{p:.0f} %")


class Sources:
    """Numérote les pages citées dans l'ordre d'apparition."""
    def __init__(self):
        self.ordre, self.cit = {}, {}

    def ref(self, f):
        cle = (f["source"], f["url"])
        i = self.ordre.setdefault(cle, len(self.ordre) + 1)
        if f.get("citation"):
            self.cit.setdefault(cle, []).append(f["citation"])
        return f'<sup><a href="#s{i}" aria-label="Source {i}">[{i}]</a></sup>'


def _fait(f, src, h):
    # Le signal du §2.7 reste, en discret : un astérisque, expliqué en bas de page.
    # « non établi » n'en porte pas : le texte du fait le dit lui-même.
    av = '<a class="ast" href="#ast" title="Fait non lu dans un texte officiel">*</a>' if f["fiabilite"] == "a_verifier" else ""
    return h(f["texte"]) + src.ref(f) + av


def carte(depts, h, prefixe):
    """Part des communes où la substance est trouvée, par département."""
    geo = B.geo_departements()
    par = {d["dept"]: d for d in depts}
    pts = [B.projeter(*p) for g in geo.values() for a in g["anneaux"] for p in a]
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    W = 640
    e = (W - 16) / (max(p[0] for p in pts) - x0)
    H = (max(p[1] for p in pts) - y0) * e + 16
    # Paliers propres à la substance : une échelle commune écraserait les rares.
    taux = [100 * d["trouvee"] / d["cherchee"] for d in depts if d["cherchee"] >= MIN_COMMUNES]
    haut = max(taux or [1])
    pas = next(p for p in (1, 2, 5, 10, 20) if p * 5 >= haut or p == 20)
    o = []
    for code, g in sorted(geo.items()):
        d = par.get(code)
        tr = ""
        for a in g["anneaux"]:
            l = []
            for x, y in (B.projeter(*p) for p in a):
                q = ((x - x0) * e + 8, (y - y0) * e + 8)
                if not l or abs(q[0] - l[-1][0]) + abs(q[1] - l[-1][1]) >= 1.2:   # invisible à l'écran
                    l.append(q)
            if len(l) > 3:
                tr += "M" + "L".join("%.1f,%.1f" % q for q in l) + "Z"
        if not d or d["cherchee"] < MIN_COMMUNES:
            cl, t = "nc", f'{g["nom"]} : {"non cherchée" if not d else str(d["cherchee"]) + " communes, trop peu pour un taux"}'
        else:
            p = 100 * d["trouvee"] / d["cherchee"]
            cl = "c0" if not d["trouvee"] else f"c{min(5, max(1, math.ceil(p / pas)))}"
            t = f'{g["nom"]} : trouvée dans {d["trouvee"]} communes sur {d["cherchee"]} où elle est cherchée ({_pct(d["trouvee"], d["cherchee"])})'
        o.append(f'<path class="dept {cl}" d="{tr}"><title>{h(t)}</title></path>')
    leg = '<span><i style="background:var(--pal-0)"></i>jamais quantifiée</span>'
    for k in range(1, 6):
        if (k - 1) * pas < haut:
            leg += f'<span><i style="background:var(--pal-{k})"></i>{"plus de " + str(4 * pas) if k == 5 and haut > 5 * pas else str((k - 1) * pas) + " à " + str(k * pas)} %</span>'
    leg += '<span><i style="border-style:dashed"></i>pas assez de communes</span>'
    return (f'<div class="carte-bloc"><svg viewBox="0 0 {W} {H:.0f}" role="img" aria-label="Part des communes où la substance '
            f'est trouvée, par département">{"".join(o)}</svg><div class="leg">{leg}</div></div>')


def _quand(d):
    """« 2025-06 » -> « juin 2025 » : une date connue au mois près reste au mois près."""
    a, _, m = str(d or "").partition("-")
    return f"{BF.MOIS[int(m) - 1]} {a}" if len(m) == 2 else BF._date_fr(d)


def _bouge(q, f, lib):
    """Les chiffres du déplacement d'un seuil, refaits à chaque construction :
    une prose qui les porterait serait périmée au premier rafraîchissement."""
    avant = f"a.date_prelevement < DATE '{str(f['date_applicabilite'])[:10]}'"
    entre = f"v.est_quantifie AND v.resultat_num > {f['seuil_2016']} AND v.resultat_num <= {f['seuil_2026']}"
    b = q(f"SELECT COUNT(*) FILTER (WHERE {avant}) mesures_avant, COUNT(*) FILTER (WHERE {entre}) n, "
          f"COUNT(DISTINCT code_insee) FILTER (WHERE {entre}) communes, COUNT(*) FILTER (WHERE {entre} AND {avant}) n_avant, "
          f"COUNT(*) FILTER (WHERE {entre} AND NOT {avant}) n_apres, "
          f"COUNT(*) FILTER (WHERE v.est_quantifie AND v.resultat_num > {f['seuil_2026']}) au_dessus, "
          # Le total déclaré est plus petit que cette seule substance : il ne la compte donc
          # pas, c'est de l'arithmétique et non une supposition. Compte minimal, dit comme tel.
          f"COUNT(*) FILTER (WHERE hors1) n_hors, COUNT(*) FILTER (WHERE hors1 AND a.somme_pesticides_declaree <= {TOTAL_PESTICIDES} "
          f"AND a.somme_pesticides_declaree + v.resultat_num > {TOTAL_PESTICIDES}) n_total DEPUIS"
          .replace("hors1", f"{_HORS} AND NOT {avant}"), lib)[0]
    b["cas"] = [c for cote, sens in ((avant, "DESC"), (f"NOT {avant}", "ASC")) for c in
                q("SELECT commune, code_insee, date_prelevement, resultat_num, seuil_applicable, depasse_applicable DEPUIS "
                  f"AND v.est_quantifie AND v.resultat_num > {f['seuil_2016']} AND {cote} "
                  f"ORDER BY date_prelevement {sens}, code_prelevement LIMIT 4", lib)]
    b["cas"].sort(key=lambda c: c["date_prelevement"])
    # La même installation, presque la même mesure, de part et d'autre de la date.
    jour = str(f["date_applicabilite"])[:10]
    b["paire"] = q("WITH t AS (SELECT code_installation_amont ins, nom_installation_amont nom, commune, code_insee, "
                   f"date_prelevement j, resultat_num x DEPUIS AND {entre} AND code_installation_amont IS NOT NULL) "
                   "SELECT a.nom, a.commune, a.code_insee, a.j ja, a.x xa, b.j jb, b.x xb FROM t a JOIN t b "
                   f"ON a.ins = b.ins AND a.code_insee = b.code_insee AND a.j < DATE '{jour}' AND b.j >= DATE '{jour}' "
                   "AND abs(a.x - b.x) <= 0.05 * a.x ORDER BY b.j - a.j, abs(a.x - b.x), a.ins, a.j LIMIT 1", lib)
    return b


# Limite de qualité du « total pesticides », µg/L (arrêté du 11 janvier 2007, annexe I).
TOTAL_PESTICIDES = 0.5
_HORS = "v.est_quantifie AND a.somme_pesticides_declaree IS NOT NULL AND v.resultat_num > a.somme_pesticides_declaree + 0.006"


def _section_bouge(f, m, h, lien):
    b, u, jour = f["bouge"], h(f["unite"]), BF._date_fr(f["date_applicabilite"])
    v0, v1 = BF._nb(f["seuil_2016"]), BF._nb(f["seuil_2026"])
    s = lambda n: "s" if n > 1 else ""
    o = [f'<section id="bouge"><h2>Ce qui a bougé le {jour}</h2>'
         f'<p><b>Ce n\'est pas l\'eau qui a changé ce jour-là, c\'est la valeur à laquelle on la compare.</b> '
         f'Elle est passée de {v0} à {v1} {u}. Une même mesure peut donc recevoir deux jugements, selon le jour du prélèvement.</p>'
         + (f'<p>{h(m["note_bouge"])}</p>' if m.get("note_bouge") else '') +
         f'<div class="grille"><div class="bloc"><p class="grand">{_n(b["n"])} mesures</p><p>entre {v0} et {v1} {u}, dans '
         f'{_n(b["communes"])} communes : au-dessus de l\'ancienne valeur, pas de la nouvelle.</p></div>']
    if b["mesures_avant"]:
        o.append(f'<div class="bloc"><p class="grand">{_n(b["n_avant"])} avant</p><p>prélevée{s(b["n_avant"])} avant cette date, '
                 f'donc en dépassement ce jour-là.</p></div>'
                 f'<div class="bloc"><p class="grand">{_n(b["n_apres"])} après</p><p>prélevée{s(b["n_apres"])} depuis, '
                 'donc sans dépassement. Avec l\'ancienne valeur, il y en aurait eu un.</p></div>')
    o.append(f'<div class="bloc"><p class="grand">{_n(b["au_dessus"])} mesure{s(b["au_dessus"])}</p><p>au-dessus de la nouvelle valeur aussi, '
             'avant comme après cette date.</p></div></div>')
    if not b["mesures_avant"]:
        o.append(f'<p>Aucune de nos mesures n\'est antérieure au {jour} : la comparaison avec l\'ancienne valeur est '
                 'un calcul, aucune commune n\'a vu son résultat changer de jugement.</p>')
    if b["paire"]:
        c = b["paire"][0]
        o.append(f'<h3>Même installation, deux jugements</h3><p>À {lien("commune/" + c["code_insee"] + ".html", c["commune"].title())}, '
                 f'l\'eau de l\'installation « {h(c["nom"] or "sans nom")} » contenait {BF._nb(c["xa"])} {u} le {BF._date_fr(c["ja"])} : dépassement. '
                 f'Le {BF._date_fr(c["jb"])}, elle en contenait {BF._nb(c["xb"])} : pas de dépassement.</p>')
    if b["cas"] and b["mesures_avant"]:
        o.append('<h3>Autour de la date</h3><p>Les mesures au-dessus de l\'ancienne valeur les plus proches du changement, '
                 'des deux côtés.</p><div class="tableau"><div class="tableau-defile"><table><thead><tr><th>Commune</th><th>Prélèvement</th>'
                 f'<th class="n">Mesure <span class="u">({u})</span></th><th class="n">Valeur ce jour-là</th><th>Jugement</th></tr></thead><tbody>')
        for c in b["cas"]:
            j = '<span class="etat etat--depassement">dépassement</span>' if c["depasse_applicable"] else "pas de dépassement"
            o.append(f'<tr><td>{lien("commune/" + c["code_insee"] + ".html", c["commune"].title())}</td><td>{BF._date_fr(c["date_prelevement"])}</td>'
                     f'<td class="n">{BF._nb(c["resultat_num"])}</td><td class="n">{BF._nb(c["seuil_applicable"])}</td><td>{j}</td></tr>')
        o.append('</tbody></table></div></div>')
    if f["nature"] == "vigilance":
        o.append(f'<h3>Le total des pesticides aussi</h3><p>Un métabolite classé « non pertinent » sort aussi du total des pesticides, '
                 f'qui garde une vraie limite : {BF._nb(TOTAL_PESTICIDES)} µg/L.'
                 + (f' Depuis le {jour}, dans {_n(b["n_hors"])} analyse{s(b["n_hors"])}, {h(m["le"])} dépasse à {"elle" if m["le"].startswith("la ") else "lui"} seul le total '
                    f'déclaré : ce total ne le compte donc pas. Pour {_n(b["n_total"])} d\'entre elles, le total respecte la limite, '
                    'et la dépasserait en le comptant. Ce sont des nombres minimaux : dans les autres analyses, le total ne permet pas de trancher.'
                    if b["n_hors"] and b["n_total"] else "") + '</p>')
    return "".join(o) + '</section>'


def _seuils(f, h):
    b = []
    n = DP.NATURE_EN_CLAIR.get(f["nature"], "")
    if f["seuil_2026"] is None:
        b.append('<div class="bloc"><h3>Pas de limite propre</h3><p>Aucune valeur ne s\'applique à cette substance prise seule. '
                 + (f.get("note_seuil") or "") + '</p></div>')
    else:
        if f["seuil_2016"] is not None and f["seuil_2016"] != f["seuil_2026"]:
            # Avant son reclassement, un métabolite relevait de la limite des pesticides,
            # pas d'une valeur de vigilance. Et cette limite est une extrapolation (§2.12).
            avant = "Limite de qualité des pesticides" if f["nature"] == "vigilance" else n.capitalize()
            extrapole = (" Pour les années antérieures à décembre 2020, c'est une extrapolation : le texte qui "
                         "l'applique aux métabolites date de ce mois-là." if f["famille"] == "metabolite" else "")
            b.append(f'<div class="bloc"><p class="grand">{BF._nb(f["seuil_2016"])} {h(f["unite"])}</p><p>{h(avant)} <b>avant</b> le {BF._date_fr(f["date_applicabilite"])}.{extrapole}</p></div>')
        quand = f' depuis le {BF._date_fr(f["date_applicabilite"])}' if f["date_applicabilite"] else " aujourd'hui"
        orig = ("Valeur commune à tous les pesticides, pas propre à cette substance." if f["origine_seuil"] == "regle" else "")
        quoi = "Limite affichée par une partie des bulletins seulement." if f.get("jugees") else f"{h(n.capitalize())}{quand}. {orig}"
        b.append(f'<div class="bloc"><p class="grand">{BF._nb(f["seuil_2026"])} {h(f["unite"])}</p><p>{quoi}</p></div>')
        if f.get("seuil_futur") is not None and f.get("date_futur"):
            b.append(f'<div class="bloc"><p class="grand">{BF._nb(f["seuil_futur"])} {h(f["unite"])}</p><p>À partir du {BF._date_fr(f["date_futur"])}. Déjà voté, <b>pas encore en vigueur</b>. {h(f.get("note_futur") or "")}</p></div>')
        b.append(f'<div class="bloc"><p class="grand">{_n(f["depassements"])}</p><p>dépassement{"s" if f["depassements"] > 1 else ""} à la date du prélèvement, sur {_n(f["jugees"]) + " mesures jugées, parmi " + _n(f["mesures"]) if f.get("jugees") else _n(f["mesures"]) + " mesures"}.</p></div>')
        if f["bascules"]:
            b.append(f'<div class="bloc"><p class="grand">{_n(f["bascules"])}</p><p>mesures au-dessus de l\'ancienne valeur et sous la nouvelle, dans {_n(f["communes_bascule"])} communes.</p></div>')
    return '<div class="grille">' + "".join(b) + "</div>" + (f'<p>{h(f["note_plus"])}</p>' if f.get("note_plus") else "")


def textes(f, m):
    """Titre, description et chapô — dérivés des chiffres, bornés en longueur.

    `m` : l'identité rédactionnelle de la substance (nom, le, du, titre…).
    """
    ans = f'{str(f["premiere"])[:4]}-{str(f["derniere"])[:4]}'
    q, n = _n(f["communes_quantifiee"]), _n(f["communes"])
    titre = m.get("titre") or f'{m["nom"]} dans l\'eau du robinet : limite, carte, communes'
    desc = (f'{m.get("accroche") or "Usages, statut légal, limite"} : l\'essentiel sur {m["le"]}. '
            f'On en trouve dans {q} communes sur {n} contrôlées ({ans if ans[:4] != ans[5:] else ans[:4]}). Carte.')
    chapo = (f'On a trouvé {m["du"]} dans l\'eau du robinet de {q} communes, sur {n} où la recherche '
             f'a été faite {_periode(f, "entre", "et")}.')
    return titre, desc, chapo


def corps(f, faits, depts, communes, h, m, prefixe="../", existe=lambda u: True, vitrine="",
          voisines=(), modifie=""):
    """Le corps de la page. `f` : une entrée de DP.repertoire() ; `m` : cf. `textes`."""
    Le = m["le"][0].upper() + m["le"][1:]
    le, du = h(m["le"]), h(m["du"])
    Le = h(Le)
    src, o = Sources(), [CSS, '<div class="fs">']
    a = o.append
    R = {}
    for x in faits:
        if x.get("source") and x.get("url") and x.get("texte"):
            R.setdefault(x["rubrique"], []).append(x)
    lien = lambda u, t: f'<a href="{(prefixe if existe(u) else vitrine) + u}">{h(t)}</a>'

    mot = {"reference": "référence", "vigilance": "valeur"}.get(f["nature"], "limite")
    somm = [("bref", "En bref"), *([("bouge", "Ce qui a bougé")] if f.get("bouge") else []), ("usages", "Usages"), ("droit", "Statut légal"), ("molecule", m.get("onglet_molecule") or ("Molécule" if f["famille"] != "metal" else "Élément")),
            ("nature", "Dans la nature"), ("sante", "Santé"), ("limite", mot.capitalize()), ("carte", "Carte"),
            ("communes", "Communes"), ("sources", "Sources")]
    vides = {"usages": "usage", "droit": "statut", "nature": "nature", "sante": "sante"}
    a('<nav class="somm" aria-label="Sommaire">' + "".join(f'<a href="#{i}">{t}</a>' for i, t in somm if i not in vides or R.get(vides[i])) + '</nav>')
    a(f'<section id="bref"><h2>{Le} en bref</h2>')
    for x in R.get("bref", []):
        a(f'<p>{_fait(x, src, h)}</p>')
    if R.get("aujourdhui"):
        a('<p class="auj"><b>Aujourd\'hui</b> ' + "<br>".join(_fait(x, src, h) for x in R["aujourdhui"]) + '</p>')
    a('<div class="grille">'
      f'<div class="bloc"><p class="grand">{_n(f["communes_quantifiee"])} communes</p><p>où la mesure en a trouvé au moins une fois, sur {_n(f["communes"])} où on en a cherché.</p></div>'
      f'<div class="bloc"><p class="grand">{_pct(f["quantifiees"], f["mesures"])} des mesures</p><p>en ont trouvé : {_n(f["quantifiees"])} sur {_n(f["mesures"])}, {_periode(f, "de", "à")}.</p></div>')
    a('</div></section>')
    if f.get("bouge"):
        a(_section_bouge(f, m, h, lien))

    def cartes(rub, ancre, titre, intro=""):
        if not R.get(rub):
            return
        a(f'<section id="{ancre}"><h2>{titre}</h2>{intro}<div class="grille">')
        g = {}
        for x in R[rub]:
            g.setdefault(x["cle"], []).append(x)
        for k, l in g.items():
            a(f'<div class="bloc"><h3>{h(k)}</h3>' + "".join(f'<p>{_fait(x, src, h)}</p>' for x in l) + '</div>')
        a('</div></section>')

    cartes("usage", "usages", f"Les usages {du}")

    if R.get("statut"):
        a(f'<section id="droit"><h2>{h(m["question_droit"])}</h2>')
        # Un fait « secondaire » est replié, jamais retiré.
        def frise(l):
            return '<ol class="frise">' + "".join(map(pas, sorted(l, key=lambda x: x["date"] or ""))) + "</ol>"

        def pas(x):
            c = {"France": "fr", "International": "int"}.get(x["cle"], "ue")
            d = _quand(x["date"]) + (f' → {_quand(x["date_fin"])}' if x.get("date_fin") else "")
            return (f'<li class="{c}"><b class="d">{d}</b><span class="ou">{h(x["cle"])}</span><p>{_fait(x, src, h)}</p></li>')
        a(frise([x for x in R["statut"] if not x.get("secondaire")]))
        reste = [x for x in R["statut"] if x.get("secondaire")]
        if reste:
            a(f'<details class="suite"><summary>L\'historique détaillé ({len(reste)} autre{"s" if len(reste) > 1 else ""} date{"s" if len(reste) > 1 else ""})</summary>{frise(reste)}</details>')
        a('</section>')

    a(f'<section id="molecule"><h2>{h(m["titre_molecule"]) if m.get("titre_molecule") else "La molécule : formule, masse, solubilité" if f["famille"] != "metal" else "L’élément chimique"}</h2><dl class="mol">')
    for x in R.get("molecule", []):
        a(f'<dt>{h(x["cle"])}</dt><dd>{_fait(x, src, h)}</dd>')
    deja = {x["cle"] for x in R.get("molecule", [])}
    for k, v in (("Numéro CAS", f["cas"]), ("Code SANDRE", f["code"])):
        if k not in deja:
            a(f'<dt>{k}</dt><dd>{h(v or "—")}</dd>')
    a('</dl></section>')
    cartes("nature", "nature", f"{Le} dans le sol et dans l'eau")
    cartes("sante", "sante", f"{Le} et la santé : trois registres distincts",
           '<p>Un classement européen, une étude et un avis du CIRC ne répondent pas à la même question. Aucun ne se déduit des autres.</p>')

    a(f'<section id="limite"><h2>Quelle {mot} pour {le} dans l\'eau potable ?</h2>{_seuils(f, h)}</section>')

    a(f'<section id="carte"><h2>Où trouve-t-on {du} dans l\'eau du robinet ?</h2><p>Part des communes où l\'on en a trouvé au moins une fois, <b>parmi celles où l\'on en a cherché</b>. '
      'Les laboratoires n\'ont pas tous la même finesse de mesure : un écart entre deux départements peut venir de là. « Détectable dès » donne la limite de quantification médiane.</p><div class="deux">')
    a(carte(depts, h, prefixe))
    cl = sorted((d for d in depts if d["cherchee"] >= MIN_COMMUNES and d["trouvee"]), key=lambda d: (-d["trouvee"] / d["cherchee"], d["dept"]))
    def ligne(d):
        return (f'<tr><td>{lien("departement/" + d["dept"] + ".html", B._nom_dept(d["dept"]))}</td><td class="n">{_pct(d["trouvee"], d["cherchee"])}</td>'
                f'<td class="n">{_n(d["trouvee"])} / {_n(d["cherchee"])}</td><td class="n">{BF._nb(round(d["lq"], 4)) if d["lq"] is not None else "—"}</td></tr>')
    tete = f'<thead><tr><th>Département</th><th class="n">Part</th><th class="n">Communes</th><th class="n">Détectable dès <span class="u">({h(re.sub(r"[(].*?[)]", "", f["unite"]))})</span></th></tr></thead>'
    a(f'<div><div class="tableau"><div class="tableau-defile"><table>{tete}<tbody>{"".join(map(ligne, cl[:10]))}</tbody></table></div></div>')
    if len(cl) > 10:
        a(f'<details><summary>Les {len(cl) - 10} autres départements</summary><div class="tableau"><div class="tableau-defile"><table>{tete}<tbody>{"".join(map(ligne, cl[10:]))}</tbody></table></div></div></details>')
    a('</div></div></section>')

    a(f'<section id="communes"><h2>Dernières communes où l\'on a trouvé {du}</h2><p>Par date de prélèvement, la plus récente d\'abord. Ce n\'est pas un classement. Pour la vôtre : {lien("communes.html", "chercher ma commune")}.</p>'
      f'<div class="tableau"><div class="tableau-defile"><table><thead><tr><th>Commune</th><th>Département</th><th>Prélèvement</th><th class="n">Mesure <span class="u">({h(f["unite"])})</span></th></tr></thead><tbody>')
    for c in communes[:15]:
        dep = ' <span class="etat etat--depassement">dépassement</span>' if c["depasse_applicable"] else ""
        a(f'<tr><td>{lien("commune/" + c["code_insee"] + ".html", c["commune"].title())}</td><td>{h(B._nom_dept(c["dept"]))}</td>'
          f'<td>{BF._date_fr(c["date_prelevement"])}</td><td class="n">{BF._nb(c["resultat_num"])}{dep}</td></tr>')
    a('</tbody></table></div></div></section>')

    if voisines:
        a('<section id="voisines"><h2>Substances proches</h2><p class="somm">' + "".join(lien(f"substance/{s}.html", n) for s, n in voisines) + '</p></section>')

    a('<section id="sources"><h2>Sources</h2><ol class="src">')
    for (s, u), i in src.ordre.items():
        cit = "".join(f"<blockquote>« {h(c)} »</blockquote>" for c in dict.fromkeys(src.cit.get((s, u), [])))
        a(f'<li id="s{i}"><a href="{h(u)}" rel="noopener">{h(s)}</a>' + (f'<details><summary>Extrait lu</summary>{cit}</details>' if cit else "") + '</li>')
    ast = ('<p id="ast"><b>*</b> Fait sourcé, mais que nous n\'avons pas lu dans un texte officiel.</p>'
           if any(x["fiabilite"] == "a_verifier" for l in R.values() for x in l) else "")
    maj = f' Page mise à jour le {BF._date_fr(modifie)}.' if modifie else ''
    a(f'</ol>{ast}<p>Mesures : contrôle sanitaire, Hub\'Eau.{maj}</p></section></div>')
    return "\n".join(o)
