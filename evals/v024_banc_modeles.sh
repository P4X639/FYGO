#!/bin/bash
# V0.24 A : rc5 sur le jeu n° 13 avec trois modèles (gpt-oss-20b, qwen3.6, gpt-oss-120b), 2 passages alternés, sous verrou GPU
# et garde thermique (GPU 95, CPU 95, NVMe 85 °C ; aucun seuil relevé). Résultats : ~/experiments/fygo-v024-eval/reports-modeles.
C=/home/compte-dev/experiments/fygo-v024-assistant; R=${R:-/home/compte-dev/experiments/fygo-v024-eval/reports-modeles}; mkdir -p "$R"
cd "$C"; python3 docs/mesures-v020/thermo.py "$R/thermo.jsonl" 36000 & TH=$!; sleep 3
python3 /home/compte-dev/experiments/fygo-v023-integ/evals/garde_thermique.py "$R/thermo.jsonl" $(ps -o pgid= $$ | tr -d " ") > "$R/garde.log" 2>&1 & GA=$!
C=$C R=$R FYGO_CONFIG_EVAL=$C/fygo-eval.toml FYGO_EVAL_DB=/home/compte-dev/experiments/fygo-v024-eval/var/fygo.db CONFIGS="${CONFIGS:-rc5 rc5q rc5x}" \
  bash evals/palier5_validation.sh validation_set_13.json 2
kill $TH $GA 2>/dev/null; echo "fin $(date +%T)"
