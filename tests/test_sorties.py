# -*- coding: utf-8 -*-
"""
Contrôle des SORTIES publiées, sans réseau.

    python3 tests/test_sorties.py [--fils N]

Les fiches sont lues UNE fois, par plusieurs processus (contrôles 5, 6 et 8).
En série, le contrôle a dépassé cinq heures le 23 décembre 2026 sur 200 675
fiches ; il n'a jamais été question d'en lire moins. Ses propres règles sont
vérifiées par `tests/test_controles.py`.

Les deux autres suites vérifient le moteur ; celle-ci vérifie ce qui sort. Un
verdict juste en base et faux à l'écran reste un verdict faux, et c'est ce
qu'un lecteur voit.

Ce qu'elle contrôle
-------------------
  1. la version publiée est celle que le référentiel produit aujourd'hui ;
  2. chaque compteur de bulletin est d'accord avec son propre détail ;
  3. toute commune couverte a sa page, et tout bulletin figé une commune ;
  4. aucun marqueur de gabarit n'est resté en place ;
  5. la vitrine ne CHARGE aucune ressource distante — un lien cliquable ou une
     adresse canonique ne chargent rien ;
  6. **aucune prose générée ne prescrit quoi que ce soit** (CLAUDE.md §2.2) ;
  7. un indéterminé n'est jamais aussi un dépassement, et un paramètre déclaré
     hors de portée du laboratoire l'est réellement (chantier C4) ;
  8. **aucune comparaison de territoire ne reste anonyme** (§2.11, chantier C5).

Ce que le contrôle 8 sait faire, et ce qu'il ne sait pas
-------------------------------------------------------
Il repère les désignations qui ne nomment rien — « ailleurs », « le
voisinage », « les grands réseaux », « plusieurs communes » — et vérifie
qu'un nom propre ou le mot « corpus » figure dans la **même phrase**. Il
constate donc qu'une zone est nommée ; il ne peut pas constater que c'est la
bonne, ni que le corpus détient ses bulletins, ni que l'effort de recherche
des deux termes est affiché. Cette relecture-là reste humaine — le contrôle
sert à ce qu'on ne l'oublie pas.

L'asymétrie du contrôle 6
-------------------------
La prose `derive` et `propose` est produite par la machine : si elle prescrit,
c'est un **échec**, et il doit bloquer. La prose `auteur` est de la main de
Yannick : si elle prescrit, c'est **signalé et non bloquant** — c'est son
texte, et la décision lui revient. Un outil qui censure son auteur ne serait
pas un garde-fou, ce serait une panne.

Suppose que `site/public/` et la fiche autonome ont été construits.
"""
import argparse
import concurrent.futures
import html
import multiprocessing
import os
import re
import sys

import duckdb

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))
sys.path.insert(0, os.path.join(RACINE, "sortie"))

import figer  # noqa: E402
import build_fiche as BF  # noqa: E402
from common import DB_PATH  # noqa: E402

PUBLIC = os.path.join(RACINE, "site", "public")
FICHE = os.path.join(RACINE, "sortie", "Resultat_Analyse_Standardise.html")

# Termes que le projet s'interdit de prononcer autrement que pour dire qu'il ne
# les prononce pas (CLAUDE.md §2.2). La liste est volontairement large : mieux
# vaut un signalement à écarter qu'une prescription qui passe.
PRESCRIPTIONS = ["osmoseur", "charbon actif", "filtration", "filtrer", "filtrez",
                 "purificateur", "adoucisseur", "carafe filtrante",
                 "eau en bouteille", "eau embouteillée", "achetez", "installez",
                 "nous recommandons", "il est conseillé", "privilégiez"]

# Une négation dans les parages retourne le sens : « aucune recommandation de
# filtration n'y figure » est le contraire d'une prescription.
NEGATIONS = ["aucun", "aucune", "jamais", "ne doit", "n'y figure", "sans",
             "interdit", "s'interdit", "ne dit rien", "ne sert à aucune"]

# Désignations de territoire qui ne nomment rien (CLAUDE.md §2.11, chantier C5).
# « Mieux que le voisinage » est invérifiable : le lecteur ne peut ni retrouver
# la zone, ni lire son effort de recherche, ni contredire la phrase. Et c'est
# d'autant plus tentant que ça ne demande aucune donnée.
COMPARAISONS_VAGUES = ["ailleurs", "voisinage", "alentours", "aux environs",
                       "les grands réseaux", "les gros réseaux",
                       "d'autres communes", "plusieurs communes",
                       "certaines communes", "les autres communes",
                       "la plupart des communes", "la plupart des réseaux",
                       "la plupart des bulletins", "beaucoup de communes",
                       "d'autres agglomérations", "d'autres territoires",
                       "d'autres secteurs", "d'autres départements",
                       "la moyenne nationale", "au niveau national",
                       "le reste de la France"]

