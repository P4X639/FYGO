<!-- statut: historique ; remplacé par docs/INSTALLATIONS.md (fusion rédigée au lot L6, D3) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# SYSTEM_CHANGES — modifications système et demandes au propriétaire

## Modifications effectuées

| Date | Par | Modification | Retour arrière |
|---|---|---|---|
| 2026-11-15 | administrateur | `sandbox.network.allowAllUnixSockets=true` ajouté dans `~/.claude/settings.json` (résout D-001). AppArmor et les autres restrictions sont inchangés. | retirer le paramètre |

| 2026-11-15 | administrateur | `allowUnsandboxedCommands=true` (directive V1.1) : l'agent peut demander l'exécution d'une commande hors bac à sable, via le mécanisme d'autorisation de Claude Code. | remettre à `false` |
| 2026-11-15 | agent | Services utilisateur `fygo-llm` et `fygo-ui` installés dans `~/.config/systemd/user/` et activés (écoute sur 127.0.0.1 uniquement). | ROLLBACK.md, « Désinstaller » |
| 2026-11-15 | agent | Deux images dans le stockage Podman de l'utilisateur (INSTALLATIONS.md). | `podman rmi` |

L'agent n'a installé aucun paquet système, utilisé aucun privilège administrateur ni
modifié aucune protection. Hors du dépôt il n'a écrit que dans `~/upstream`, `~/models`,
`~/experiments`, `~/backups`, `~/.config/systemd/user/` et le stockage Podman utilisateur.
`systemctl --user` signalait déjà l'état `degraded` avant toute action, à cause de
`snap.firmware-updater.firmware-notifier.service` (sans rapport avec le projet, non touché).

## Demandes

### D-001 — Bac à sable Bash de Claude Code inutilisable — **CLOS (2026-11-15)**

Symptôme : `apply-seccomp: write /proc/self/setgroups (nested userns is capability-restricted…)`.
Cause : restriction AppArmor des espaces de noms non privilégiés (profil
`bwrap-userns-restrict`). Résolution retenue par l'administrateur : le paramètre
ci-dessus, sans toucher à AppArmor. Vérification par l'agent : Bash, Git (commits),
réseau (GitHub, Hugging Face, PyPI : HTTP 200), téléchargements, exécution de
llama-server et de la suite de tests — tous concluants.

### D-002 — GPU invisible depuis le bac à sable — **CLOS (2026-11-15)** par la directive V1.1

Le bac à sable masque toujours `/dev/dri` ; les commandes GPU sont exécutées hors bac à
sable, avec autorisation. GPU validé et mesuré (BENCHMARKS.md). Historique :

Mise à jour (2026-11-15, après vérification de l'administrateur) : le GPU fonctionne hors
bac à sable pour le compte `compte-dev` (Vulkan0, 113 906 Mio, groupe `render`). Revérifié
ensuite depuis le bac à sable : toujours aucun `/dev/dri`, `id` ne montre pas `render`,
`llama-server --list-devices` → aucun. Les mesures Vulkan demandées n'ont donc pas pu être
faites par l'agent. Rien n'a été contourné. Pour les obtenir : `scripts/gpu-check.sh`
depuis un terminal normal (les résultats alimentent directement le moteur de sélection).

Constat : dans le bac à sable, `/dev` ne contient ni `/dev/dri` ni `/dev/kfd`
(`llama-server --list-devices` : aucun ; `rocminfo` : « Unable to open /dev/kfd »).
L'agent ne peut donc ni utiliser ni mesurer le GPU. Non contourné.
Conséquence : toute l'inférence de cette session est sur CPU ; le chemin GPU est
préparé (`profiles.gpu`, `scripts/gpu-check.sh`, `deploy/`) mais **non testé**.
Options du propriétaire : (a) lancer lui-même `scripts/gpu-check.sh` et
`scripts/install-services.sh` — suffisant pour exploiter le GPU ; (b) s'il veut que
l'agent mesure lui-même, exposer les périphériques GPU au bac à sable (réglage Claude
Code, à sa discrétion).

