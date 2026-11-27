#!/bin/bash
# Protocole de validation du palier 5 (docs/V013-PALIER5-PROTOCOLE.md). Lecture seule pour la production : l'adaptateur
# d'essai tourne sur :8094, avec le code du clone $C et la COPIE de la base désignée par $C/fygo-eval.toml.
# Chaque passage (démarrage de l'adaptateur, jeu complet, arrêt) se fait sous le verrou GPU ; un seul banc à la fois.
# Usage : palier5_validation.sh JEU PASSAGES   ex. palier5_validation.sh validation_set_7.json 2
#   CONFIGS="prod rc rc2" (défaut « prod rc ») : configurations alternées dans cet ordre à chaque passage (V0.19 A2 : rc2 ; V0.20 : rc3).
#   → passages prod-a, rc-a, prod-b, rc-b… (alternés) puis résumé evals/v012_score.py dans $R/resume.json ; fichier $R/fin.
set -u
C=${C:-/home/compte-dev/experiments/fygo-p5}; R=${R:-/home/compte-dev/experiments/fygo-p5-eval/reports}
JEU=$1; N=${2:-2}; mkdir -p "$R"; rm -f "$R/fin"; cd "$C" || exit 1
export PYTHONDONTWRITEBYTECODE=1 FYGO_CONFIG=${FYGO_CONFIG_EVAL:-$C/fygo-eval.toml} FYGO_EVAL_DB=${FYGO_EVAL_DB:-/home/compte-dev/experiments/fygo-p5-eval/var/fygo.db}
[ "${DEV:-0}" = 1 ] || python3 evals/jeu_independance.py "$JEU" > "$R/independance.json" || { echo "jeu non indépendant : voir $R/independance.json"; touch "$R/fin"; exit 1; }
one() {
  tag=$1; cfg=$2
  case $cfg in
    prod) ENVV="FYGO_CHAT_CONTROLE=1" ;;                                                   # production actuelle (palier 4)
    rc)   ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1" ;;     # palier 5 (V012-DEPLOYMENT, palier 2)
    rc2)  ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_ABSTAIN_RECHECK=1" ;;   # palier 5 + revérification (V0.19 A2)
    rc3)  ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_ABSTAIN_RECHECK=1 FYGO_CHAT_FAST_REVISE=1" ;;   # rc2 + révision P3 rapide (V0.20)
    rc4)  ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1" ;;   # rc3 + indice de base + revérification v2 (V0.20 rc4, remplace A2)
    rc5)  ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1" ;;   # rc4 + conclusion plafonnée + budget par parcours, revérification v2 seulement sous 20 s (V0.21)
    rc5q) ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1 FYGO_CHAT_MODEL_FORCE=qwen3.6-35b-a3b" ;;   # V0.24 A : rc5 avec qwen3.6
    rc5x) ENVV="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1 FYGO_CHAT_MODEL_FORCE=gpt-oss-120b" ;;   # V0.24 A : rc5 avec gpt-oss-120b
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
CONFIGS=${CONFIGS:-prod rc}; declare -A F
for i in $(seq "$N"); do
  s=$(printf "\\x$(printf %x $((96 + i)))")
  for cfg in $CONFIGS; do
    flock /home/compte-dev/experiments/.gpu-bench.lock bash -c "$(declare -f one); R=$R; JEU=$JEU; one $cfg-$s $cfg"
    F[$cfg]="${F[$cfg]:-}${F[$cfg]:+,}$R/$cfg-$s.json"
  done
done
ARGS=(); for cfg in $CONFIGS; do ARGS+=("$cfg=$JEU:${F[$cfg]}"); done
python3 evals/v012_score.py "${ARGS[@]}" > "$R/resume.json" 2> "$R/resume.log"
touch "$R/fin"
