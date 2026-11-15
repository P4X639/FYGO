#!/usr/bin/env bash
# Validation et réglage GPU, à lancer hors bac à sable (terminal normal). Non destructif.
# Mesure chaque modèle sur CPU, Vulkan et ROCm (si utilisable), écrit le plan de calcul
# var/compute-plan.json que le serveur et le routeur appliquent ensuite automatiquement.
set -uo pipefail
cd "$(dirname "$0")/.."
python3 -m fygo doctor
python3 -m fygo autotune
scripts/with-llm.sh bash -c 'for m in gpt-oss-20b qwen3.6-35b-a3b; do python3 -m fygo eval $m --suite hard | python3 -c "import json,sys; d=json.load(sys.stdin); print(d[\"model\"], d[\"scores\"], round(d[\"tps\"] or 0, 1), \"t/s\")"; done'
python3 -m fygo status
