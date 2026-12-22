"""
Dossier 04 — « La liste change, pas l'eau ».

Relu et validé par Yannick le 22 décembre 2026 ; `build_site.py` l'écrit dans
la vitrine. Pour le relire seul, sans base ni construction :

    py -X utf8 site/dossier_liste_change.py      # écrit site/apercu/

Les nombres sont écrits ici, et c'est voulu : ils décrivent un événement clos
(l'hiver 2019-2020), pas le corpus vivant. Leur source est
`data/etudes/convergence_panel/`, produite par `src/etude_convergence_panel.py`
à partir des exports publiés du 25 août 2026. Une correction se fait aux deux
endroits.
"""
import os
import re
import shutil

ICI = os.path.dirname(os.path.abspath(__file__))

TITRE = "La liste change, pas l'eau"
DESCRIPTION = ("À l'hiver 2019-2020, les treize départements d'Occitanie passent de "
               "listes d'analyses très différentes à des listes presque identiques. "
               "Lu seul, le Tarn semblait chercher deux fois moins.")
SOUS_TITRE = ("Dans le Tarn, le nombre de substances recherchées dans l'eau du robinet "
              "tombe de 627 à 344 en dix-huit jours. <b>Le même hiver, onze départements "
              "voisins allongent leur liste.</b>")

# dept, nom, liste 2019, liste 2020, sortis, entrés. « Liste » = paramètres
# cherchés dans au moins la moitié des bulletins complets de l'année.
LISTES = [
    ("11", "Aude", 711, 366, 368, 23),
    ("81", "Tarn", 627, 345, 312, 30),
    ("09", "Ariège", 330, 343, 20, 33),
    ("31", "Haute-Garonne", 292, 346, 1, 55),
    ("32", "Gers", 292, 345, 2, 55),
    ("82", "Tarn-et-Garonne", 292, 346, 1, 55),
    ("46", "Lot", 291, 337, 2, 48),
    ("12", "Aveyron", 290, 342, 1, 53),
    ("65", "Hautes-Pyrénées", 289, 339, 3, 53),
    ("66", "Pyrénées-Orientales", 227, 343, 22, 138),
    ("30", "Gard", 213, 381, 7, 175),
    ("34", "Hérault", 202, 341, 6, 145),
    ("48", "Lozère", 201, 340, 9, 148),
]
# Ressemblance moyenne des listes, deux à deux, en % (indice de Jaccard).
RESSEMBLANCE = [(2016, 63), (2017, 63), (2018, 63), (2019, 63), (2020, 95),
                (2021, 94), (2022, 94), (2023, 94), (2024, 94), (2025, 94)]