# Emplois de ces mots qui ne sont pas des comparaisons de territoire.
# « prélevée ailleurs » est l'obligation d'affichage n° 5 du §8bis — dire où
# l'analyse a eu lieu quand elle est empruntée au réseau.
#
# « d'ailleurs » ajouté le 9 août 2026 : c'est une charnière de discours, pas
# une désignation de lieu — « le dossier ne le dit d'ailleurs pas » ne compare
# aucun territoire. Le contrôle a refusé quatre textes justes du lot du Tarn
# pour ce seul adverbe, et trois rédacteurs l'ont identifié comme un faux
# positif avant nous. Un garde-fou qui refuse du juste finit par être contourné,
# et c'est alors qu'il cesse de protéger.
IDIOMES = ["par ailleurs", "d'ailleurs", "prélevé ailleurs", "prélevée ailleurs",
           "prélevés ailleurs", "prélevées ailleurs", "analysé ailleurs",
           "analysée ailleurs"]

# Ce qui, dans la même phrase, dit à quelle zone on compare : un nom propre,
# ou le corpus lui-même — un ensemble dont on détient par définition les
# bulletins. Les mots ci-dessous commencent une phrase sans nommer personne.
ANCRES_MOTS = ["corpus", "série"]
FAUX_NOMS_PROPRES = {
    "Le", "La", "Les", "Un", "Une", "Des", "Du", "De", "Ce", "Cette", "Ces",
    "Il", "Elle", "On", "Ils", "Elles", "Sur", "Dans", "Et", "Ou", "Mais",
    "Or", "Donc", "Car", "Ni", "Aucun", "Aucune", "Sans", "Avec", "Pour",
    "Par", "Au", "Aux", "En", "Son", "Sa", "Ses", "Leur", "Leurs", "Deux",
    "Trois", "Quatre", "Cinq", "Six", "Sept", "Huit", "Neuf", "Dix", "Cent",
    "Quand", "Ici", "Rien", "Tout", "Toute", "Toutes", "Tous", "Cela", "Ça",
    "Comparer", "Lire", "Dire", "Écrire", "Trouver", "Chaque", "Plus",
    "Moins", "Autant", "Depuis", "Après", "Avant", "Pendant", "Puis", "Ainsi",
}

# Phrases du projet relues à la main, qui emploient un terme interdit sans rien
# prescrire. Celle-ci dit ce qu'un repère N'EST PAS. Elle est recopiée ici mot
# pour mot, et c'est voulu : si `build_fiche.py` la modifie, elle n'est plus
# reconnue, le contrôle la signale de nouveau et elle se relit. L'importer
# reviendrait à dispenser d'examen tout ce qu'on y écrirait un jour.
PHRASES_RELUES = [
    "ce sont les repères que doit respecter une eau embouteillée pour porter "
    "la mention",
]

# Le seul chargement distant admis, à la lettre près : la mesure d'audience. Elle
# a tourné trois mois sur un site qui disait n'utiliser aucun service tiers,
# parce que son adresse commence par `//` et que le contrôle cherchait `https`.
# D'où la contrepartie, dans `main()` : les mentions légales doivent la nommer.
AUDIENCE = ('<script data-goatcounter="https://mytae-eau.goatcounter.com/count" '
            'async src="//gc.zgo.at/count.js">')

# Un nom plus court que ceci pourrait se confondre avec un mot de la prose.
LONGUEUR_NOM = 12

ECHECS, ALERTES = [], []


def ok(cond, msg, bloquant=True):
    print(("  ok   " if cond else ("  ~    " if not bloquant else "  ECHEC ")) + msg)
    if not cond:
        (ECHECS if bloquant else ALERTES).append(msg)


def prescrit(texte):
    """Renvoie les termes prescriptifs employés sans négation alentour."""
    t = texte.lower()
    trouves = []
    for mot in PRESCRIPTIONS:
        if mot not in t:        # le même résultat, sans la recherche
            continue
        for m in re.finditer(r"(?<!\w)" + re.escape(mot), t):
            contexte = t[max(0, m.start() - 120):m.end() + 60]
            if not any(n in contexte for n in NEGATIONS):
                trouves.append((mot, texte[max(0, m.start() - 80):m.end() + 60].strip()))
    return trouves


