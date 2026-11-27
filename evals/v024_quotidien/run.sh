#!/bin/bash
# V0.24 H : 32 scénarios quotidiens (evals/quotidien_v021.json) sur un adaptateur d'ESSAI de v023-rc1 configuré comme la production
# (rc5 + documents + web) ; copie de la base de production + base essai-j3. PAS de passage sur la production (campagne J6).
E=/home/compte-dev/experiments/essais/v023j; O=/home/compte-dev/experiments/v024-quotidien; cd $E/src
FL="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1 FYGO_CHAT_DOCS=1 FYGO_CHAT_WEB=1"
SE=(); for v in $FL; do SE+=(--setenv=$v); done
python3 docs/mesures-v020/thermo.py "$O/thermo.jsonl" 7200 & TP=$!; sleep 2
python3 /home/compte-dev/experiments/fygo-v023-integ/evals/garde_thermique.py "$O/thermo.jsonl" $(ps -o pgid= $$ | tr -d " ") > "$O/garde.log" 2>&1 & GA=$!
flock /home/compte-dev/experiments/.gpu-bench.lock bash -c "
  systemd-run --user --quiet --unit=fygo-essai-v023j-adapter --working-directory=$E/src --setenv=FYGO_CONFIG=$E/fygo.toml     --setenv=FYGO_ESSAI=v023j --setenv=FYGO_CHAT_ADAPTER_PORT=8098 ${SE[*]} /usr/bin/python3 -m chat.adapter
  for i in \$(seq 30); do curl -sf http://127.0.0.1:8098/health >/dev/null && break; sleep 1; done
  FYGO_CONFIG=$E/fygo.toml FYGO_CHAT_URL=http://127.0.0.1:8098/v1/chat/completions python3 evals/quotidien_v021.py --sortie $O/essai-rc1.json > $O/essai-rc1.log 2>&1
  systemctl --user stop fygo-essai-v023j-adapter
"
kill $TP $GA 2>/dev/null; echo "fin $(date +%T)"