def corps():
    lignes = "".join(
        f'<tr><td><b class="commune">{nom}</b> ({d})</td><td class="num">{a}</td>'
        f'<td class="num">{b}</td><td class="num">{s}</td><td class="num">{e}</td></tr>'
        for d, nom, a, b, s, e in LISTES)
    barres = "".join(
        f'<div class="chrono-ligne{" chrono-ligne--pic" if an == 2020 else ""}">'
        f'<span class="chrono-an">{an}</span>'
        f'<span class="chrono-piste"><i style="width:{v}%"></i></span>'
        f'<span class="chrono-n">{v}&nbsp;%</span></div>' for an, v in RESSEMBLANCE)
    return f"""
<section class="section"><div class="zone zone-large">
  <h2 class="sec">Ce qu'on voit d'abord dans le Tarn</h2>
  <p class="chapo">Le 19 décembre 2019, une analyse complète faite à Navès porte sur
    <b>627 paramètres</b>. Le 6 janvier 2020, à Pont-de-Larn, elle porte sur
    <b>344</b>. Aucune analyse du département ne reviendra au niveau d'avant.</p>
  <p class="bnote">En comparant les deux années, 312 paramètres sortent de la liste et 30 y
    entrent. Parmi les sortants, 291 sont des pesticides ou leurs dérivés. La conclusion semble
    s'imposer&nbsp;: on a cessé de chercher. <b>Elle ne résiste pas à deux
    vérifications.</b></p>
</div></section>

<section class="section"><div class="zone zone-large">
  <h2 class="sec">Première vérification&nbsp;: trouvait-on ce qu'on a retiré&nbsp;?</h2>
  <div class="chiffres">
    <div class="chiffre"><span class="n">140&nbsp;733</span><span class="l">mesures de ces 312
      paramètres<br>dans le Tarn, de 2016 à 2019</span></div>
    <div class="chiffre"><span class="n">6</span><span class="l">où le laboratoire a pu chiffrer
      une présence<br>biphényle et phosphate de tributyle</span></div>
    <div class="chiffre gris"><span class="n">0,005</span><span class="l">µg/L&nbsp;: limite de
      quantification médiane<br>vingt fois sous la limite de 0,1</span></div>
  </div>
  <p class="bnote">Le laboratoire regardait donc assez finement pour voir, et il n'a presque rien
    vu. Cela ne prouve pas que ces substances étaient absentes&nbsp;: une mesure sans résultat
    chiffré dit «&nbsp;en dessous de ce qu'on sait mesurer&nbsp;». Mais <b>rien ne permet de
    présenter ce retrait comme une perte d'information.</b></p>
</div></section>

<section class="section"><div class="zone zone-large">
  <h2 class="sec">Seconde vérification&nbsp;: et les voisins&nbsp;?</h2>
  <p class="chapo">Deux départements d'Occitanie raccourcissent leur liste. <b>Les onze autres
    l'allongent, le même hiver.</b></p>
  <div class="tableau" style="max-width:var(--l-standard)"><div class="tableau-defile"><table>
    <thead><tr><th>Département</th><th class="num">2019</th>
      <th class="num">2020</th><th class="num">Sortis</th>
      <th class="num">Entrés</th></tr></thead><tbody>{lignes}</tbody></table></div></div>
  <p class="bnote">Nombre de paramètres sur la liste, puis ceux qui en sortent et y entrent. La liste
    d'un département réunit ici les paramètres cherchés dans au moins la
    moitié de ses analyses complètes de l'année.</p>
  <p class="bnote">En 2019, la plus longue compte 711 paramètres et la plus courte 201. En 2020,
    elles vont de 337 à 381, et <b>321 paramètres sont communs aux treize départements</b>, contre
    159 un an plus tôt. Le Tarn n'a pas seulement réduit sa liste&nbsp;: il a rejoint celle de
    ses voisins.</p>
  <h3 class="sec" style="margin-top:var(--e-8)">À quel point deux listes se ressemblent</h3>
  <div class="chrono">{barres}</div>
  <p class="bnote">Part des paramètres communs à deux départements, en moyenne sur toutes les
    paires de la région. Quatre années stables, une marche, puis un nouveau palier.</p>
</div></section>

<section class="section"><div class="zone zone-large">
  <h2 class="sec">Ce qui a changé cet hiver-là</h2>
  <p class="chapo">Les prélèvements et les analyses du contrôle sanitaire sont confiés à des
    laboratoires par des <b>marchés publics</b> que passent les agences régionales de santé.</p>
  <div class="pieces">
    <div class="piece"><span class="tag">avant</span><h3>Deux marchés, deux anciennes régions</h3>
      <p>Midi-Pyrénées&nbsp;: à partir du 1er janvier 2016, un an reconductible trois fois.
        Languedoc-Roussillon&nbsp;: du 1er janvier 2017 au 31 décembre 2019.
        <b>Les deux prennent fin au plus tard le 31 décembre 2019.</b></p></div>
    <div class="piece piece--fournie"><span class="tag">après</span>
      <h3>Un seul marché pour l'Occitanie</h3>
      <p>Treize lots, un par département, attribués entre le 23 et le 31 décembre 2019, pour
        quatre ans au plus.</p></div>
  </div>
  <p class="bnote"><b>Le laboratoire n'explique pas l'écart.</b> En 2019, CARSO-LSEHL est
    titulaire dans le Tarn, et titulaire avec Biofaq dans l'Aude, le Gard et l'Hérault. Les listes
    de ces départements comptent alors 627, 711, 213 et 202 paramètres. Dans le Tarn, il reste
    titulaire en 2020, avec une liste presque deux fois plus courte.</p>
  <p class="note note--attention"><b>Les dates coïncident, la cause n'est pas établie.</b> L'avis
    d'attribution ne publie ni la date de démarrage du marché, ni la liste des paramètres
    demandés. Seul le cahier des charges peut trancher.</p>
  <p class="bnote">Une piste est écartée&nbsp;: l'instruction du ministère de la Santé qui
    recommande des listes régionales ciblées date du <b>18 décembre 2020</b>. Elle arrive onze
    mois après la rupture et ne peut pas l'avoir provoquée.</p>
</div></section>

<section class="section"><div class="zone zone-large">
  <h2 class="sec">Pourquoi les listes pouvaient être si différentes</h2>
  <p class="bnote">L'arrêté du 11 janvier 2007, dans sa version en vigueur d'août 2017 à fin 2025,
    ne donne pas de liste nationale de pesticides. Il demande que «&nbsp;les substances
    susceptibles d'être présentes&nbsp;» soient «&nbsp;recherchées en priorité&nbsp;». Le choix se
    fait donc au niveau local. <b>Deux départements voisins pouvaient respecter le même texte en
    cherchant 202 paramètres pour l'un et 711 pour l'autre.</b></p>
</div></section>

<section class="section"><div class="zone zone-large">
  <h2 class="sec">Ce que ça change quand on lit une courbe</h2>
  <p class="chapo">Si l'on ne garde que les 260 paramètres cherchés dans le Tarn chaque année de
    2016 à 2026, la part des mesures chiffrées va de <b>16,1 à 19,2 pour mille</b>, sans
    tendance.</p>
  <p class="bnote">Sur ce socle commun, l'eau du Tarn ne s'améliore ni ne se dégrade. Le reste de
    la variation vient de la liste.</p>
  <p class="bnote">Et la liste continue de bouger. Le chlorothalonil R471811, dérivé d'un
    fongicide, n'est cherché dans les analyses complètes du Tarn que depuis 2022. Depuis, il est
    chiffré dans <b>107 analyses sur 561</b>, dans 20 communes. Était-il là avant&nbsp;? Personne
    ne peut le dire&nbsp;: ces analyses ne le cherchaient pas.</p>
</div></section>

<section class="section"><div class="zone zone-large">
  <h2 class="sec">Ce que ce dossier établit — et ce qu'il n'établit pas</h2>
  <div class="etabli">
    <div class="etabli-oui"><h3>Établi, et vérifiable</h3><ul>
      <li>La liste du Tarn passe de 627 à 344 paramètres entre le 19 décembre 2019 et le
        6 janvier 2020.</li>
      <li>Les treize départements d'Occitanie convergent la même année&nbsp;: onze listes
        s'allongent, deux raccourcissent.</li>
      <li>Les 312 paramètres sortis dans le Tarn n'y avaient été chiffrés que 6 fois en quatre
        ans.</li>
      <li>Les deux anciens marchés d'analyses prennent fin au plus tard fin 2019 et un marché unique leur
        succède.</li></ul></div>
    <div class="etabli-non"><h3>Non établi</h3><ul>
      <li><b>Que le marché ait causé le changement.</b> Le cahier des charges n'a pas été lu.</li>
      <li><b>Une recherche d'économies.</b> Aucune pièce ne le dit, et onze départements sur treize
        cherchent davantage.</li>
      <li><b>L'absence des substances retirées.</b> Elles n'étaient pas chiffrées, ce qui est
        différent.</li>
      <li><b>Que toutes les régions aient suivi le même chemin.</b> Ce dossier ne porte que sur
        l'Occitanie.</li></ul></div>
  </div>
</div></section>

<section class="section"><div class="zone zone-large">
  <h2 class="sec">Limites et sources</h2>
  <p class="bnote">L'étude porte sur les analyses de plus de 200 paramètres. Or la Lozère et
    l'Hérault en cherchaient 201 et 202 en 2019, juste au-dessus de ce seuil&nbsp;: leurs analyses
    un peu plus courtes nous échappent, et l'allongement de leur liste peut être mal
    estimé.</p>
  <p class="bnote">Une sortie de liste n'est pas toujours un arrêt&nbsp;: un paramètre peut rester
    cherché dans moins de la moitié des analyses. Dans le Tarn, les paramètres sortis totalisent
    encore 14&nbsp;074 mesures depuis 2020, sans aucune présence chiffrée.</p>
  <p class="bnote">Dans l'Aude, 12 résultats dépassaient un repère avant le retrait. Tous
    concernent la couleur de l'eau, une référence de qualité et non une limite. Parmi les 287
    pesticides retirés, deux avaient été chiffrés, une fois chacun.</p>
  <p class="bnote"><b>Marchés publics</b> (Bulletin officiel des annonces des marchés
    publics)&nbsp;: Midi-Pyrénées
    <a href="https://www.boamp.fr/pages/avis/?q=idweb:15-96802">15-96802</a> et
    <a href="https://www.boamp.fr/pages/avis/?q=idweb:15-194658">15-194658</a>,
    Languedoc-Roussillon
    <a href="https://www.boamp.fr/pages/avis/?q=idweb:16-101729">16-101729</a> et
    <a href="https://www.boamp.fr/pages/avis/?q=idweb:17-10743">17-10743</a>, Occitanie
    <a href="https://www.boamp.fr/pages/avis/?q=idweb:19-100905">19-100905</a> et
    <a href="https://www.boamp.fr/pages/avis/?q=idweb:20-11691">20-11691</a>.</p>
  <div class="tracab" style="margin-top:var(--e-7)">
    <span><b>Données</b> <code>Hub'Eau · exports publiés du site</code></span>
    <span><b>Étude du</b> <code>22 décembre 2026</code></span>
    <span><b>Corpus</b> <code>982f3e6ea21d</code></span>
    <span><b>Méthode</b> <code>src/etude_convergence_panel.py</code></span></div>
</div></section>"""


