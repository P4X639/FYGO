#!/usr/bin/env bash
# Lance llama-server, attend qu'il réponde, exécute la commande donnée, puis l'arrête.
# Utile là où un service ne survit pas d'une commande à l'autre (bac à sable, CI).
set -u
cd "$(dirname "$0")/.."
mkdir -p var
python3 -m fygo serve-llm ${FYGO_PROFILE:+--profile "$FYGO_PROFILE"} >> var/llama-server.log 2>&1 &
pid=$!
trap 'kill $pid 2>/dev/null; wait $pid 2>/dev/null' EXIT
for _ in $(seq 60); do
  python3 - <<'PY' && break
import sys
from fygo.system import System
sys.exit(0 if all(System().status()["endpoints"].values()) else 1)
PY
  sleep 1
done
"$@"
