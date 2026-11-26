#!/usr/bin/env bash
# Lance (ou arrête) Open WebUI dans un conteneur Podman sans privilège, lié à 127.0.0.1.
# L'interface ne connaît que l'adaptateur FYGO (chat/adapter.py, 127.0.0.1:8091) et sa clé propre ;
# son RAG interne, Ollama, la recherche web, la génération d'images et les appels sortants sont désactivés.
# Usage : scripts/openwebui.sh start|run|admin|stop|status|purge   (hors bac à sable ; run = premier plan, pour systemd)
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=${FYGO_OPENWEBUI_NAME:-fygo-openwebui}   # une instance d'essai porte un autre nom : sinon --replace remplacerait la production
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
ENABLE_SIGNUP=${FYGO_OPENWEBUI_SIGNUP:-false}
DEFAULT_USER_ROLE=pending
DEFAULT_LOCALE=fr-FR
DEFAULT_MODELS=fygo-assistant
DEFAULT_PROMPT_SUGGESTIONS=[{"title": ["Interroger la documentation Python", "compréhensions de liste"], "content": "@python-docs Comment fonctionne une compréhension de liste ? Donne un exemple."}, {"title": ["Régler llama-server", "couches sur le GPU"], "content": "@inference-locale Quelle option de llama-server fixe le nombre de couches placées sur le GPU ?"}, {"title": ["Résumer un article", "LoRA"], "content": "@ia-recherche Que propose la méthode LoRA et quel gain mesure-t-elle ?"}, {"title": ["Comparer deux bases", "inférence sur Strix Halo"], "content": "@defi-inference @inference-locale Quels réglages accélèrent l'inférence sur Strix Halo ?"}]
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
    # Lot G (V0.8, préparé, désactivé) : identité de l'utilisateur transmise à l'adaptateur dans un jeton signé (HS256, 300 s).
    # Activer : FYGO_CHAT_IDENTITY=1 dans l'environnement du service ET [chat] identity = "jwt" dans fygo.toml (docs/MULTI-UTILISATEURS.md).
    if [ "${FYGO_CHAT_IDENTITY:-0}" = 1 ]; then
      [ -f var/chat-identity-key ] || { echo "var/chat-identity-key absent : démarrer d'abord l'adaptateur avec [chat] identity = \"jwt\"" >&2; exit 1; }
      printf 'ENABLE_FORWARD_USER_INFO_HEADERS=true\nFORWARD_USER_INFO_HEADER_JWT_SECRET=%s\n' "$(cat var/chat-identity-key)" >> "$envfile"
    fi
    # V0.22 (accord du propriétaire, 26/11) : pièces jointes lues par l'extracteur FYGO de l'adaptateur (PUT /process ; l'image
    # slim n'extrait ni PDF ni DOCX). Activé par FYGO_CHAT_DOCS=1 dans l'environnement du service fygo-chat (drop-in).
    if [ "${FYGO_CHAT_DOCS:-0}" = 1 ]; then
      printf 'CONTENT_EXTRACTION_ENGINE=external\nEXTERNAL_DOCUMENT_LOADER_URL=http://127.0.0.1:%s\nEXTERNAL_DOCUMENT_LOADER_API_KEY=%s\nRAG_ALLOWED_FILE_EXTENSIONS=txt,md,csv,pdf,docx%s\nRAG_FILE_MAX_SIZE=20\nRAG_FILE_MAX_COUNT=5\n' \
        "$ADAPTER_PORT" "$(cat var/chat-adapter-key)" "$( [ "${FYGO_CHAT_OFFICE:-0}" = 1 ] && echo ,xlsx,pptx )" >> "$envfile"
    fi
    # V0.24 (interface candidate, désactivée par défaut) : bandeau de navigation commune vers le portail (mêmes huit entrées
    # que la navigation du portail ; les états sont affichés par le portail). Activer : FYGO_CHAT_NAV=1.
    if [ "${FYGO_CHAT_NAV:-0}" = 1 ]; then
      UIP=${FYGO_UI_PORT:-8090}
      printf 'WEBUI_BANNERS=%s\n' "$(sed "s/8090/$UIP/g" <<'JSON'
[{"id":"fygo-nav","type":"info","title":"","dismissible":true,"timestamp":1764000000,"content":"**FYGO OS** · [Documents et bases](http://127.0.0.1:8090/import) · [Missions et agents](http://127.0.0.1:8090/missions) · [Outils et compétences](http://127.0.0.1:8090/#sec-outils) · [Modèles](http://127.0.0.1:8090/labo) · [Observatoire IA](http://127.0.0.1:8090/observatoire) · [Surveillance](http://127.0.0.1:8090/surveillance) · [Administration](http://127.0.0.1:8090/#sec-securite) · état de chaque fonction : [portail](http://127.0.0.1:8090/) · connexion personnelle au portail : écrire `/portail`"}]
JSON
)" >> "$envfile"
    fi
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
  admin)  # crée le compte administrateur s'il n'existe pas ; identifiants dans var/openwebui/admin-credentials (0600)
    CRED=var/openwebui/admin-credentials
    [ -f "$CRED" ] && { echo "déjà créé : $CRED"; exit 0; }
    for i in $(seq 1 60); do curl -sf "http://127.0.0.1:$PORT/health" >/dev/null && break; sleep 2; done
    pass=$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')
    email=${FYGO_OPENWEBUI_ADMIN:-proprietaire@fygo.local}
    code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$PORT/api/v1/auths/signup" -H 'Content-Type: application/json' \
           --data-binary @- <<<"{\"name\":\"Propriétaire\",\"email\":\"$email\",\"password\":\"$pass\"}")
    [ "$code" = 200 ] || { echo "création refusée (HTTP $code) : un compte existe déjà ?" >&2; exit 1; }
    (umask 077; printf 'courriel : %s\nmot de passe : %s\n(à changer dans Réglages > Compte après la première connexion)\n' "$email" "$pass" > "$CRED")
    echo "compte administrateur créé ; identifiants : $CRED" ;;
  stop) podman rm -f "$NAME" >/dev/null 2>&1 || true; echo "arrêté" ;;
  status) podman ps --filter "name=$NAME" --format '{{.Names}} {{.Status}} {{.Ports}}' ;;
  purge)  # efface comptes et conversations de l'interface (pas les bases FYGO)
    podman rm -f "$NAME" >/dev/null 2>&1 || true
    podman unshare rm -rf "$DATA"; echo "données de l'interface effacées : $DATA" ;;
  *) echo "usage: $0 start|run|admin|stop|status|purge" >&2; exit 2 ;;
esac
