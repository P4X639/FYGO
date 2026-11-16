#!/usr/bin/env bash
# Télécharge le corpus public de la base de démonstration (kb/demo-sources.tsv) dans ~/experiments/kb-demo.
# Rejouable : un fichier déjà présent n'est pas retéléchargé. Trois secondes entre deux requêtes arXiv.
set -u
DEST="${1:-$HOME/experiments/kb-demo}"; LIST="$(dirname "$0")/../kb/demo-sources.tsv"
while IFS=$'\t' read -r dir name url lic; do
  case "$dir" in \#*|"") continue;; esac
  mkdir -p "$DEST/$dir"; out="$DEST/$dir/$name"
  [ -s "$out" ] && continue
  if curl -sL --fail --max-time 120 -A "kb-fetch/1.0" -o "$out.part" "$url"; then mv "$out.part" "$out"; echo "ok   $dir/$name"
  else rm -f "$out.part"; echo "ÉCHEC $dir/$name $url"; fi
  case "$url" in *arxiv.org*) sleep 3;; esac
done < "$LIST"
if [ -s "$DEST/python/python-docs-text.tar.bz2" ] && [ ! -d "$DEST/python/text" ]; then
  mkdir -p "$DEST/python/text" && tar -xjf "$DEST/python/python-docs-text.tar.bz2" -C "$DEST/python/text" --strip-components=1 --no-same-owner
fi
