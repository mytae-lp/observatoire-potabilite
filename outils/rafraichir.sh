#!/bin/bash
# Rafraîchissement mensuel du corpus, sur le VPS — une liste de départements.
#
#     setsid nohup outils/rafraichir.sh 09,23 >/dev/null 2>&1 </dev/null &
#
# Écrit le 21 décembre 2026. Retrouve les bulletins complets publiés par
# Hub'Eau depuis la moisson précédente, les verse en base et les fige. Il NE
# CONSTRUIT PAS et NE PUBLIE PAS : publier est un geste séparé (CLAUDE.md §6),
# et la rédaction des points d'eau nouvellement complets se fait en local
# (sortie/rediger_lot.py). La suite des gestes est dans docs/EXPLOITATION.md
# §5bis.
#
# Les étapes, chacune arrête tout si elle échoue :
#   0. la base est libre, le dépôt à jour, l'empreinte du MOTEUR et celle du
#      RÉFÉRENTIEL concordent avec la base. Sans cela le figeage refuserait de
#      tourner et les bulletins neufs resteraient ingérés-non-figés ;
#   1. instantané « avant » de la couverture, et copie des journaux de moisson
#      (la moisson les réécrit) — de quoi rétablir l'état d'avant à la main ;
#   2. moisson sur fenêtre glissante de 14 mois — réseau seul, base JAMAIS
#      ouverte. Les plafonds de débit sont ceux de moisson.py (§3.2) ;
#   3. ingestion + figeage — la base est prise quelques minutes. La garde
#      `ingerer.serait_un_recul` empêche qu'une commune recule de statut
#      parce que son dernier bulletin est hors fenêtre ;
#   4. bilan avant/après : nouveaux bulletins, figés, transitions de statut.
#      Un recul compté ici est un défaut, et le script sort en erreur.
#
# CE QUE CE SCRIPT NE FAIT JAMAIS : toucher aux fichiers hachés par
# version_referentiel() ni par version_moteur().
set -o pipefail
DEPTS="$1"
[ -n "$DEPTS" ] || { echo "usage : outils/rafraichir.sh <dept>[,<dept>...]"; exit 1; }
cd ~/observatoire-potabilite || exit 1
H=$(date +%F_%Hh%M)
ETIQ=$(echo "$DEPTS" | tr ',' '-')
# 96 codes accolés dépassent les 255 caractères d'un nom de fichier : le
# journal ne s'ouvrait pas et le script mourait sans trace (21 décembre 2026).
N=$(echo "$DEPTS" | tr ',' '\n' | wc -l)
[ "$N" -gt 6 ] && ETIQ="${N}-departements"
L=data/journal/rafraichissement-$ETIQ-$H.log
S=~/sauvegardes/rafraichissement-$ETIQ-$H
exec > >(tee -a "$L") 2>&1
P=~/venv/bin/python
T0=$(date +%s)

# Formes relayées par le veilleur Telegram : « [HH:MM] === … === » et
# « fini en N min — … » avec un tiret CADRATIN.
dire(){ echo ""; echo "[$(date +%H:%M)] === $* ==="; }
chrono(){ echo "  fini en $(( ($(date +%s) - $2) / 60 )) min — $1"; }

dire "rafraîchissement $DEPTS — vérifications"
if pgrep -f "venv/bin/python.*(src/ingerer|src/figer|src/moisson|site/build_site|src/purger_versions)\.py" >/dev/null; then
  echo "  ARRÊT : un processus tient la base ou moissonne déjà."
  pgrep -af "venv/bin/python.*(src/ingerer|src/figer|src/moisson|site/build_site|src/purger_versions)\.py"
  exit 1
fi
# Pas de `git pull` ici : bash lit son script au fil de l'exécution, et un pull
# qui réécrirait ce fichier en cours de route le ferait dérailler. Tirer AVANT.
[ -z "$(git status --porcelain --untracked-files=no)" ] \
  || { echo "  ARRÊT : copie de travail modifiée sur le VPS"; git status -s; exit 1; }
