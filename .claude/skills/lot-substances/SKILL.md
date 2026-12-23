---
name: lot-substances
description: Fabrique un lot de pages de substance enrichies (recherche sourcée, contrôle, aperçu dans Brave). Quand Yannick dit « lot suivant », « lance 5 fiches », « nouvelles substances », ou « les fiches sont ok » pour un lot en brouillon.
argument-hint: "[nombre, ou noms séparés par des virgules] | valider"
---

# Un lot de pages de substance

Yannick n'est pas développeur : phrases simples, et finir par ce qu'il doit faire.
Sa demande de lot vaut accord pour lancer les agents de CE lot, pas du suivant.
Sans nombre donné : 5. Au-delà de 5, annoncer le coût (environ 165 000 tokens par
substance traitée en paire, 240 000 pour une substance seule) et attendre son accord.

## « valider » : il a lu les pages et dit oui

`py -X utf8 outils/lot_substances.py --valider`, mise à jour de `docs/REPRISE.md`,
commit, push. Puis lui demander s'il veut mettre en ligne. **Construire et publier
sur le serveur est un autre geste** : seulement avec son oui, et après avoir vérifié
par `ListAgents` et sur le serveur qu'aucune autre session ne construit ni ne publie.

## Un nouveau lot

1. `py -X utf8 outils/lot_substances.py --etat`. S'il reste des brouillons, les lui
   rappeler avant d'en ajouter.
2. `--preparer 5`, ou `--substances "Arsenic,Cuivre"` s'il a donné des noms. Le
   script choisit (dépassements d'abord, deux métabolites au plus), lit les chiffres
   sur le serveur et affiche le dossier du lot. Une substance « à trancher » porte
   plusieurs libellés : vérifier qu'ils désignent la MÊME mesure avant de la prendre.
   Plusieurs lots peuvent tourner ensemble : ajouter `--lot <date-n>` aux étapes 4 et 5.
   Puis `py -X utf8 outils/textes_communs.py <date-n> <motifs.json>` : il écrit
   `<lot>/communs_<slug>.txt`, les passages des lots passés qui nomment chaque substance.
3. Un agent `general-purpose`, `model: opus`, en arrière-plan, pour DEUX substances
   voisines (même famille, même usage, même molécule mère) ; un agent seul pour celle qui
   n'a pas de voisine. Au-delà de 5 substances, deux vagues : relire la première avant de
   lancer la seconde. Les consignes de partage sont dans `<lot du 2026-12-23-5>/BRIEF.md` :
   partir des textes communs, mais un fait ne s'étend jamais à la voisine. Le message :

   > Tu rassembles les faits sourcés de la page « <substance> » (SANDRE <code>) d'un
   > observatoire français de l'eau du robinet. Lis d'abord
   > `sortie/CONSIGNE_FICHE_SUBSTANCE.md`, qui fait foi, et
   > `referentiel/substances/<modèle proche>.json`. Ne modifie aucun fichier du dépôt
   > hors du dossier du lot. `libelles` : exactement <libelles de lot.json>.
   > Sortie : `<lot>/<slug>.json`. Originaux : `<lot>/src_<slug>/`.
   > Pistes à vérifier, pas des faits : <3 à 6 pistes propres à la substance>.
   > Avant de rendre : `py -X utf8 outils/lot_substances.py --verifier`, et corrige ce
   > qui bloque pour ta substance. Rapport final de 10 lignes au plus.

   Rendre la main à Yannick pendant ce temps.
4. Au retour de tous : `--verifier`, puis **relire chaque fait** face à son extrait.
   Le script prouve que l'extrait existe, pas qu'il dit ce que le texte affirme.
   Retirer un fait sensible (jugement, mise en cause) lu seulement dans une copie.
5. `--integrer`, puis `--apercu`. Regarder les captures (`<lot>/<slug>_1280.png`,
   `_390.png`) et corriger ce que le script signale. Puis `--apercu --ouvrir`.
6. Commit et push des brouillons : la construction du site les ignore.
7. Dire à Yannick : ce que donnent les pages (tableau court), ce qui est fragile, le
   coût mesuré, et la question « ces pages te conviennent-elles ? ».
   Noter dans `docs/REPRISE.md` ce qui reste ouvert.

## Ce qui ne se fait jamais ici

Modifier un seuil du référentiel, `figer.py`, `build_db.py` ou `common.py` ;
contourner une vérification anti-robot ; publier un brouillon ; lancer le lot
suivant sans qu'il le demande.
