# ROLLBACK — sauvegarde, restauration, retour arrière

## Sauvegarder
    python3 -m fygo backup            # copie cohérente de var/fygo.db + fygo.toml dans ~/backups
    git -C ~/workspace/fygo-os bundle create ~/backups/fygo-os-$(date +%F).bundle --all   # historique Git
Vérifié : `fygo backup` (une sauvegarde produite le 2026-11-15). Non vérifié : le bundle.

## Restaurer l'état
Répété le 2026-11-15 : sauvegarde rechargée dans une instance séparée, contrôle d'intégrité
`ok`, mêmes nombres de lignes que la base en service, recherche plein texte fonctionnelle.
    systemctl --user stop fygo-ui fygo-llm            # si les services sont installés
    cp ~/backups/fygo-AAAAMMJJ-HHMMSS.db ~/workspace/fygo-os/var/fygo.db
    rm -f ~/workspace/fygo-os/var/fygo.db-wal ~/workspace/fygo-os/var/fygo.db-shm
    systemctl --user start fygo-llm fygo-ui

## Annuler une modification du code
    git log --oneline                 # repérer le commit
    git revert <commit>               # crée un commit inverse ; ne réécrit pas l'historique
Une promotion Evolution : `python3 -m fygo evolve rollback <nom>` (testé automatiquement).

## Désinstaller
    systemctl --user disable --now fygo-llm fygo-ui && rm ~/.config/systemd/user/fygo-{llm,ui}.service
    rm -rf ~/upstream/llama.cpp-b12418-vulkan ~/upstream/llama-b12418-vulkan.tar.gz   # moteur
    rm -rf ~/models/*.gguf            # modèles (35 Go)
    rm -rf ~/experiments/*            # clones d'expériences
    podman rmi docker.io/kyuz0/amd-strix-halo-toolboxes:rocm-10.0 docker.io/library/alpine:3.22   # images
Rien d'autre n'a été installé sur le système (voir SYSTEM_CHANGES.md).

## Retirer FYGO Chat (interface conversationnelle)
Voir docs/CHAT.md, section 5 : `scripts/openwebui.sh stop`, `scripts/openwebui.sh purge`, `podman rmi ghcr.io/open-webui/open-webui:v0.13.3-slim`, `rm -f var/chat-adapter-key`. Le noyau n'est pas touché.

## Retirer l'environnement virtuel d'outils
`rm -rf ~/upstream/venv-tools` ; vider `[search] extractor_python` dans `fygo.toml` (sinon repli automatique, sans erreur).

## Annuler la modification du bac à sable
Retirer `sandbox.network.allowAllUnixSockets` de `~/.claude/settings.json` (fait par
l'administrateur ; rétablit le blocage D-001).

## Revenir au bac à sable strict
Remettre `allowUnsandboxedCommands` à `false` dans la configuration de Claude Code
(administrateur). Les services installés continuent de fonctionner ; l'agent ne peut
plus les joindre ni utiliser le GPU.

## Forcer le CPU ou refaire le plan de calcul
    rm var/compute-plan.json && systemctl --user restart fygo-llm     # retour à la détection matérielle
    python3 -m fygo autotune && systemctl --user restart fygo-llm    # nouveau plan mesuré
    FYGO_PROFILE=cpu python3 -m fygo serve-llm                       # CPU forcé, à la main

## Revenir à la livraison V0.1

`git checkout fygo-os-v0.1` puis `systemctl --user restart fygo-llm fygo-ui` ; base : restaurer
`~/backups/fygo-20261116-183513.db` vers `var/fygo.db`, services arrêtés.

## Revenir de la V0.2 à la V0.1
1. `systemctl --user stop fygo-ui fygo-llm`
2. `git checkout fygo-os-v0.1` (ou `git switch -c retour-v0.1 fygo-os-v0.1`). L'étiquette `fygo-os-v0.2-pre` reste disponible.
3. Base : la V0.2 n'ajoute que des tables (`kb*`, `mcp_tools`, `budget_ledger`, `adapters`) ; la V0.1 les ignore. Pour revenir
   aussi sur les données : restaurer `~/backups/fygo-20261116-183513.db` (sauvegarde de la livraison V0.1) à la place de `var/fygo.db`.
4. `systemctl --user start fygo-llm fygo-ui` puis `python3 -m fygo release-check`.
Désactiver une brique sans revenir en arrière : `[knowledge] rerank = false` ; `fygo skills disable <nom>` ; `enabled = false` dans
`[mcp.servers.<nom>]` ; `[brain] mode = "local-only"` (défaut) ; `fygo adapters disable <nom>`.
