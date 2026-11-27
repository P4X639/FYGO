#!/bin/bash
# start|stop STRATEGIE — adaptateur d'essai v023o sur 127.0.0.1:8096 (port d'essai ; jamais un port de production)
# Configuration rc5 (copie des variables du drop-in de production 10-palier5-rc5.conf) + documents joints (20-documents.conf).
E=$HOME/experiments/essais/v023o; U=fygo-essai-v023o-adapter
stop(){ systemctl --user stop $U 2>/dev/null; systemctl --user reset-failed $U 2>/dev/null; true; }
if [ "$1" = stop ]; then stop; exit 0; fi
stop
RC5="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1 FYGO_CHAT_DOCS=1"
systemd-run --user --quiet --unit=$U --working-directory=$E/src --setenv=FYGO_CONFIG=$E/fygo.toml --setenv=FYGO_ESSAI=v023o \
  --setenv=FYGO_CHAT_ADAPTER_PORT=8096 --setenv=FYGO_CHAT_TOOLTRACE=1 $(for v in $RC5; do echo --setenv=$v; done) \
  ${2:+--setenv=FYGO_CHAT_TOOLROUTE=$2} /usr/bin/python3 -m chat.adapter
for i in $(seq 60); do curl -s -o /dev/null --max-time 2 http://127.0.0.1:8096/health && exit 0; sleep 1; done
echo "adaptateur muet"; exit 1
