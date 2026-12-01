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

## Revenir de la V0.7.0 à la V0.6.0 (en cas de régression)

Exercé le 17/11 **dans un clone** (pas sur les services en marche) : code `v0.6.0` + copie de la base actuelle → 82 / 82
tests, `fygo kb list` et recherche RAG corrects. Aucun changement de schéma entre `v0.6.0` et `v0.7.0` : les données de la
0.7 se relisent en 0.6. **La 0.6.0 n'a pas FYGO Chat** (ni `chat/`, ni adaptateur, ni images depuis le chat) : il faut
l'arrêter.

1. Sauvegarde de l'état présent (sert aussi à revenir en 0.7) : `python3 -I scripts/fygo-snapshot.py`.
2. Arrêter ce qui dépend de la 0.7 : `systemctl --user stop fygo-chat-adapter fygo-chat fygo-ui`
   (les conversations restent dans `var/openwebui/data/webui.db`, intactes).
3. Code : `git switch -c retour-v0.6.0 v0.6.0` (l'étiquette `v0.7.0` et `main` restent disponibles). `fygo.toml` revient
   avec le code : le rôle `chat` et son droit `media` disparaissent avec lui.
4. Redémarrer : `systemctl --user restart fygo-llm fygo-ui` ; ne pas relancer `fygo-chat*` (leur code n'existe pas en 0.6).
5. Vérifier : `python3 -m fygo release-check` ; `python3 -m fygo doctor` ; dashboard http://127.0.0.1:8090.
6. Données : rien à faire en général. Si la régression vient des données, restaurer `fygo.db` d'une sauvegarde complète,
   services arrêtés : `cp ~/backups/fygo-full-…/fygo.db var/fygo.db` (supprimer `var/fygo.db-wal` et `-shm` d'abord).

Revenir ensuite en 0.7.0 : `systemctl --user stop fygo-ui` ; `git switch main` (ou `git switch --detach v0.7.0`) ;
`systemctl --user start fygo-ui fygo-chat fygo-chat-adapter` ; `python3 -m fygo version`.

Restauration complète sur une autre arborescence (perte du disque, corruption) : `python3 -I scripts/fygo-snapshot.py
--verify DOSSIER` vérifie la sauvegarde. **Pour restaurer, suivre docs/CLES-LOCALES.md : ne pas extraire `var.tar.gz` à la main**,
car une ancienne archive contient une clé révoquée. Étapes (clone du `repo.bundle`, extraction protégée de `var.tar.gz`, copie des
deux bases, unités de `systemd.tar.gz` dans `~/.config/systemd/user`, puis `systemctl --user daemon-reload`). Les modèles
(`~/models`) ne sont pas dans la sauvegarde : leur liste est dans `MANIFEST.json`.

## Retirer FYGO Intelligence & Optimization (V0.8, 18/11)

Le module n'écrit que dans `var/intel.db`, `var/intel.lock` et `var/reports/intel-*.md` ; il ne change ni `fygo.db`, ni les
bases RAG, ni les modèles, ni la configuration.
1. `systemctl --user disable --now fygo-intel-collect.timer fygo-intel-synthesis.timer`
2. `rm ~/.config/systemd/user/fygo-intel-{collect,synthesis}.{service,timer} && systemctl --user daemon-reload`
3. Pages : revenir au commit précédent l'intégration de `fygo/web.py` et `fygo/dashboard.html`, puis
   `systemctl --user restart fygo-ui` (ou laisser : sans `var/intel.db`, les pages sont simplement vides).
4. Données (facultatif, après copie si on veut garder l'historique) : `rm var/intel.db var/intel.db-wal var/intel.db-shm`.
Exercé en partie : une base vide est recréée et les pages répondent (tests `tests/test_intel.py`).

### Base `veille-ia` et ancienne veille (18/11)

- Retirer la base : `python3 -m fygo kb drop veille-ia` (ou `Knowledge.drop`), `rm -r var/veille-ia`, puis retirer la phase
  « base » (`PHASES` dans fygo/intel/core.py). Les autres bases ne sont pas touchées.
- Remettre la base dans le choix automatique (déconseillé : contenu public non vérifié) : retirer `veille-ia` de
  `[knowledge] auto_exclude` (fygo.toml), puis `systemctl --user restart fygo-chat-adapter fygo-ui`.
- Rétablir l'ancienne veille : `systemctl --user enable --now fygo-watch.timer`.

### Requête bilingue du RAG (18/11, ADR-067)

- Option désactivée par défaut : rien à faire tant que `[knowledge.bilingual] enabled = false`.
- Si elle a été activée : remettre `enabled = false`, puis `systemctl --user restart fygo-ui fygo-chat-adapter` ;
  facultatif : `python3 -m fygo kb bilingual clear` (ou `rm var/bilingual-cache.sqlite`).
- Retrait complet du code : revenir sur le commit d'intégration (fygo/bilingual.py, branche dans fygo/knowledge.py,
  options de `fygo kb`, section de fygo.toml).


### Corrections P1–P4 expérimentales (18/11, ADR-068)

- Rien à faire en production : le module n'est actif qu'avec `FYGO_CHAT_EXPERIMENTAL=1`, sur une instance d'essai
  (:8094), arrêtée en fin de mission.
- Retrait complet : revenir sur le commit 9a23c97, qui contient `chat/experimental.py`, `chat/claims.py`, les crochets
  de `chat/adapter.py` et `tests/test_chat_experimental.py`.

## Mise en service progressive du 19/11 (proposée, non exécutée)

Chaque palier de docs/MISE-EN-SERVICE.md a son retour : repère `prod-2026-11-18` (9f06a89) → `git switch --detach
prod-2026-11-18 && systemctl --user restart <service>`, puis `git switch main`. Options : `cite_labels = false` ;
instance d'essai P1–P4 : l'arrêter. Aucun schéma modifié, aucune donnée à restaurer.
