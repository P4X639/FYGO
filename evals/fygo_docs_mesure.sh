#!/bin/bash
# Mesure V0.20 (docs/V020-FYGO-DOCS.md) : FYGO Assistant de PRODUCTION (palier 4, FYGO_CHAT_CONTROLE=1) sur le jeu gelé
# evals/fygo_docs_20.json, avec l'ANCIENNE indexation de fygo-docs (copie var-old) puis la NOUVELLE (copie var-new).
# Adaptateur d'essai sur :8093 (code de ce clone, copie de la base désignée par FYGO_CONFIG) ; lecture seule pour la production.
# Chaque passage sous le verrou GPU ; températures relevées en parallèle (docs/mesures-v020/thermo.py).
# Usage : fygo_docs_mesure.sh [PASSAGES]   → $R/{old,new}-a.json, $R/resume.json, $R/thermo-*.jsonl
set -u
C=$(cd "$(dirname "$0")/.." && pwd); E=${E:-/home/compte-dev/experiments/fygo-docs-eval}; R=${R:-$E/reports}
N=${1:-1}; JEU=fygo_docs_20.json; PORT=8093; mkdir -p "$R"; cd "$C" || exit 1
export PYTHONDONTWRITEBYTECODE=1 FYGO_AUDIT_EXP_URL=http://127.0.0.1:$PORT/v1/chat/completions
python3 evals/jeu_independance.py "$JEU" > "$R/independance.json" || { echo "jeu non indépendant"; exit 1; }
one() {
  tag=$1; export FYGO_CONFIG=$E/fygo-var-$2.toml
  if curl -sf http://127.0.0.1:$PORT/health >/dev/null; then echo "$PORT OCCUPÉ : $tag non lancé"; return 1; fi
  python3 docs/mesures-v020/thermo.py "$R/thermo-$tag.jsonl" 3600 & TP=$!
  echo "$tag début $(date +%T)"
  env FYGO_CHAT_CONTROLE=1 FYGO_CHAT_ADAPTER_PORT=$PORT setsid python3 -m chat.adapter > /dev/null 2> "$R/$tag-adapter.err" & AP=$!
  for i in $(seq 120); do curl -sf http://127.0.0.1:$PORT/health >/dev/null && break; sleep 0.5; done
  env FYGO_CHAT_CONTROLE=1 timeout 3600 python3 evals/audit_run.py "$JEU" assistant_exp > "$R/$tag.json" 2> "$R/$tag.log"
  echo "$tag rc=$? $(date +%T)"
  kill -TERM -$AP 2>/dev/null || kill $AP; kill $TP 2>/dev/null; sleep 3
  curl -sf http://127.0.0.1:$PORT/health >/dev/null && { kill -KILL -$AP; sleep 1; }
}
for i in $(seq "$N"); do
  s=$(printf "\\x$(printf %x $((96 + i)))")
  for cfg in old new; do
    flock /home/compte-dev/experiments/.gpu-bench.lock bash -c "$(declare -f one); E=$E; R=$R; JEU=$JEU; PORT=$PORT; one $cfg-$s $cfg"
  done
done
