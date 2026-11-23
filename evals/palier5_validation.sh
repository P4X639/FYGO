#!/bin/bash
# Protocole de validation du palier 5 (docs/V013-PALIER5-PROTOCOLE.md). Lecture seule pour la production : l'adaptateur
# d'essai tourne sur :8094, avec le code du clone $C et la COPIE de la base désignée par $C/fygo-eval.toml.
# Chaque passage (démarrage de l'adaptateur, jeu complet, arrêt) se fait sous le verrou GPU ; un seul banc à la fois.
# Usage : palier5_validation.sh JEU PASSAGES   ex. palier5_validation.sh validation_set_7.json 2
#   → passages prod-a, rc-a, prod-b, rc-b… (alternés) puis résumé evals/v012_score.py dans $R/resume.json ; fichier $R/fin.
set -u
C=${C:-/home/compte-dev/experiments/fygo-p5}; R=${R:-/home/compte-dev/experiments/fygo-p5-eval/reports}
JEU=$1; N=${2:-2}; mkdir -p "$R"; rm -f "$R/fin"; cd "$C" || exit 1
export PYTHONDONTWRITEBYTECODE=1 FYGO_CONFIG=$C/fygo-eval.toml FYGO_EVAL_DB=${FYGO_EVAL_DB:-/home/compte-dev/experiments/fygo-p5-eval/var/fygo.db}
python3 evals/jeu_independance.py "$JEU" > "$R/independance.json" || { echo "jeu non indépendant : voir $R/independance.json"; touch "$R/fin"; exit 1; }
one() {
  tag=$1; cfg=$2
  case $cfg in
    prod) ENVV="FYGO_CHAT_CONTROLE=1" ;;                                                   # production actuelle (palier 4)
    rc)   ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1" ;;     # palier 5 (V012-DEPLOYMENT, palier 2)
    *) echo "config inconnue $cfg"; return 1 ;;
  esac
  if curl -sf http://127.0.0.1:8094/health >/dev/null; then echo "8094 OCCUPÉ : $tag non lancé"; return 1; fi
  echo "$tag ($cfg) début $(date +%T)"
  env $ENVV FYGO_CHAT_ADAPTER_PORT=8094 setsid python3 -m chat.adapter > /dev/null 2> "$R/$tag-adapter.err" & AP=$!
  for i in $(seq 120); do curl -sf http://127.0.0.1:8094/health >/dev/null && break; sleep 0.5; done
  env $ENVV timeout 7200 python3 evals/audit_run.py "$JEU" assistant_exp > "$R/$tag.json" 2> "$R/$tag.log"
  echo "$tag rc=$? $(date +%T)"
  kill -TERM -$AP 2>/dev/null || kill $AP; sleep 3
  curl -sf http://127.0.0.1:8094/health >/dev/null && { kill -KILL -$AP; sleep 1; }
}
P=""; RC=""
for i in $(seq "$N"); do
  s=$(printf "\\x$(printf %x $((96 + i)))")
  for cfg in prod rc; do
    flock /home/compte-dev/experiments/.gpu-bench.lock bash -c "$(declare -f one); R=$R; JEU=$JEU; one $cfg-$s $cfg"
  done
  P="$P${P:+,}$R/prod-$s.json"; RC="$RC${RC:+,}$R/rc-$s.json"
done
python3 evals/v012_score.py "prod=$JEU:$P" "rc=$JEU:$RC" > "$R/resume.json" 2> "$R/resume.log"
touch "$R/fin"
