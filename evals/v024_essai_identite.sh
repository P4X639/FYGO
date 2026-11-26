#!/bin/bash
# V0.24 (chantier E) — essai RÉEL et isolé de l'identité par compte, SANS GPU ni modèle :
#   faux serveur de modèles :8089 (evals/v024_faux_llm.py) · adaptateur d'essai :8097 · portail d'essai :8098 (scripts/essai.py)
#   · Open WebUI d'essai :8088 (même image que la production), identité signée (HS256) transmise à l'adaptateur.
# Configuration d'essai : [chat] identity = "jwt", [ui] auth = "session" ; 3 bases d'essai (alpha, beta, gamma) au contenu
# fictif ; comptes : essai-admin (rôle chat = propriétaire), essai-u1 (chat-lecteur → alpha), essai-u2 (chat-equipe → beta,
# missions). Rien de la production n'est lu ni modifié (pas de copie de base). Usage : creer | relancer | nettoyer
# Hors bac à sable (systemd --user, Podman, ports locaux).
set -e
N=v024id; E=~/experiments/essais/$N; D=~/experiments/fygo-v023-identite; LP=8089; AP=8097; UP=8098; OP=8088
IMG=ghcr.io/open-webui/open-webui:v0.13.3-slim
unit() { systemctl --user stop "$1" 2>/dev/null || true; systemctl --user reset-failed "$1" 2>/dev/null || true; }
llm() {
  unit fygo-essai-$N-llm
  systemd-run --user --unit=fygo-essai-$N-llm -p StandardOutput=append:$E/logs/llm.log -p StandardError=append:$E/logs/llm.log \
    /usr/bin/python3 -I $E/src/evals/v024_faux_llm.py $LP >/dev/null
  for i in $(seq 20); do curl -sf http://127.0.0.1:$LP/health >/dev/null && return; sleep 0.5; done; echo "faux LLM muet" >&2; exit 1
}
adapter() {
  unit fygo-essai-$N-adapter
  systemd-run --user --unit=fygo-essai-$N-adapter --working-directory=$E/src --setenv=FYGO_CONFIG=$E/fygo.toml \
    --setenv=FYGO_ESSAI=$N --setenv=FYGO_CHAT_ADAPTER_PORT=$AP --setenv=FYGO_CHAT_PUBLIC_URL=http://127.0.0.1:$AP \
    --setenv=FYGO_CHAT_DOCS=1 \
    -p StandardOutput=append:$E/logs/adapter.log -p StandardError=append:$E/logs/adapter.err /usr/bin/python3 -m chat.adapter >/dev/null
  for i in $(seq 30); do curl -sf http://127.0.0.1:$AP/health >/dev/null && return; sleep 1; done; echo "adaptateur muet" >&2; exit 1
}
owui() {
  env=$(mktemp $XDG_RUNTIME_DIR/owui-essai-XXXX.env); chmod 600 $env; KEY=$(cat $E/var/chat-adapter-key)
  { echo "OPENAI_API_KEY=$KEY"; echo "OPENAI_API_BASE_URL=http://127.0.0.1:$AP/v1"
    echo "EXTERNAL_DOCUMENT_LOADER_API_KEY=$KEY"; echo "EXTERNAL_DOCUMENT_LOADER_URL=http://127.0.0.1:$AP"
    echo "CONTENT_EXTRACTION_ENGINE=external"; echo "RAG_ALLOWED_FILE_EXTENSIONS=txt,md,csv,pdf,docx"
    echo "RAG_FILE_MAX_SIZE=20"; echo "RAG_FILE_MAX_COUNT=5"
    printf 'ENABLE_FORWARD_USER_INFO_HEADERS=true\nFORWARD_USER_INFO_HEADER_JWT_SECRET=%s\n' "$(cat $E/var/chat-identity-key)"
    for kv in ENABLE_PERSISTENT_CONFIG=false "WEBUI_NAME=FYGO Chat (essai)" WEBUI_URL=http://127.0.0.1:$OP WEBUI_AUTH=true \
      ENABLE_SIGNUP=false DEFAULT_USER_ROLE=pending DEFAULT_LOCALE=fr-FR DEFAULT_MODELS=fygo-assistant ENABLE_TITLE_GENERATION=false \
      ENABLE_TAGS_GENERATION=false ENABLE_FOLLOW_UP_GENERATION=false ENABLE_AUTOCOMPLETE_GENERATION=false \
      ENABLE_RETRIEVAL_QUERY_GENERATION=false ENABLE_SEARCH_QUERY_GENERATION=false ENABLE_OLLAMA_API=false \
      ENABLE_DIRECT_CONNECTIONS=false ENABLE_WEB_SEARCH=false ENABLE_IMAGE_GENERATION=false ENABLE_CODE_INTERPRETER=false \
      ENABLE_EVALUATION_ARENA_MODELS=false ENABLE_COMMUNITY_SHARING=false ENABLE_VERSION_UPDATE_CHECK=false ENABLE_MEMORIES=false \
      ENABLE_CHANNELS=false OFFLINE_MODE=true HF_HUB_OFFLINE=1 RAG_EMBEDDING_ENGINE=openai BYPASS_EMBEDDING_AND_RETRIEVAL=true \
      ANONYMIZED_TELEMETRY=false DO_NOT_TRACK=true SCARF_NO_ANALYTICS=true; do echo "$kv"; done
    [ "${NAV:-1}" = 1 ] && printf 'WEBUI_BANNERS=%s\n' "$(sed "s/8090/$UP/g" <<'JSON'
[{"id":"fygo-nav","type":"info","title":"","dismissible":true,"timestamp":1764000000,"content":"**FYGO OS** · [Documents et bases](http://127.0.0.1:8090/import) · [Missions et agents](http://127.0.0.1:8090/missions) · [Outils et compétences](http://127.0.0.1:8090/#sec-outils) · [Modèles](http://127.0.0.1:8090/labo) · [Observatoire IA](http://127.0.0.1:8090/observatoire) · [Surveillance](http://127.0.0.1:8090/surveillance) · [Administration](http://127.0.0.1:8090/#sec-securite) · état de chaque fonction : [portail](http://127.0.0.1:8090/) · connexion personnelle au portail : écrire `/portail`"}]
JSON
)"
    [ ! -f $E/var/owui-pret ] && { echo "WEBUI_ADMIN_EMAIL=essai-admin@fygo.local"; echo "WEBUI_ADMIN_PASSWORD=$(cat $E/var/pass-admin)"; echo "WEBUI_ADMIN_NAME=Essai Admin"; }
  } > $env
  mkdir -p $E/var/owui
  podman run -d --replace --name fygo-owui-essai-$N --network "pasta:-T,$AP" -p 127.0.0.1:$OP:8080 --env-file $env \
    -v $E/var/owui:/app/backend/data --security-opt no-new-privileges --memory 3g --pids-limit 512 --pull never $IMG >/dev/null
  rm -f $env
  for i in $(seq 150); do curl -sf http://127.0.0.1:$OP/health >/dev/null && return; sleep 2; done; echo "Open WebUI muet" >&2; exit 1
}
case "$1" in
  creer)
    cd $D; python3 scripts/essai.py creer $N --ref v023-identite --depot $D --port $UP | tail -1
    for u in admin u1 u2; do python3 -c "import secrets;print(secrets.token_urlsafe(18))" > $E/var/pass-$u; chmod 600 $E/var/pass-$u; done
    echo "cle-factice-essai" > $E/var/llm-api-key; chmod 600 $E/var/llm-api-key
    python3 - $E/fygo.toml $LP $E/var/llm-api-key <<'PY'