### D-003 — Podman inutilisable depuis le bac à sable — **CLOS (2026-11-15)**

Hors bac à sable : Podman 5.7.0 rootless fonctionne (conteneur sans réseau testé). Historique :

`podman --version` échoue : `mkdir /run/user/1001/libpod: read-only file system`.
Podman rootless n'a donc pas été validé. Aucun composant actuel n'en dépend. Sera
nécessaire pour SearXNG et l'essai de logiciels tiers non vérifiés.

### D-004 — Bus systemd utilisateur inaccessible depuis le bac à sable — **CLOS (2026-11-15)**

Hors bac à sable : services installés et actifs. Historique :

`systemctl --user` échoue (bus injoignable) ; `~/.config` n'est pas inscriptible. Les
unités sont fournies dans `deploy/` et s'installent par `scripts/install-services.sh`
depuis un terminal normal. Le linger est déjà activé.

### D-005 — Bibliothèques d'exécution ROCm absentes — **CLOS sans installation (2026-11-15)**

ROCm 10.0 a été exercé par conteneur rootless, sans rien installer sur l'hôte. Mesures :
pas de gain sur Vulkan (BENCHMARKS.md). Aucune action administrateur n'est demandée. Historique :

Le build ROCm 10.0 de llama.cpp est téléchargé (`~/upstream/llama.cpp-b12418-rocm`) mais
`ldd libggml-hip.so` signale `libamdhip64.so.7`, `librocblas.so.5` et `libhipblas.so.3`
introuvables (`rocminfo` est présent, pas ces bibliothèques). Le backend ROCm ne peut
donc pas se charger en l'état ; Vulkan n'est pas concerné. Pour comparer les deux
backends, le propriétaire devra soit installer l'environnement d'exécution ROCm
correspondant (paquets AMD, privilèges administrateur ; noms exacts à vérifier pour
Ubuntu 26.04), soit utiliser un conteneur fournissant ROCm (par exemple les « AMD Strix
Halo Toolboxes », sous Podman). À ne faire que si les mesures Vulkan déçoivent.

### Vérification des restrictions d'accès

Constaté : identité `compte-dev` (uid 1001) sans groupe supplémentaire ; `/dev` réduit ;
`/run/user/1001` en lecture seule ; réseau filtré par mandataire avec liste d'hôtes.
Une commande qui sondait `/home/compte-tiers`, `/mnt`, `~/.ssh` et `sudo` a été refusée
d'emblée par la couche de permissions de Claude Code ; l'agent n'a pas insisté. Ces
quatre restrictions sont donc actives au niveau des permissions, mais leur effet au
niveau du système de fichiers n'a pas été observé directement.

### Paquets système utiles plus tard (aucun n'est requis aujourd'hui)

    sudo apt install cmake ninja-build glslc libvulkan-dev   # compiler llama.cpp soi-même
    sudo apt install sqlite3                                 # inspecter la base à la main

Justification : les binaires précompilés suffisent tant qu'aucun correctif local de
llama.cpp n'est nécessaire ; `sqlite3` n'est qu'un confort.

## 2026-11-16 — minuteries utilisateur
- Ajout de `~/.config/systemd/user/fygo-backup.{service,timer}` et `fygo-watch.{service,timer}` (sources : `deploy/`), activées (`systemctl --user enable --now`). Aucun privilège administrateur.
- Ajout de l'environnement virtuel `~/upstream/venv-tools` (voir INSTALLATIONS.md).
- Retour arrière : `systemctl --user disable --now fygo-backup.timer fygo-watch.timer && rm ~/.config/systemd/user/fygo-{backup,watch}.*` ; `rm -rf ~/upstream/venv-tools`.

