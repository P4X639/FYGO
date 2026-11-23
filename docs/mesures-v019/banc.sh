#!/bin/bash
# Chantier E (mission 12 h) : micro-lot (-ub) et flash attention sur la lecture d'invite longue (RAG) — llama-bench b12418
# Vulkan (binaire de production), modèles de production, sous le verrou GPU partagé. Ne touche pas au routeur de production.
set -u
D=$(dirname "$0"); B=~/upstream/llama.cpp-b12418-vulkan/llama-b12418/llama-bench; rm -f "$D/fin"
run() {  # nom fichier-modèle
  echo "$1 début $(date +%T)" >> "$D/journal.txt"
  timeout 3600 "$B" -m ~/models/$2 -p 512,4096 -n 128 -ub 512,1024,2048 -fa 0,1 -ngl 99 -r 3 -o json > "$D/$1.json" 2> "$D/$1.err"
  echo "$1 fin rc=$? $(date +%T)" >> "$D/journal.txt"
}
free -g > "$D/memoire-avant.txt"
flock ~/experiments/.gpu-bench.lock bash -c "$(declare -f run); D=$D; B=$B; run gpt-oss-20b gpt-oss-20b-MXFP4.gguf; run qwen3.6-35b-a3b Qwen3.6-35B-A3B-UD-Q4_K_M.gguf"
free -g > "$D/memoire-apres.txt"; touch "$D/fin"