def _sans_balises(texte):
    return re.sub(r"<[^>]+>", " ", texte).replace("&lt;", "<").replace("&gt;", ">")


def _aplati(texte):
    """Une forme comparable : entités résolues, espaces réduits, sans casse.

    Le texte visible d'une page garde ses entités (`d&#x27;y`) là où la charge
    utile porte l'apostrophe. Comparer les deux sans les ramener à la même
    forme ne trouverait jamais rien — et le contrôle se croirait passant.
    """
    return re.sub(r"\s+", " ", html.unescape(texte or "")).strip().lower()


def _textes_cites(bloc):
    """
    Ce que la page CITE, et qui n'est donc pas la prose du projet.

    LE DÉFAUT QUE CECI CORRIGE, ET IL A BLOQUÉ UNE PUBLICATION.
    Le 17 août 2026, la reconstruction s'est arrêtée sur 1 233 prescriptions
    et 45 comparaisons anonymes. Aucune n'était de nous : toutes venaient de
    la **conclusion de l'ARS**, que la fiche affiche entre guillemets dans sa
    double lecture — « Je vous invite à prendre toutes les mesures nécessaires
    à la recherche de la cause de la pollution… ». C'est l'ARS qui prescrit, à
    un exploitant, dans son propre texte ; nous ne faisons que le montrer, et
    le montrer est ce que le §8bis n° 6 demande.

    Le contrôle avait raison de voir ces phrases, et tort de nous les
    attribuer. Il ne lisait la page que depuis le 16 août — avant, la fiche
    était fabriquée par `fiche.js` et la page était vide, si bien que la
    citation échappait à l'examen au lieu d'en être exclue.

    **La liste des termes interdits n'est pas touchée**, et elle ne doit pas
    l'être : c'est le périmètre de l'examen qui était faux, pas son exigence.

    La citation est reconnue par la charge utile et non par le balisage :
    `official.concl` porte la conclusion telle que la source l'a écrite. Un
    conteneur de mise en forme se renomme au premier remaniement de la fiche ;
    cette clé-là dit ce que la valeur EST.
    """
    cites = []
    for d in (bloc or {}).values():
        if not isinstance(d, dict):
            continue
        concl = (d.get("official") or {}).get("concl")
        if concl and concl.strip() not in ("", "—"):
            cites.append(_aplati(concl))
            # La fiche la montre aussi COUPÉE, en titre de la double lecture.
            # La coupe est refaite par la fonction qui l'a produite : neuf
            # fiches bloquées à tort le 23 décembre 2026.
            cites.append(_aplati(BF._extrait(concl)))
    return cites


def _valeurs_de_champ(bloc):
    """
    Ce que la page AFFICHE comme donnée : les valeurs de la réglette d'identité.

    « FILTRATION DE LABADERQUE » est le nom d'une installation de production,
    tel que la source l'écrit. Le mot « filtration » y est un fait
    d'état civil, pas un conseil — et le §8bis n° 5 demande précisément
    d'afficher d'où vient l'eau. Le contrôle n'a pas à juger un nom propre.

    Seules les VALEURS sont retenues, jamais les intitulés : l'intitulé est de
    nous, et il reste sous examen.
    """
    valeurs = []
    for d in (bloc or {}).values():
        if not isinstance(d, dict):
            continue
        for paire in (d.get("meta") or []):
            if isinstance(paire, (list, tuple)) and len(paire) >= 2:
                v = _aplati(_sans_balises(str(paire[1])))
                # Une valeur très courte retirée du texte y ouvrirait des
                # trous partout — « 100 % », « 12 ». On ne retire que ce qui
                # est assez long pour désigner quelque chose.
                if len(v) >= 8:
                    valeurs.append(v)
    return valeurs


