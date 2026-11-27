#!/bin/bash
# V0.23 (chantier D) — une SÉRIE de missions réelles sur l'essai v023d, sous le verrou GPU partagé et la garde thermique.
#   evals/v023_missions/serie.sh NOM_SERIE ID1 ID2 …     (hors bac à sable : systemd --user, GPU, ports locaux)
# Verrou : ~/experiments/.gpu-bench.lock tenu pendant toute la série (le pilote ne le reprend pas : PILOTE_VERROU_EXTERNE=1).
# Garde : thermo.py (un point / 2 s) + garde_thermique.py (GPU 95, CPU 95, NVMe 85 °C) sur le groupe de processus du pilote.
set -u
NOM=$1; shift
D=$HOME/experiments/fygo-v023-missions
E=$HOME/experiments/essais/v023d
OUT=$D/evals/v023_missions
INTEG=$HOME/experiments/fygo-v023-integ
cd "$D" || exit 2
echo "$(date +%T) attente du verrou GPU" >> "$OUT/serie-$NOM.log"
exec flock "$HOME/experiments/.gpu-bench.lock" bash -c '
  echo "$(date +%T) verrou obtenu" >> "'"$OUT"'/serie-'"$NOM"'.log"
  python3 "'"$INTEG"'/docs/mesures-v020/thermo.py" "'"$OUT"'/thermo-'"$NOM"'.jsonl" 30000 & TH=$!
  setsid env FYGO_CONFIG="'"$E"'/fygo.toml" FYGO_CHAT_URL=http://127.0.0.1:8087/v1/chat/completions PILOTE_VERROU_EXTERNE=1 \
      python3 evals/missions_v023.py "'"$OUT"'/resultats-'"$NOM"'.json" "$@" >> "'"$OUT"'/serie-'"$NOM"'.log" 2>&1 & P=$!
  sleep 1
  python3 "'"$INTEG"'/evals/garde_thermique.py" "'"$OUT"'/thermo-'"$NOM"'.jsonl" "$P" >> "'"$OUT"'/serie-'"$NOM"'.log" 2>&1 & G=$!
  wait $P; RC=$?
  kill $TH $G 2>/dev/null
  echo "$(date +%T) fin de série, code $RC" >> "'"$OUT"'/serie-'"$NOM"'.log"
' _ "$@"