import re, sys
p, lp, key = sys.argv[1], sys.argv[2], sys.argv[3]
t = open(p).read()
t = re.sub(r'(?m)^base_url = "http://127\.0\.0\.1:8080/v1"', f'base_url = "http://127.0.0.1:{lp}/v1"', t, count=1)
t = re.sub(r'(?m)^api_key_file = "[^"]*"', f'api_key_file = "{key}"', t, count=1)
t = re.sub(r'(?m)^(\[ui\]\s*\nhost = "127\.0\.0\.1"\s*\nport = \d+)', r'\1\nauth = "session"\nactions = true', t, count=1)
t = re.sub(r'(?m)^identity = "off"', 'identity = "jwt"', t, count=1)
t = re.sub(r'(?m)^\[chat\.users\].*$', '[chat.users]\n"essai-admin@fygo.local" = "chat"\n"[texte retiré par précaution]" = "chat-lecteur"\n"essai-u2@fygo.local" = "chat-equipe"', t, count=1)
t = re.sub(r'(?m)^\[guardian\.roles\].*$', lambda m: m.group(0) + '\nchat-lecteur = ["kb"]\nchat-equipe = ["kb", "missions"]', t, count=1)
t = re.sub(r'(?m)^\[knowledge\.access\].*$', lambda m: m.group(0) + '\nchat-lecteur = ["alpha"]\nchat-equipe = ["beta"]', t, count=1)
assert t.count('identity = "jwt"') == 1 and 'auth = "session"' in t and '127.0.0.1:8080/v1' not in t
open(p, "w").write(t)
PY
    llm
    cd $E/src
    for b in alpha beta gamma; do
      printf "# Base d'essai %s\n\nCe document fictif décrit le protocole %s. Code de contrôle : %s-%s.\n" $b $b ${b^^} $(python3 -c "import secrets;print(secrets.token_hex(4))") > $E/var/doc-$b.md
      FYGO_CONFIG=$E/fygo.toml python3 -m fygo kb create $b >/dev/null
      FYGO_CONFIG=$E/fygo.toml python3 -m fygo kb add $b $E/var/doc-$b.md >/dev/null
    done
    adapter
    cd $D; python3 scripts/essai.py demarrer $N | tail -1
    owui; touch $E/var/owui-pret
    echo "prêt : Open WebUI http://127.0.0.1:$OP · adaptateur :$AP · portail :$UP · $(git -C $E/src log --oneline -1)";;
  relancer)   # après un commit sur v023-identite : nouvelle extraction de code, données conservées
    git -C $E/src fetch -q $D v023-identite && git -C $E/src checkout -q --detach FETCH_HEAD
    adapter; cd $D; python3 scripts/essai.py arreter $N >/dev/null 2>&1 || true; python3 scripts/essai.py demarrer $N | tail -1
    echo "code d'essai : $(git -C $E/src log --oneline -1)";;
  adaptateur) adapter; echo "adaptateur relancé";;
  owui) owui; echo "Open WebUI relancé";;
  nettoyer)
    unit fygo-essai-$N-adapter; unit fygo-essai-$N-llm
    podman rm -f fygo-owui-essai-$N >/dev/null 2>&1 || true
    [ -d $E/var/owui ] && podman unshare rm -rf $E/var/owui
    cd $D; python3 scripts/essai.py nettoyer $N | tail -1;;
  *) echo "usage : $0 creer | relancer | adaptateur | owui | nettoyer" >&2; exit 2;;
esac