def _hors_matiere_citee(visible, cites, valeurs):
    """
    Le texte visible, débarrassé de ce que la page cite et de ce qu'elle affiche.

    LE RETRAIT SE FAIT PAR CHAÎNE, ET C'EST UNE CORRECTION.
    La première version triait phrase par phrase, en écartant celles qui se
    retrouvaient dans un texte cité. Elle a laissé passer un cas, et le cas
    montre pourquoi la méthode était mauvaise : à Varennes-le-Grand, la
    « phrase » commence par nos propres intertitres — « La double lecture ·
    Le même prélèvement, noté deux fois · Lecture officielle » — qui n'ont pas
    de point final, puis enchaîne sur la citation. La phrase déborde donc de
    la citation des deux côtés, et aucune appartenance ne pouvait la
    reconnaître. Retirer la chaîne, elle, ne dépend d'aucune ponctuation.

    **La propriété qui rend le retrait sûr est conservée** : ce qu'on retire
    est la valeur exacte portée par la charge utile. Une prescription glissée
    dans le texte affiché ne s'y trouve pas, n'est donc pas retirée, et reste
    examinée. On ne peut pas se mettre à l'abri en se déguisant en citation.
    """
    plat = _aplati(visible)
    # Le plus long d'abord : retirer « SIE ARBAS » avant « SIE ARBAS ET BAS
    # SALAT » laisserait le reste du nom en morceaux dans le texte.
    for m in sorted(list(cites) + list(valeurs), key=len, reverse=True):
        if m:
            plat = plat.replace(m, " ")
    return plat


def _phrases(texte):
    """Découpe grossière en phrases. Le séparateur décimal est la virgule dans
    cette prose (« 1,662 ») : couper sur « . » suivi d'une espace ne casse
    aucun nombre.

    On ne coupe **pas** sur « : » ni sur « ; ». La zone comparée est très
    souvent nommée avant le deux-points — « Le contraste avec les autres
    communes du corpus est net : ailleurs les perfluorés… » — et couper là
    produirait un signalement sur une phrase qui nomme pourtant sa zone."""
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+", _sans_balises(texte))
            if p.strip()]


def _nomme_une_zone(phrase):
    """La phrase désigne-t-elle quelque chose de nommé ?"""
    if any(m in phrase.lower() for m in ANCRES_MOTS):
        return True
    mots = re.findall(r"[A-ZÀÂÄÉÈÊËÎÏÔÖÙÛÜÇ][\wÀ-ÿ'’-]+", phrase)
    return any(m not in FAUX_NOMS_PROPRES for m in mots[1:] if len(m) > 1)


def comparaison_anonyme(texte):
    """Renvoie les comparaisons de territoire qui ne nomment aucune zone."""
    trouves = []
    tout = _sans_balises(texte).lower()
    if not any(mot in tout for mot in COMPARAISONS_VAGUES):
        return trouves
    for phrase in _phrases(texte):
        bas = phrase.lower()
        for mot in COMPARAISONS_VAGUES:
            if mot not in bas:
                continue
            for m in re.finditer(r"(?<!\w)" + re.escape(mot), bas):
                fenetre = bas[max(0, m.start() - 12):m.end() + 12]
                if any(i in fenetre for i in IDIOMES):
                    continue
                if not _nomme_une_zone(phrase):
                    trouves.append((mot, phrase))
                break
    return trouves


def noms_de_la_source(con):
    """
    Les noms propres de la base qui contiennent un terme interdit.

    « FILTRATION+CHARBON+ CHLORATION TAUTAVEL » est une installation. La
    réglette d'identité est déjà écartée par `_valeurs_de_champ`, mais une
    fiche nomme aussi les AUTRES points d'eau de la commune, que sa charge
    utile ne porte pas.
    """
    noms = set()
    for col in ("nom_installation_amont", "noms_reseaux",
                "nom_distributeur", "nom_uge"):
        for (v,) in con.execute(
                f"SELECT DISTINCT CAST({col} AS VARCHAR) FROM prelevements "
                f"WHERE {col} IS NOT NULL").fetchall():
            n = re.sub(r"\s+", " ", v).strip()
            if len(n) >= LONGUEUR_NOM and any(m in n.lower()
                                              for m in PRESCRIPTIONS):
                noms.add(n)
    return sorted(noms, key=len, reverse=True)


def _sans_noms(visible, noms):
    """
    Le texte sans les noms de la source, **à la casse près**.

    La casse est la sûreté : la source écrit « STATION DE FILTRATION », notre
    prose écrirait « station de filtration ». Comparer sans la casse
    dispenserait d'examen une phrase de nous qui emploie les mêmes mots.
    """
    t = re.sub(r"\s+", " ", html.unescape(visible))
    for n in noms:
        t = t.replace(n, " ")
    return t


