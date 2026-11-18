#!/usr/bin/env bash
# Installe et démarre les services utilisateur FYGO OS (aucun privilège administrateur).
# À lancer depuis un terminal normal du compte compte-dev : le bac à sable de Claude Code
# n'a accès ni au bus systemd utilisateur ni à ~/.config.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p ~/.config/systemd/user
cp deploy/fygo-llm.service deploy/fygo-ui.service deploy/fygo-search.service ~/.config/systemd/user/
cp deploy/fygo-backup.service deploy/fygo-backup.timer deploy/fygo-intel-collect.service deploy/fygo-intel-collect.timer \
   deploy/fygo-intel-synthesis.service deploy/fygo-intel-synthesis.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now fygo-llm.service fygo-ui.service fygo-search.service
# fygo-watch.timer (ancienne veille) remplacé par la veille FYGO Intelligence le 18/11/2026 ; `fygo watch` reste lançable à la main
systemctl --user enable --now fygo-backup.timer fygo-intel-collect.timer fygo-intel-synthesis.timer
systemctl --user --no-pager status fygo-llm.service fygo-ui.service fygo-search.service | head -30
echo "Désinstallation : systemctl --user disable --now fygo-llm fygo-ui fygo-search fygo-backup.timer fygo-intel-collect.timer fygo-intel-synthesis.timer && rm ~/.config/systemd/user/fygo-*"
