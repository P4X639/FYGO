#!/usr/bin/env bash
# Installe et démarre les services utilisateur FYGO OS (aucun privilège administrateur).
# À lancer depuis un terminal normal du compte compte-dev : le bac à sable de Claude Code
# n'a accès ni au bus systemd utilisateur ni à ~/.config.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p ~/.config/systemd/user
cp deploy/fygo-llm.service deploy/fygo-ui.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now fygo-llm.service fygo-ui.service
systemctl --user --no-pager status fygo-llm.service fygo-ui.service | head -20
echo "Désinstallation : systemctl --user disable --now fygo-llm fygo-ui && rm ~/.config/systemd/user/fygo-{llm,ui}.service"
