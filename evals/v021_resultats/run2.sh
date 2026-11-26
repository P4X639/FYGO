#!/bin/bash
# Itération 2 (après normalisation des arguments, commit 400cbe7) : essai v021o2, adaptateur 127.0.0.1:8096.
set -u
M=$HOME/experiments/v021-outils-mesures; E=$HOME/experiments/essais/v021o2; C=$HOME/experiments/fygo-v021-outils
LOCK=$HOME/experiments/.gpu-bench.lock; U=fygo-essai-v021o2-adapter
export FYGO_PAUSE_FILE=$M/PAUSE FYGO_CHAT_URL=http://127.0.0.1:8096/v1/chat/completions FYGO_CONFIG=$E/fygo-donnees.toml
rm -f $M/STOP $M/PAUSE; python3 $M/thermo.py $M/thermo2.jsonl $M/PAUSE & TH=$!
log(){ echo "$(date +%T) $*" | tee -a $M/serie2.log; }
stop(){ systemctl --user stop $U 2>/dev/null; systemctl --user reset-failed $U 2>/dev/null; true; }
cd $C
for S in regles modele; do
  stop
  systemd-run --user --quiet --unit=$U --working-directory=$E/src --setenv=FYGO_CONFIG=$FYGO_CONFIG --setenv=FYGO_ESSAI=v021o2 \
    --setenv=FYGO_CHAT_ADAPTER_PORT=8096 --setenv=FYGO_CHAT_TOOLROUTE=$S /usr/bin/python3 -m chat.adapter
  for i in $(seq 60); do curl -s -o /dev/null --max-time 2 http://127.0.0.1:8096/health && break; sleep 1; done
  log "$S+norm début"
  flock $LOCK sh -c "python3 evals/outils_v021_eval.py $S-norm --sortie $M/D2-$S.json > $M/D2-$S.log 2>&1; python3 evals/j3_e2e.py executer donnees --sortie $M/J3-$S.json > $M/J3-$S.log 2>&1"
  log "$S+norm fin"
done
stop; touch $M/STOP; wait $TH; log fin
