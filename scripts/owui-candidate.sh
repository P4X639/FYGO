#!/usr/bin/env bash
# Instance d'essai d'une nouvelle version d'Open WebUI, À CÔTÉ de la production (docs/PROTOCOLE-COMPARAISON.md, partie B).
#
#   scripts/owui-candidate.sh plan    TAG   # montre ce qui serait fait ; ne touche à rien
#   scripts/owui-candidate.sh start   TAG   # copie jetable des données, conteneur owui-candidat sur 127.0.0.1:8093
#   scripts/owui-candidate.sh measure TAG   # mêmes mesures sur la production (8092) et le candidat (8093)
#   scripts/owui-candidate.sh remove  TAG   # supprime le conteneur et la copie (l'image reste : décision du propriétaire)
#
# Garanties : AUCUN téléchargement (l'image doit déjà être présente : `podman pull` relève de l'accord du propriétaire ;
# le lancement passe `--pull never`) ; la production (conteneur fygo-openwebui, port 8092, var/openwebui/data) n'est ni
# arrêtée, ni modifiée : le candidat a son propre nom, son port, et une COPIE des données sur laquelle s'appliquent les
# migrations de schéma de la nouvelle version. Écoute sur 127.0.0.1 seulement.
set -euo pipefail
cd "$(dirname "$0")/.."
ACTION=${1:-}; TAG=${2:-}
[[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-slim)?$ ]] || { echo "usage: $0 plan|start|measure|remove vX.Y.Z[-slim]" >&2; exit 2; }
IMAGE=ghcr.io/open-webui/open-webui:$TAG
NAME=owui-candidat PORT=8093 PROD_PORT=8092
DIR=$HOME/experiments/owui-$TAG
PROD_DATA=$PWD/var/openwebui/data

have_image() { podman image exists "$IMAGE" 2>/dev/null; }

case "$ACTION" in
  plan)
    echo "image candidate : $IMAGE — $(have_image && echo présente || echo 'ABSENTE : téléchargement soumis à l'\''accord du propriétaire')"
    echo "production      : $(podman ps --filter name=^fygo-openwebui$ --format '{{.Image}} {{.Status}}' 2>/dev/null || echo '?') (inchangée)"
    echo "copie jetable   : $PROD_DATA → $DIR/data ($(du -sh "$PROD_DATA" 2>/dev/null | cut -f1))"
    echo "candidat        : conteneur $NAME, http://127.0.0.1:$PORT, adaptateur partagé 127.0.0.1:8091"
    echo "mesures         : $0 measure $TAG ; retrait : $0 remove $TAG" ;;
  start)
    have_image || { echo "refusé : image $IMAGE absente ; aucun téléchargement n'est fait par ce script (accord du propriétaire requis)" >&2; exit 3; }
    [ "$(podman ps -a --filter name=^$NAME$ --format '{{.Names}}')" ] && { echo "refusé : $NAME existe déjà ($0 remove $TAG)" >&2; exit 4; }
    mkdir -p "$DIR"
    [ -d "$DIR/data" ] || podman unshare cp -a "$PROD_DATA" "$DIR/data"     # fichiers possédés par l'espace de noms du conteneur
    FYGO_OPENWEBUI_NAME=$NAME FYGO_OPENWEBUI_PORT=$PORT FYGO_OPENWEBUI_DATA=$DIR/data FYGO_OPENWEBUI_IMAGE=$IMAGE \
      scripts/openwebui.sh start
    for i in $(seq 1 90); do curl -sf "http://127.0.0.1:$PORT/health" >/dev/null && break; sleep 2; done
    podman logs "$NAME" > "$DIR/demarrage.log" 2>&1 || true
    echo "migrations et démarrage : $DIR/demarrage.log ($(grep -ciE 'error|traceback' "$DIR/demarrage.log" || true) ligne(s) d'erreur)" ;;
  measure)
    out=$DIR/mesures-$(date +%Y%m%d-%H%M%S).txt; mkdir -p "$DIR"
    {
      for p in "$PROD_PORT:fygo-openwebui" "$PORT:$NAME"; do
        port=${p%%:*} name=${p#*:}
        echo "== $name (127.0.0.1:$port) : $(podman inspect -f '{{.ImageName}}' "$name" 2>/dev/null)"
        for i in 1 2 3 4 5; do curl -s -o /dev/null -w "accueil %{http_code} %{time_total}s\n" "http://127.0.0.1:$port/"; done
        podman stats --no-stream --format '{{.Name}} mémoire {{.MemUsage}} CPU {{.CPUPerc}}' "$name" 2>/dev/null
        OWUI_URL=http://127.0.0.1:$port python3 -m chat.validate_v08 2>&1 | tail -5 || true
      done
    } | tee "$out"
    echo "résultats : $out" ;;
  remove)
    podman rm -f "$NAME" >/dev/null 2>&1 || true
    [ -d "$DIR/data" ] && podman unshare rm -rf "$DIR/data"
    echo "candidat retiré ; image $IMAGE conservée (podman rmi $IMAGE si elle est écartée)" ;;
  *) echo "usage: $0 plan|start|measure|remove vX.Y.Z[-slim]" >&2; exit 2 ;;
esac
