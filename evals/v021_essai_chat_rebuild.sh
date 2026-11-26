#!/bin/bash
# Reconstruit l'essai v021chat sur la tête de v021-chat (données Open WebUI d'essai conservées), relance adaptateur et conteneur.
set -e
cd ~/experiments/fygo-v021-chat; E=~/experiments/essais/v021chat; K=~/experiments/owui-essai-v021chat
systemctl --user stop fygo-essai-v021chat-adapter 2>/dev/null || true
podman rm -f fygo-owui-essai-v021chat >/dev/null
podman unshare mv $E/var/owui $K/owui; cp $E/serie.sh $K/
python3 scripts/essai.py nettoyer v021chat | tail -1
python3 scripts/essai.py creer v021chat --ref v021-chat --depot ~/experiments/fygo-v021-chat --port 8096 --copie-base | tail -1
podman unshare mv $K/owui $E/var/owui; cp $K/owui-admin-pass $E/var/; cp $K/serie.sh $E/
sed 's#^url = "http://127.0.0.1:8888"#url = "http://127.0.0.1:8087"#' $E/fygo.toml > $E/fygo-faux.toml
systemd-run --user --unit=fygo-essai-v021chat-adapter --working-directory=$E/src --setenv=FYGO_CONFIG=$E/fygo.toml --setenv=FYGO_ESSAI=v021chat --setenv=FYGO_CHAT_ADAPTER_PORT=8096 --setenv=FYGO_CHAT_DOCS=1 --setenv=FYGO_CHAT_WEB=1 -p StandardOutput=append:$E/logs/adapter.log -p StandardError=append:$E/logs/adapter.err /usr/bin/python3 -m chat.adapter >/dev/null 2>&1
for i in $(seq 20); do curl -sf http://127.0.0.1:8096/health >/dev/null && break; sleep 1; done
env=$(mktemp $XDG_RUNTIME_DIR/owui-essai-XXXX.env); chmod 600 $env; KEY=$(cat $E/var/chat-adapter-key)
{ echo "OPENAI_API_KEY=$KEY"; echo "EXTERNAL_DOCUMENT_LOADER_API_KEY=$KEY"; cat $K/owui.env; } > $env
podman run -d --replace --name fygo-owui-essai-v021chat --network "pasta:-T,8096" -p 127.0.0.1:8086:8080 --env-file $env -v $E/var/owui:/app/backend/data --security-opt no-new-privileges --memory 3g --pids-limit 512 --pull never ghcr.io/open-webui/open-webui:v0.13.3-slim >/dev/null
rm -f $env
for i in $(seq 90); do curl -sf http://127.0.0.1:8086/health >/dev/null && break; sleep 2; done
echo "prêt $(git -C $E/src log --oneline -1 2>/dev/null || cat $E/essai.json | grep commit)"