def chargements_distants(contenu):
    """
    Les balises qui font CHARGER quelque chose depuis un autre hôte.

    `<a href>` attend un clic et `rel="canonical"` n'est lu que par les moteurs
    de recherche : ni l'un ni l'autre n'émet de requête quand la page s'ouvre.
    Les compter faisait échouer le contrôle sur nos propres sources (1 834
    adresses le 23 décembre 2026) — et un contrôle toujours rouge ne se lit
    plus. En contrepartie il regarde plus large : `srcset`, `poster`, l'envoi
    d'un formulaire, les adresses sans protocole, et les feuilles de style.
    """
    trouves = []
    vues = set()
    # L'attribut d'abord, sa balise ensuite : chercher la balise entière fait
    # relire chaque page plusieurs fois, et il y en a 200 000.
    for m in _ATTRIBUT_DISTANT.finditer(contenu):
        debut = contenu.rfind("<", 0, m.start())
        balise = _BALISE.match(contenu, debut) if debut >= 0 else None
        if not balise or balise.end() <= m.start() or debut in vues:
            continue
        vues.add(debut)
        nom = balise.group(1).lower()
        if nom == "a" or (nom == "link" and _CANONIQUE.search(balise.group(0))):
            continue
        if balise.group(0) == AUDIENCE:
            continue
        trouves.append(balise.group(0)[:160])
    trouves += [m.group(0)[:160] for m in _STYLE_DISTANT.finditer(contenu)]
    return trouves


_BALISE = re.compile(r"<([a-zA-Z][\w-]*)\b[^>]*>")
_ATTRIBUT_DISTANT = re.compile(
    r"""(?<=[\s:"'])(?:src|href|srcset|poster|action|data)"""
    r"""\s*=\s*["']?\s*(?:https?:)?//""", re.I)
_CANONIQUE = re.compile(r"""\brel\s*=\s*["']?canonical\b""", re.I)
_STYLE_DISTANT = re.compile(
    r"""(?:url\(|@import)\s*["']?\s*(?:https?:)?//[^"')\s;]+""", re.I)


def audience_declaree(page, mentions):
    """Pas de mesure d'audience sans la mention qui la nomme."""
    texte = _sans_balises(re.sub(r"<!--.*?-->|<script.*?</script>", "", mentions,
                                 flags=re.S))
    return AUDIENCE not in page or ("GoatCounter" in texte
                                    and "aucun service tiers" not in texte)


def prose_d_une_page(nom, contenu, noms=()):
    """([(commune, champ, origine, texte)…], la page est-elle relisible ?)

    La lecture du bloc est déléguée à `build_fiche.lire_commune_dans_page` :
    ce module connaît le format parce qu'il l'écrit. Un motif recopié ici
    cesserait de correspondre au premier changement d'encodage, et ce test
    passerait au vert sur zéro texte — c'est arrivé le 13 août 2026, pendant
    une journée, sur les contrôles n° 7 et n° 8.

    D'où aussi le second membre, que `main()` contrôle : une page qu'on ne sait
    pas relire est un échec, jamais un saut silencieux.
    """
    prose = []

    # CE QUE LE LECTEUR LIT, et pas seulement ce que la charge utile
    # transporte. Ajouté le 16 août 2026, avec le portage de la fiche.
    #
    # Ces contrôles ne lisaient que le bloc JSON, parce que la fiche était
    # entièrement fabriquée par `fiche.js` à partir de lui : la page, elle,
    # était vide. Depuis que l'en-tête, la thèse, la double lecture, les
    # indicateurs et les registres sont écrits en Python DANS la page, ce
    # texte-là n'est plus dans la charge utile — et il sortait donc du
    # champ des §2.2 et §2.11 au moment même où il devenait lisible.
    #
    # Les `<script>` sont retirés d'abord : le bloc JSON y figure et serait
    # compté deux fois, avec ses échappements en prime.
    visible = _sans_balises(re.sub(r"<script.*?</script>", "", contenu,
                                   flags=re.S))

    # La charge utile est lue AVANT le texte visible, et l'ordre compte :
    # c'est elle qui dit ce que la page cite (cf. `_textes_cites`).
    bloc = BF.lire_commune_dans_page(contenu)

    # LA CONCLUSION DE L'ARS N'EST PAS NOTRE PROSE. Elle est affichée entre
    # guillemets, elle prescrit à un exploitant, et c'est le fait qu'elle
    # rapporte. Une page qu'on ne sait pas relire garde en revanche son
    # texte entier à l'examen : ne pas savoir lire ne vaut pas dispense.
    examinable = _hors_matiere_citee(
        _sans_noms(visible, noms),
        _textes_cites(bloc) + PHRASES_RELUES, _valeurs_de_champ(bloc))
    if examinable.strip():
        prose.append((nom, "page", "derive", examinable))

    if bloc is None:
        return prose, False
    for d in bloc.values():
        org = d.get("origines", {})
        for champ in ("sous_titre", "delta", "verdict"):
            v = d.get(champ)
            v = v.get("t") if isinstance(v, dict) else v
            if v:
                prose.append((d["name"], champ, org.get(champ, "?"), v))
        for cle in ("admin", "cit"):
            if d.get(cle, {}).get("d"):
                prose.append((d["name"], cle, d[cle].get("o", "?"), d[cle]["d"]))
        for a in d.get("analyse", []):
            prose.append((d["name"], a.get("t", "analyse"), a.get("o", "?"),
                          a.get("x", "")))
    return prose, True


