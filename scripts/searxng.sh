#!/usr/bin/env bash
# Lance (ou arrête) SearXNG dans un conteneur Podman sans privilège, lié à 127.0.0.1.
# Usage : scripts/searxng.sh start|run|stop|status   (hors bac à sable ; run = premier plan, pour systemd)
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=fygo-searxng
IMAGE=${FYGO_SEARXNG_IMAGE:-docker.io/searxng/searxng:latest}
PORT=${FYGO_SEARXNG_PORT:-8888}
CONF=var/searxng/settings.yml
ACTION=${1:-status}
case "$ACTION" in
  start|run)
    mkdir -p var/searxng
    if [ ! -f "$CONF" ]; then
      key=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
      sed "s/@SECRET@/$key/" deploy/searxng/settings.yml.in > "$CONF"
      chmod 644 "$CONF"
    fi
    args=(--replace --name "$NAME" -p "127.0.0.1:$PORT:8080"
          -v "$PWD/$CONF:/etc/searxng/settings.yml:ro"
          --security-opt no-new-privileges --memory 1g --pids-limit 256 --pull never "$IMAGE")
    if [ "$ACTION" = run ]; then
      exec podman run --rm "${args[@]}"
    fi
    podman run -d "${args[@]}" >/dev/null
    echo "SearXNG : http://127.0.0.1:$PORT" ;;
  stop) podman rm -f "$NAME" >/dev/null 2>&1 || true; echo "arrêté" ;;
  status) podman ps --filter "name=$NAME" --format '{{.Names}} {{.Status}} {{.Ports}}' ;;
  *) echo "usage: $0 start|run|stop|status" >&2; exit 2 ;;
esac
