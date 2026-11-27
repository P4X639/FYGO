#!/bin/bash
# V0.24 chantier C — passage unique du jeu GELÉ outils_v023 (71 scénarios) sur la stratégie « mixte », essai v023o
# (adaptateur 127.0.0.1:8096, configuration rc5), sous verrou GPU, sonde thermique + garde (GPU 95 °C, CPU 95 °C, NVMe 85 °C).
# À lancer avec setsid (la garde arrête le groupe de processus de ce script).
set -u
M=$HOME/experiments/v023-outils-mesures; E=$HOME/experiments/essais/v023o; LOCK=$HOME/experiments/.gpu-bench.lock
I=$HOME/experiments/fygo-v023-integ; S=${1:-mixte}; T=${2:-A}
export FYGO_CONFIG=$E/fygo.toml FYGO_CHAT_URL=http://127.0.0.1:8096/v1/chat/completions FYGO_JEU_OUTILS=${FYGO_JEU_OUTILS:-outils_v023.json}
log(){ echo "$(date '+%F %T') $*" | tee -a $M/serie.log; }
trap '$M/adapt.sh stop; log "interrompu (signal)"; exit 5' TERM INT
python3 $I/docs/mesures-v020/thermo.py $M/thermo-$T.jsonl 14400 & TH=$!
python3 $I/evals/garde_thermique.py $M/thermo-$T.jsonl $$ >> $M/garde.log 2>&1 & G=$!
$M/adapt.sh start $S || { log "$S : adaptateur muet"; kill $TH $G; exit 1; }
log "$S ($T) : adaptateur prêt ; attente du verrou GPU"
cd $E/src
flock $LOCK bash -c '
  if systemctl --user list-units "fygo-mission-*" --no-legend | grep -q .; then echo "mission en cours : passage abandonné"; exit 4; fi
  sha256sum evals/$FYGO_JEU_OUTILS
  exec python3 evals/outils_v023_eval.py '"$S"' --sortie '"$M"'/C-'"$S"'-'"$T"'.json' > $M/C-$S-$T.log 2>&1
RC=$?
log "$S ($T) : rc=$RC"
$M/adapt.sh stop
kill $TH $G 2>/dev/null; wait $TH 2>/dev/null
gzip -f $M/thermo-$T.jsonl
log "fin"
