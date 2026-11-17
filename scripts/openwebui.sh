#!/usr/bin/env bash
# Lance (ou arrête) Open WebUI dans un conteneur Podman sans privilège, lié à 127.0.0.1.
# L'interface ne connaît que l'adaptateur FYGO (chat/adapter.py, 127.0.0.1:8091) et sa clé propre ;
# son RAG interne, Ollama, la recherche web, la génération d'images et les appels sortants sont désactivés.
# Usage : scripts/openwebui.sh start|run|stop|status|purge   (hors bac à sable ; run = premier plan, pour systemd)
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=fygo-openwebui
IMAGE=${FYGO_OPENWEBUI_IMAGE:-ghcr.io/open-webui/open-webui:v0.13.3-slim}
PORT=${FYGO_OPENWEBUI_PORT:-8092}
ADAPTER_PORT=${FYGO_CHAT_ADAPTER_PORT:-8091}
DATA=${FYGO_OPENWEBUI_DATA:-$PWD/var/openwebui/data}
ACTION=${1:-status}
case "$ACTION" in
  start|run)
    [ -f var/chat-adapter-key ] || { echo "clé absente : lancer d'abord l'adaptateur (python3 -m chat.adapter)" >&2; exit 1; }
    mkdir -p "$DATA"
    envfile=$(mktemp "${XDG_RUNTIME_DIR:-/tmp}/fygo-owui-XXXXXX.env")   # la clé ne passe ni par la ligne de commande ni par les journaux
    trap 'rm -f "$envfile"' EXIT
    chmod 600 "$envfile"
    cat > "$envfile" <<EOF
OPENAI_API_KEY=$(cat var/chat-adapter-key)
OPENAI_API_BASE_URL=http://127.0.0.1:$ADAPTER_PORT/v1
ENABLE_PERSISTENT_CONFIG=false
WEBUI_NAME=FYGO Chat
WEBUI_URL=http://127.0.0.1:$PORT
WEBUI_AUTH=true
ENABLE_SIGNUP=${FYGO_OPENWEBUI_SIGNUP:-true}
DEFAULT_USER_ROLE=pending
DEFAULT_LOCALE=fr-FR
DEFAULT_MODELS=fygo-rag
TASK_MODEL_EXTERNAL=fygo-fast
ENABLE_TITLE_GENERATION=true
ENABLE_TAGS_GENERATION=false
ENABLE_FOLLOW_UP_GENERATION=false
ENABLE_AUTOCOMPLETE_GENERATION=false
ENABLE_RETRIEVAL_QUERY_GENERATION=false
ENABLE_SEARCH_QUERY_GENERATION=false
ENABLE_OLLAMA_API=false
ENABLE_DIRECT_CONNECTIONS=false
ENABLE_WEB_SEARCH=false
ENABLE_IMAGE_GENERATION=false
ENABLE_CODE_INTERPRETER=false
ENABLE_EVALUATION_ARENA_MODELS=false
ENABLE_COMMUNITY_SHARING=false
ENABLE_VERSION_UPDATE_CHECK=false
ENABLE_MEMORIES=false
ENABLE_CHANNELS=false
OFFLINE_MODE=true
HF_HUB_OFFLINE=1
RAG_EMBEDDING_ENGINE=openai
BYPASS_EMBEDDING_AND_RETRIEVAL=true
ANONYMIZED_TELEMETRY=false
DO_NOT_TRACK=true
SCARF_NO_ANALYTICS=true
EOF
    # pasta -T : le 127.0.0.1:$ADAPTER_PORT du conteneur rejoint celui de l'hôte, et rien d'autre de l'hôte.
    args=(--replace --name "$NAME" --network "pasta:-T,$ADAPTER_PORT" -p "127.0.0.1:$PORT:8080"
          --env-file "$envfile" -v "$DATA:/app/backend/data"
          --security-opt no-new-privileges --memory 3g --pids-limit 512 --pull never "$IMAGE")
    if [ "$ACTION" = run ]; then
      podman run --rm "${args[@]}"
      exit $?
    fi
    podman run -d "${args[@]}" >/dev/null
    echo "FYGO Chat (Open WebUI) : http://127.0.0.1:$PORT" ;;
  stop) podman rm -f "$NAME" >/dev/null 2>&1 || true; echo "arrêté" ;;
  status) podman ps --filter "name=$NAME" --format '{{.Names}} {{.Status}} {{.Ports}}' ;;
  purge)  # efface comptes et conversations de l'interface (pas les bases FYGO)
    podman rm -f "$NAME" >/dev/null 2>&1 || true
    podman unshare rm -rf "$DATA"; echo "données de l'interface effacées : $DATA" ;;
  *) echo "usage: $0 start|run|stop|status|purge" >&2; exit 2 ;;
esac
