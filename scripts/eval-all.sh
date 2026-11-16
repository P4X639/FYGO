#!/usr/bin/env bash
# Passe la suite agentique sur plusieurs modèles, l'un après l'autre (service fygo-llm requis).
# Usage : [SUITE=agentic_long] scripts/eval-all.sh <étiquette> <répétitions> <modèle>...
# Détaché :  systemd-run --user --unit fygo-eval --collect scripts/eval-all.sh nuit 2 gpt-oss-20b ...
set -uo pipefail
cd "$(dirname "$0")/.."
tag=$1; rep=$2; shift 2
for m in "$@"; do
  python3 -m fygo eval "$m" --suite "${SUITE:-agentic}" --repeat "$rep" > "var/eval-$tag-$m.json" 2> "var/eval-$tag-$m.log"
  echo "$(date +%H:%M:%S) $m rc=$?" >> "var/eval-$tag.done"
done
