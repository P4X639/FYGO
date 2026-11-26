#!/bin/bash
# start|stop STRATEGIE — adaptateur d'essai v022o sur 127.0.0.1:8093 (jamais un port de production)
E=$HOME/experiments/essais/v022o; U=fygo-essai-v022o-adapter
stop(){ systemctl --user stop $U 2>/dev/null; systemctl --user reset-failed $U 2>/dev/null; true; }
if [ "$1" = stop ]; then stop; exit 0; fi
stop
systemd-run --user --quiet --unit=$U --working-directory=$E/src --setenv=FYGO_CONFIG=$E/fygo-donnees.toml --setenv=FYGO_ESSAI=v022o \
  --setenv=FYGO_CHAT_ADAPTER_PORT=8093 --setenv=FYGO_CHAT_TOOLTRACE=1 ${2:+--setenv=FYGO_CHAT_TOOLROUTE=$2} /usr/bin/python3 -m chat.adapter
for i in $(seq 60); do curl -s -o /dev/null --max-time 2 http://127.0.0.1:8093/health && exit 0; sleep 1; done
echo "adaptateur muet"; exit 1