def examiner_fiches(dossier, fichiers, noms):
    """Contrôles 5, 6 et 8 sur un lot de fiches, chacune lue une seule fois."""
    bilan = {"lues": 0, "illisibles": 0, "prose": 0,
             "distants": [], "prescrits": [], "anonymes": []}
    for f in fichiers:
        with open(os.path.join(dossier, f), encoding="utf-8") as flux:
            contenu = flux.read()
        bilan["distants"] += [(f, u) for u in chargements_distants(contenu)]
        prose, lisible = prose_d_une_page(f, contenu, noms)
        bilan["lues" if lisible else "illisibles"] += 1
        bilan["prose"] += len(prose)
        for commune, champ, origine, texte in prose:
            bilan["prescrits"] += [(commune, champ, origine, mot, extrait)
                                   for mot, extrait in prescrit(texte)]
            bilan["anonymes"] += [(commune, champ, origine, mot, phrase)
                                  for mot, phrase in comparaison_anonyme(texte)]
    return bilan


def examiner_toutes(dossier, noms, fils):
    """Le même examen sur tout le dossier, par lots, sur `fils` processus."""
    fichiers = sorted(f for f in os.listdir(dossier) if f.endswith(".html")) \
        if os.path.isdir(dossier) else []
    total = {"lues": 0, "illisibles": 0, "prose": 0,
             "distants": [], "prescrits": [], "anonymes": []}
    lots = [fichiers[i:i + 200] for i in range(0, len(fichiers), 200)]
    # `spawn` et non `fork` : le parent tient une connexion DuckDB ouverte, et
    # un processus dupliqué en hériterait.
    with concurrent.futures.ProcessPoolExecutor(
            fils, mp_context=multiprocessing.get_context("spawn")) as groupe:
        for n, bilan in enumerate(groupe.map(
                examiner_fiches, [dossier] * len(lots), lots,
                [noms] * len(lots)), 1):
            for cle, v in bilan.items():
                total[cle] += v
            if n % 50 == 0:
                print(f"       … {n * 200} fiches lues sur {len(fichiers)}",
                      flush=True)
    return total, len(fichiers)


def lister(cas, forme, limite=40):
    """Les premiers cas, et le compte du reste : 181 716 lignes ne se lisent pas."""
    for c in cas[:limite]:
        print("        " + forme(c))
    if len(cas) > limite:
        print(f"        … et {len(cas) - limite} autre(s)")


