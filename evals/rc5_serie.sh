#!/bin/bash
# V0.21 : un passage de palier5_validation.sh avec sondes thermiques et garde thermique (evals/garde_thermique.py).
# Usage : C=$PWD evals/rc5_serie.sh JEU PASSAGES "CONFIGS" DOSSIER   (DEV=1 pour un jeu de développement)
JEU=$1; N=$2; export CONFIGS="$3"; export R=$4; export C=${C:-$PWD}
mkdir -p "$R"
python3 docs/mesures-v020/thermo.py "$R/thermo.jsonl" 14400 & TP=$!
setsid evals/palier5_validation.sh "$JEU" "$N" > "$R/serie.out" 2>&1 & HP=$!
python3 evals/garde_thermique.py "$R/thermo.jsonl" "$HP" >> "$R/garde.log" 2>&1 & GP=$!
wait $HP; rc=$?
kill $TP $GP 2>/dev/null
echo "fin rc=$rc $(date +%T)"
