#!/bin/bash
# V0.22 — essai isolé du parcours documentaire : adaptateur d'essai :8099 (code de la branche v022-docs, copie de la base,
# FYGO_CHAT_DOCS=1 FYGO_CHAT_WEB=1 + palier 5 rc5 comme la production) et Open WebUI d'essai :8088 (même image, extracteur
# externe = adaptateur d'essai, comptes d'essai A administrateur et B utilisateur). Usage : creer | relancer | nettoyer
set -e
N=v022docs; E=~/experiments/essais/$N; D=~/experiments/fygo-v022-docs; AP=8096; OP=8088
RC5="FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1 FYGO_CHAT_FAST_CONCLUDE=1 FYGO_CHAT_DEADLINE=1"
adapter() {
  systemctl --user stop fygo-essai-$N-adapter 2>/dev/null || true
  args=(); for v in $RC5 FYGO_CHAT_DOCS=1 FYGO_CHAT_WEB=1; do args+=(--setenv=$v); done
  systemd-run --user --unit=fygo-essai-$N-adapter --working-directory=$E/src --setenv=FYGO_CONFIG=${CONF:-$E/fygo.toml} \
    --setenv=FYGO_ESSAI=$N --setenv=FYGO_CHAT_ADAPTER_PORT=$AP "${args[@]}" \
    -p StandardOutput=append:$E/logs/adapter.log -p StandardError=append:$E/logs/adapter.err /usr/bin/python3 -m chat.adapter >/dev/null
  for i in $(seq 30); do curl -sf http://127.0.0.1:$AP/health >/dev/null && return; sleep 1; done; echo "adaptateur muet" >&2; exit 1
}
owui() {
  env=$(mktemp $XDG_RUNTIME_DIR/owui-essai-XXXX.env); chmod 600 $env; KEY=$(cat $E/var/chat-adapter-key)
  { echo "OPENAI_API_KEY=$KEY"; echo "EXTERNAL_DOCUMENT_LOADER_API_KEY=$KEY"
    sed -e "s#8096#$AP#g" $D/evals/v021_essai_owui.env
    [ "${JWT:-0}" = 1 ] && printf 'ENABLE_FORWARD_USER_INFO_HEADERS=true\nFORWARD_USER_INFO_HEADER_JWT_SECRET=%s\n' "$(cat $E/var/chat-identity-key)"
    [ -f $E/var/owui-admin-pass ] && [ ! -f $E/var/owui-pret ] && { echo "WEBUI_ADMIN_EMAIL=essai-a@fygo.local"; echo "WEBUI_ADMIN_PASSWORD=$(cat $E/var/owui-admin-pass)"; echo "WEBUI_ADMIN_NAME=Essai A"; }
  } > $env
  mkdir -p $E/var/owui
  podman run -d --replace --name fygo-owui-essai-$N --network "pasta:-T,$AP" -p 127.0.0.1:$OP:8080 --env-file $env \
    -v $E/var/owui:/app/backend/data --security-opt no-new-privileges --memory 3g --pids-limit 512 --pull never \
    ghcr.io/open-webui/open-webui:v0.13.3-slim >/dev/null
  rm -f $env
  for i in $(seq 120); do curl -sf http://127.0.0.1:$OP/health >/dev/null && return; sleep 2; done; echo "Open WebUI muet" >&2; exit 1
}
case "$1" in
  creer)
    cd $D; python3 scripts/essai.py creer $N --ref v022-docs --depot $D --port $AP --copie-base | tail -1
    python3 -c "import secrets;print(secrets.token_urlsafe(18))" > $E/var/owui-admin-pass; chmod 600 $E/var/owui-admin-pass
    sed 's#^url = "http://127.0.0.1:8888"#url = "http://127.0.0.1:8087"#' $E/fygo.toml > $E/fygo-faux.toml
    adapter; owui; touch $E/var/owui-pret
    python3 - "$OP" "$E/var/owui-admin-pass" <<'PY'
import json, sys, urllib.request
port, pw = sys.argv[1], open(sys.argv[2]).read().strip()
def h(m, u, t=None, d=None):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{u}", json.dumps(d).encode() if d else None,
                               {"Content-Type": "application/json", **({"Authorization": "Bearer " + t} if t else {})}, method=m)
    return json.load(urllib.request.urlopen(r))
t = h("POST", "/api/v1/auths/signin", d={"email": "essai-a@fygo.local", "password": pw})["token"]
print("compte B :", h("POST", "/api/v1/auths/add", t, {"name": "Essai B", "email": "essai-b@fygo.local", "password": pw, "role": "user"})["role"])
PY
    echo "prêt $(cat $E/essai.json | python3 -c 'import json,sys;print(json.load(sys.stdin).get("commit"))')";;
  relancer)   # après un commit sur v022-docs : nouvelle extraction de code, données Open WebUI conservées
    systemctl --user stop fygo-essai-$N-adapter 2>/dev/null || true
    git -C $E/src fetch -q $D v022-docs && git -C $E/src checkout -q --detach FETCH_HEAD; adapter; echo "adaptateur sur $(git -C $E/src log --oneline -1)";;
  faux)  CONF=$E/fygo-faux.toml adapter; echo "adaptateur sur le faux moteur :8087";;
  jwt)   # identité signée d'Open WebUI : A = propriétaire (chat), B = chat-lecteur (python-docs seulement) — fygo-jwt.toml
    CONF=$E/fygo-jwt.toml adapter; JWT=1 owui; echo "identité jwt active";;
  sansjwt) adapter; owui; echo "identité désactivée (comme la production)";;
  nettoyer)
    systemctl --user stop fygo-essai-$N-adapter 2>/dev/null || true; podman rm -f fygo-owui-essai-$N >/dev/null 2>&1 || true
    podman unshare rm -rf $E/var/owui; cd $D; python3 scripts/essai.py nettoyer $N | tail -1;;
esac
