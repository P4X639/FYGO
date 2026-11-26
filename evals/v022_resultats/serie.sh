#!/bin/bash
# V0.22 chantier C — série sur le jeu gelé outils_v022 : une stratégie = un passage complet (55 scénarios), sous verrou GPU
# (relâché entre deux stratégies pour les autres chantiers), sonde thermique + pause (GPU ≥ 95 °C / CPU ≥ 98 °C pendant 30 s).
set -u
M=$HOME/experiments/v022-outils-mesures; C=$HOME/experiments/fygo-v022-outils2; LOCK=$HOME/experiments/.gpu-bench.lock
export FYGO_PAUSE_FILE=$M/PAUSE FYGO_CHAT_URL=http://127.0.0.1:8093/v1/chat/completions FYGO_CONFIG=$HOME/experiments/essais/v022o/fygo-donnees.toml
rm -f $M/STOP $M/PAUSE; python3 $M/thermo.py $M/thermo.jsonl $M/PAUSE & TH=$!
log(){ echo "$(date +%T) $*" | tee -a $M/serie.log; }
cd $C
for S in ${STRATS:-deterministe mixte schema validation modele}; do
  $M/adapt.sh start $S || { log "$S : adaptateur muet"; continue; }
  log "$S début"
  flock $LOCK python3 evals/outils_v022_eval.py $S --sortie $M/C-$S.json > $M/C-$S.log 2>&1
  log "$S rc=$?"
done
$M/adapt.sh stop; touch $M/STOP; wait $TH; log fin