echo "  dépôt : $(git log --oneline -1)"
$P -X utf8 -c "
import sys; sys.path.insert(0,'src')
import figer, duckdb
v, m = figer.version_referentiel(), figer.version_moteur()
c = duckdb.connect('data/eau.duckdb', read_only=True)
r = c.execute('select empreinte_moteur from figeage_moteur where version_referentiel=?', [v]).fetchone()
print('  référentiel', v, '| moteur', m, '| moteur en base', r[0] if r else None)
if not r:
    print('  ARRÊT : aucune ligne figée sous ce référentiel — refigeage complet nécessaire.'); raise SystemExit(1)
if r[0] != m:
    print('  ARRÊT : le code du moteur a changé depuis le figeage. Le figeage refuserait de tourner.'); raise SystemExit(1)
print('  concordant')
" || exit 1

dire "1/4 — instantané avant, copie des journaux"
mkdir -p "$S"
$P -X utf8 outils/bilan_rafraichissement.py instantane "$DEPTS" "$S/avant.json" || { echo "  ECHEC"; exit 1; }
for d in $(echo "$DEPTS" | tr ',' ' '); do
  [ -f "data/journal/dept_$d.jsonl" ] && cp -p "data/journal/dept_$d.jsonl" "$S/" \
    && echo "  journal $d copié" || echo "  journal $d : aucun (département collecté avant le serveur)"
done
echo "  dans $S"

dire "2/4 — MOISSON sur fenêtre glissante, base libre"
t=$(date +%s)
$P -X utf8 src/moisson.py --depts "$DEPTS" --tous --mois-glissants || echo "  la moisson a rendu une erreur — on tente la reprise"
# Reprise des seules communes en erreur (coupure réseau) : même fenêtre, mais
# AVEC le journal, qui saute tout ce que ce passage a déjà fait. Relancer
# --mois-glissants referait les 33 000 communes depuis zéro.
FEN=$($P -X utf8 -c "import sys; sys.path.insert(0,'src'); import moisson; print(moisson.fenetre_glissante(moisson.FENETRE_GLISSANTE_DEFAUT))")
for essai in 1 2 3; do
  $P -X utf8 src/moisson.py --depts "$DEPTS" --termine >/dev/null 2>&1 && break
  echo "  reprise $essai/3 des communes restantes ou en erreur (fenêtre depuis $FEN)"
  sleep 300
  $P -X utf8 src/moisson.py --depts "$DEPTS" --tous --depuis "$FEN"
done
$P -X utf8 src/moisson.py --depts "$DEPTS" --termine >/dev/null 2>&1 \
  || { echo "  ARRÊT : moisson incomplète après 3 reprises — rien n'est ingéré :"
       $P -X utf8 src/moisson.py --depts "$DEPTS" --termine; exit 1; }
chrono "moisson $DEPTS" $t

dire "3/4 — INGESTION et FIGEAGE"
t=$(date +%s)
$P -X utf8 src/ingerer.py --depts "$DEPTS" 2>&1 | grep --line-buffered -vE "^\s+[0-9]+/[0-9]+ bulletins figés" || { echo "  ECHEC"; exit 1; }
grep -q "FIGEAGE REFUSÉ" "$L" && { echo "  ARRÊT : figeage refusé, voir plus haut"; exit 1; }
chrono "ingestion et figeage $DEPTS" $t

dire "4/4 — BILAN avant / après"
$P -X utf8 outils/bilan_rafraichissement.py comparer "$DEPTS" "$S/avant.json"
B=$?

dire "terminé — rafraîchissement $DEPTS, sans construction ni publication"
echo "  fini en $(( ($(date +%s) - T0) / 60 )) min — rafraîchissement $DEPTS"
[ $B -eq 0 ] || echo "  ! le bilan signale un recul de statut : NE PAS ÉTENDRE avant examen"
exit $B