## 2026-11-16 et 17 — blocages d'autorisation (non contournés)
- Planification d'une évaluation de nuit par minuterie systemd transitoire : refusée par le contrôle d'autorisations de Claude Code. Non relancée.
- Lecture directe de `/sys/class/drm/*/device/mem_info_*` et de l'état des modèles hors bac à sable : refusée. Les mesures passent par le dashboard de FYGO ; la mémoire GPU pendant une génération multimédia n'est pas mesurée.
Aucune modification du système hôte pendant la session 5 : tout est dans l'espace utilisateur (docs/INSTALLATIONS.md).

## 2026-11-18 (nuit) — minuteries de la veille (espace utilisateur)
- Ajout de `fygo-intel-collect.{service,timer}` (6 h 15) et `fygo-intel-synthesis.{service,timer}` (7 h et 9 h) dans
  `~/.config/systemd/user` (copies de `deploy/`), activées. Limites : Nice 10, `MemoryMax=2G`, `CPUQuota=100%` pour la collecte.
- Redémarrage de `fygo-ui` pour servir les pages de la veille (aucun changement de configuration).
- Aucun paquet installé, aucun téléchargement de modèle, rien hors de l'espace utilisateur. Retour arrière : docs/ROLLBACK.md.

## 2026-11-18 (journée) — veille : base veille-ia, ancienne minuterie retirée
- `fygo-watch.timer` **désactivé** (`systemctl --user disable --now`) sur accord du propriétaire, après reprise de ses
  requêtes dans la collecte et création de la base `veille-ia`. Unité conservée ; réactivation : docs/ROLLBACK.md.
- `fygo.toml` : `[knowledge] auto_exclude = ["veille-ia"]`. Redémarrages de `fygo-chat-adapter` et `fygo-ui` pour le
  prendre en compte (avant la création de la base, pour qu'elle n'entre jamais dans le choix automatique).
- Instances d'essai de llama.cpp sur 127.0.0.1:8085 pendant le protocole de comparaison (arrêtées à la fin) ; fygo-llm
  inchangé. Aucun paquet installé, aucun téléchargement de moteur ou de modèle, aucun sudo.

## 2026-11-18 — Notifications ntfy de Claude Code (compte compte-dev, hors dépôt)
Hooks natifs Notification / Stop / StopFailure dans `~/.claude/settings.json` → `~/.local/bin/claude-ntfy` (messages génériques, anti-doublon, asynchrone). Aucun service FYGO touché. Documentation et désinstallation : `~/.local/share/claude-ntfy/README.md`.

## 2026-11-18 (après-midi) — Notifications ntfy v2 (compte compte-dev, hors dépôt)
Notifications parasites supprimées : `Stop` ne notifie plus (fin de mission déclarée par `claude-ntfy mission fin`), `idle_prompt` ignoré ; question via hook PreToolUse sur AskUserQuestion ; état persistant `~/.local/state/claude-ntfy` (pas de réémission à la reprise). Hooks ajoutés dans `~/.claude/settings.json` : PreToolUse, UserPromptSubmit, SessionStart. Tests : 20/20 en simulation, 4 envois réels, vraie question reçue sur le S22 ; doublon question/autorisation de AskUserQuestion corrigé. Aucun service FYGO touché. Doc : `~/.local/share/claude-ntfy/README.md`.

## 2026-11-19 (10 h 32 – 10 h 41) — Mise en service progressive, paliers 1 à 3 (accord du propriétaire)

- Sauvegarde complète `~/backups/fygo-full-20261119-103254` (vérifiée) ; étiquettes Git locales `prod-2026-11-18`
  (9f06a89) et `candidat-2026-11-19` (917fea7).
- Redémarrés (unités utilisateur, sans sudo) : `fygo-ui` (10 h 33) et `fygo-chat-adapter` (10 h 35), code 917fea7.
- Non touchés : fygo-llm, fygo-chat (Open WebUI), fygo-search, `fygo.toml`, unités systemd, réseau. P1–P4 et
  `cite_labels` désactivés. Retour arrière : docs/MISE-EN-SERVICE.md (paliers 2 et 3), docs/ROLLBACK.md.
