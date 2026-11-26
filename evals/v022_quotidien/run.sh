#!/bin/bash
# V0.22 A : 32 scénarios quotidiens (evals/quotidien_v021.json) sur un adaptateur d'ESSAI configuré comme la production du 26/11
# (rc5 + documents + web), copie de la base de production + base essai-j3 ; puis 24 scénarios sur la PRODUCTION réelle (:8091),
# sans les scénarios qui exigent essai-j3, la base de l'utilisateur (D1) ou le lancement effectif d'une mission (M1).
set -u
E=$HOME/experiments/essais/v022a; O=$1; mkdir -p "$O"; cd "$(dirname "$0")/../.."
FL="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1 FYGO_CHAT_DOCS=1 FYGO_CHAT_WEB=1"
SE=(); for v in $FL; do SE+=(--setenv=$v); done
python3 docs/mesures-v020/thermo.py "$O/thermo.jsonl" 7200 & TP=$!
flock "$HOME/experiments/.gpu-bench.lock" bash -c "
  systemd-run --user --quiet --unit=fygo-essai-v022a-adapter --working-directory=$E/src --setenv=FYGO_CONFIG=$E/fygo.toml \
    --setenv=FYGO_ESSAI=v022a --setenv=FYGO_CHAT_ADAPTER_PORT=8097 ${SE[*]} /usr/bin/python3 -m chat.adapter
  for i in \$(seq 30); do curl -sf http://127.0.0.1:8097/health >/dev/null && break; sleep 1; done
  FYGO_CONFIG=$E/fygo.toml FYGO_CHAT_URL=http://127.0.0.1:8097/v1/chat/completions python3 evals/quotidien_v021.py --sortie $O/essai-rc5.json > $O/essai-rc5.log 2>&1
  systemctl --user stop fygo-essai-v022a-adapter
  FYGO_CONFIG=$HOME/workspace/fygo-os/fygo.toml FYGO_CHAT_URL=http://127.0.0.1:8091/v1/chat/completions python3 evals/quotidien_v021.py --sortie $O/prod-rc5.json G1 G2 G3 G4 P1 P2 P3 P4 P5 P6 S2 R1 R2 R3 C1 C2 C3 C4 M2 M3 X2 X3 N2 N3 > $O/prod-rc5.log 2>&1
"
kill $TP; echo "fin $(date +%T)"