def main():
    p = argparse.ArgumentParser(description="Contrôle des sorties publiées.")
    p.add_argument("--fils", type=int,
                   default=max(1, min(4, (os.cpu_count() or 2) - 2)),
                   help="processus qui lisent les fiches (défaut : 4 au plus, "
                        "et deux cœurs laissés libres)")
    args = p.parse_args()
    if not os.path.exists(os.path.join(PUBLIC, "index.html")):
        print("vitrine absente — lance d'abord : python3 site/build_site.py")
        sys.exit(1)
    con = duckdb.connect(DB_PATH, read_only=True)
    try:
        print("\n1. la version publiée est celle du référentiel actuel")
        attendue = figer.version_referentiel()
        figees = [r[0] for r in con.execute(
            "SELECT DISTINCT version_referentiel FROM analyses_figees").fetchall()]
        ok(attendue in figees, f"le référentiel actuel ({attendue}) est figé")
        for nom, chemin in (("vitrine", os.path.join(PUBLIC, "index.html")),
                            ("fiche autonome", FICHE)):
            if os.path.exists(chemin):
                ok(attendue in open(chemin, encoding="utf-8").read(),
                   f"la {nom} porte cette version")

        print("\n2. chaque compteur est d'accord avec son détail")
        for col, cond in (("nb_depasse_applicable", "depasse_applicable"),
                          ("nb_bascules", "bascule_2016_2026"),
                          ("nb_indetermines", "indetermine_strict"),
                          # Chantier C4 : le plafond analytique compte à part de
                          # l'indéterminé ordinaire, et son compteur doit lui
                          # aussi être d'accord avec son propre détail.
                          ("nb_aveugles", "lq_aveugle")):
            n = con.execute(f"""
                SELECT COUNT(*) FROM analyses_figees a
                WHERE a.version_referentiel = ?
                  AND a.{col} <> (SELECT COUNT(*) FROM verdicts_figes v
                                  WHERE v.code_prelevement = a.code_prelevement
                                    AND v.version_referentiel = a.version_referentiel
                                    AND v.{cond})
            """, [attendue]).fetchone()[0]
            ok(n == 0, f"{col} = son détail partout ({n} écart(s))")

        print("\n3. couverture et pages")
        # La vitrine peut ne publier qu'une partie des départements figés — un
        # département à moitié collecté peindrait la carte d'un « non documenté »
        # qui parle de notre collecte et non de l'eau. Le contrôle porte donc sur
        # ce qui a été PUBLIÉ : `departements_publies.txt` est écrit par
        # build_site.py, vide quand tout est publié.
        publies = None
        manifeste = os.path.join(PUBLIC, "departements_publies.txt")
        if os.path.exists(manifeste):
            codes = [l.strip() for l in open(manifeste, encoding="utf-8") if l.strip()]
            publies = set(codes) or None
        couvertes = con.execute("""
            SELECT code_insee, statut, dept FROM couverture_communes
            WHERE version_referentiel = ?
        """, [attendue]).fetchall()
        retenues = [(c, s) for c, s, d in couvertes if publies is None or d in publies]
        sans_page = [c for c, s in retenues if s != "non_documentee"
                     and not os.path.exists(os.path.join(PUBLIC, "commune", f"{c}.html"))]
        portee = ("tous départements" if publies is None
                  else f"{len(publies)} département(s) publié(s)")
        ok(not sans_page, f"{len(retenues)} commune(s) couverte(s) sur {portee}, "
                          f"{len(sans_page)} sans page")
        orphelins = con.execute("""
            SELECT COUNT(*) FROM analyses_figees a
            LEFT JOIN couverture_communes c
                   ON c.code_insee = a.code_insee
                  AND c.version_referentiel = a.version_referentiel
            WHERE a.version_referentiel = ? AND c.code_insee IS NULL
        """, [attendue]).fetchone()[0]
        ok(orphelins == 0,
           f"aucun bulletin figé invisible sur la carte ({orphelins})")

        print("\n4. gabarits substitués")
        if os.path.exists(FICHE):
            fiche = open(FICHE, encoding="utf-8").read()
            restes = [m for m in ("/*__CSS__*/", "/*__C__*/", "/*__ORDER__*/",
                                  "<!--__CORPS__-->", "/*__FICHE_JS__*/",
                                  "/*__KPI_LABELS__*/", "/*__PARAMS__*/")
                      if m in fiche]
            ok(not restes, f"aucun marqueur résiduel dans la fiche ({restes})")
        else:
            print("  --   non vérifié : la fiche autonome n'est pas construite ici")

        print("\n5. aucune ressource distante chargée", flush=True)
        dossier = os.path.join(PUBLIC, "commune")
        fiches, n_fiches = examiner_toutes(dossier, noms_de_la_source(con),
                                           args.fils)
        pages = [os.path.join(r, f) for r, _, fs in os.walk(PUBLIC)
                 if os.path.abspath(r) != os.path.abspath(dossier)
                 for f in fs if f.endswith((".html", ".css"))]
        distants = list(fiches["distants"])
        for chemin in pages:
            with open(chemin, encoding="utf-8") as flux:
                distants += [(os.path.basename(chemin), u)
                             for u in chargements_distants(flux.read())]
        ok(not distants,
           f"{len(pages) + n_fiches} page(s) et feuille(s), "
           f"{len(distants)} chargement(s) distant(s)")
        lister(distants, lambda c: f"{c[0]} · {c[1]}")
        accueil, mentions = (
            open(os.path.join(PUBLIC, f), encoding="utf-8").read()
            if os.path.exists(os.path.join(PUBLIC, f)) else ""
            for f in ("index.html", "mentions-legales.html"))
        ok(audience_declaree(accueil, mentions),
           "la mesure d'audience, si elle est là, est déclarée aux mentions légales")

        print("\n6. §2.2 — aucune prescription")
        machine = [c for c in fiches["prescrits"] if c[2] != "auteur"]
        auteur = [c for c in fiches["prescrits"] if c[2] == "auteur"]
        n_prose = fiches["prose"]

        # AVANT de conclure quoi que ce soit sur la prose : s'est-on donné les
        # moyens de la lire ? Un contrôle qui inspecte zéro texte passe au vert
        # et ne prouve rien — c'est le mode de panne le plus coûteux du dépôt,
        # parce qu'il est silencieux. (13 août 2026, une journée durant.)
        illisibles, lues = fiches["illisibles"], fiches["lues"]
        ok(n_fiches == 0 or lues > 0,
           f"les fiches sont relisibles : {lues} lue(s) sur {n_fiches}, "
           f"{illisibles} illisible(s)")
        ok(illisibles == 0,
           f"aucune fiche au format non reconnu ({illisibles})")
        ok(n_fiches == 0 or n_prose > 0,
           f"le contrôle porte sur du texte réel ({n_prose} élément(s) de prose)")
        ok(not machine,
           f"la prose générée ne prescrit rien ({len(machine)} cas)")
        lister(machine, lambda c: f"{c[0]} · {c[1]} [{c[2]}] : « …{c[4]}… »")
        ok(not auteur,
           f"la prose d'auteur ne prescrit rien ({len(auteur)} cas) — "
           "signalement, la décision revient à l'auteur", bloquant=False)
        lister(auteur, lambda c: f"{c[0]} · {c[1]} : « …{c[4]}… »")

        print("\n7. un indéterminé n'est jamais un dépassement")
        faux = con.execute("""
            SELECT COUNT(*) FROM verdicts_figes
            WHERE version_referentiel = ? AND indetermine_strict AND depasse_applicable
        """, [attendue]).fetchone()[0]
        ok(faux == 0, f"aucun paramètre dans les deux états ({faux})")

        # Chantier C4. Un paramètre aveugle n'est ni quantifié — sinon la
        # question de la LQ ne se pose plus — ni comparé à un seuil de zéro :
        # la limite de qualité de la bactériologie est nulle et la LQ d'un
        # dénombrement vaut 1, ce qui déclarerait aveugle une analyse
        # parfaitement lisible.
        incoherents = con.execute("""
            SELECT COUNT(*) FROM verdicts_figes
            WHERE version_referentiel = ? AND lq_aveugle
              AND (est_quantifie OR depasse_applicable
                   OR seuil_applicable IS NULL OR seuil_applicable <= 0
                   OR lq IS NULL OR lq <= seuil_applicable)
        """, [attendue]).fetchone()[0]
        ok(incoherents == 0,
           f"un paramètre aveugle est non quantifié, sous un seuil non nul, "
           f"et sa LQ dépasse ce seuil ({incoherents} contre-exemple(s))")
        bacterio = con.execute("""
            SELECT COUNT(*) FROM verdicts_figes
            WHERE version_referentiel = ? AND seuil_applicable = 0 AND lq_aveugle
        """, [attendue]).fetchone()[0]
        ok(bacterio == 0,
           f"aucune mesure à seuil nul déclarée aveugle ({bacterio}) — "
           "aucune LQ ne passe sous zéro")

        print("\n8. §2.11 — aucune comparaison de territoire anonyme")
        machine = [c for c in fiches["anonymes"] if c[2] != "auteur"]
        auteur = [c for c in fiches["anonymes"] if c[2] == "auteur"]
        ok(not machine,
           f"la prose générée ne compare qu'à des zones nommées ({len(machine)} cas)")
        lister(machine, lambda c: f"{c[0]} · {c[1]} [{c[2]}] : « {c[4]} »")
        ok(not auteur,
           f"la prose d'auteur ne compare qu'à des zones nommées ({len(auteur)} cas) — "
           "signalement, la décision revient à l'auteur", bloquant=False)
        lister(auteur, lambda c: f"{c[0]} · {c[1]} : « {c[4]} »")
    finally:
        con.close()

    print("\n" + "=" * 66)
    if ECHECS:
        print(f"{len(ECHECS)} ÉCHEC(S) :")
        for e in ECHECS:
            print("   -", e)
        sys.exit(1)
    print("sorties conformes : version juste, compteurs d'accord avec leur détail,")
    print("aucune ressource distante, aucune prescription générée,")
    print("aucune comparaison de territoire anonyme")
    if ALERTES:
        print(f"\n{len(ALERTES)} point(s) signalé(s), non bloquants — à relire.")


if __name__ == "__main__":
    main()