def page_complete(page):
    """`page` est la fonction de `build_site` : la passer évite un import croisé."""
    return page(TITRE, corps(), "dossiers.html", DESCRIPTION, "982f3e6ea21d",
                "2026-08-25", formule=False, largeur="large", cle_bandeau="dossier",
                sous_titre=SOUS_TITRE,
                fil=[("Accueil", "index.html"), ("Les dossiers", "dossiers.html"),
                     (TITRE, None)])


def apercu():
    import build_site as B
    dest = os.path.join(ICI, "apercu")
    os.makedirs(os.path.join(dest, "assets"), exist_ok=True)
    for r, _d, fs in os.walk(B.GABARITS):
        for f in fs:
            cible = os.path.join(dest, "assets", os.path.relpath(r, B.GABARITS))
            os.makedirs(cible, exist_ok=True)
            shutil.copy2(os.path.join(r, f), cible)
    # Les photos sont servies depuis assets/ directement, comme en production.
    photos = os.path.join(B.GABARITS, "photos")
    for f in os.listdir(photos):
        shutil.copy2(os.path.join(photos, f), os.path.join(dest, "assets"))
    html = page_complete(B.page)
    chemin = B.ecrire(os.path.join(dest, "dossier-liste-change.html"), html)
    print(chemin, len(re.sub(r"<[^>]+>", " ", corps()).split()), "mots")


if __name__ == "__main__":
    apercu()
