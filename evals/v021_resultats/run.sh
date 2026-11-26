#!/bin/bash
# V0.21 chantiers D et E — séquence de mesures (essai v021o, adaptateur d'essai 127.0.0.1:8098). Chaque passage modèle sous verrou GPU.
set -u
M=/home/compte-dev/experiments/v021-outils-mesures; E=/home/compte-dev/experiments/essais/v021o; C=/home/compte-dev/experiments/fygo-v021-outils; LOCK=$HOME/experiments/.gpu-bench.lock; U=fygo-essai-v021o-adapter
export FYGO_PAUSE_FILE=$M/PAUSE FYGO_CHAT_URL=http://127.0.0.1:8098/v1/chat/completions
rm -f $M/STOP $M/PAUSE; python3 $M/thermo.py $M/thermo.jsonl $M/PAUSE & TH=$!
log(){ echo "$(date +%T) $*" | tee -a $M/serie.log; }
start(){ # $1 = config, $2 = stratégie (vide = aucune)
  systemd-run --user --quiet --unit=$U --working-directory=$E/src --setenv=FYGO_CONFIG=$1 --setenv=FYGO_ESSAI=v021o     --setenv=FYGO_CHAT_ADAPTER_PORT=8098 ${2:+--setenv=FYGO_CHAT_TOOLROUTE=$2} /usr/bin/python3 -m chat.adapter
  for i in $(seq 60); do curl -s -o /dev/null --max-time 2 http://127.0.0.1:8098/health && return 0; sleep 1; done; log "adaptateur muet"; return 1; }
stop(){ systemctl --user stop $U 2>/dev/null; systemctl --user reset-failed $U 2>/dev/null; true; }
cd $C
log "préparation essai-j3"
FYGO_CONFIG=$E/fygo.toml flock $LOCK python3 evals/j3_e2e.py preparer --sortie $M/preparation.json > $M/preparation.log 2>&1; log "préparation rc=$?"
for S in ${STRATS:-modele descriptions hybride regles}; do
  stop; start $E/fygo-donnees.toml $S || continue
  log "D $S début"; FYGO_CONFIG=$E/fygo-donnees.toml flock $LOCK python3 evals/outils_v021_eval.py $S --sortie $M/D-$S.json > $M/D-$S.log 2>&1; log "D $S rc=$?"
done
stop
if [ -z "${SANS_E:-}" ]; then
  start $E/fygo.toml "" && { log "E début"; FYGO_CONFIG=$E/fygo.toml flock $LOCK python3 evals/quotidien_v021.py --sortie $M/E-quotidien.json > $M/E.log 2>&1; log "E rc=$?"
  for i in $(seq 60); do n=$(python3 -c "import sqlite3;print(sqlite3.connect('file:$E/var/fygo.db?mode=ro',uri=True).execute(\"select count(*) from missions where status in ('pending','running')\").fetchone()[0])" 2>/dev/null || echo 0); [ "$n" = 0 ] && break; sleep 10; done
  python3 -c "import sqlite3;[print(r) for r in sqlite3.connect('file:$E/var/fygo.db?mode=ro',uri=True).execute('select id,status,substr(goal,1,80) from missions order by id desc limit 5')]" > $M/E-missions.txt 2>&1; }
  stop
fi
touch $M/STOP; wait $TH; log "fin"
