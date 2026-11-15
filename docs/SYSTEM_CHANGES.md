# SYSTEM_CHANGES — modifications système et demandes au propriétaire

## Modifications effectuées

| Date | Par | Modification | Retour arrière |
|---|---|---|---|
| 2026-11-15 | administrateur | `sandbox.network.allowAllUnixSockets=true` ajouté dans `~/.claude/settings.json` (résout D-001). AppArmor et les autres restrictions sont inchangés. | retirer le paramètre |

L'agent n'a effectué aucune modification système : aucun paquet installé, aucun service
créé, aucun fichier écrit hors de `~/workspace`, `~/upstream`, `~/models`,
`~/experiments`, `~/backups`.

## Demandes

### D-001 — Bac à sable Bash de Claude Code inutilisable — **CLOS (2026-11-15)**

Symptôme : `apply-seccomp: write /proc/self/setgroups (nested userns is capability-restricted…)`.
Cause : restriction AppArmor des espaces de noms non privilégiés (profil
`bwrap-userns-restrict`). Résolution retenue par l'administrateur : le paramètre
ci-dessus, sans toucher à AppArmor. Vérification par l'agent : Bash, Git (commits),
réseau (GitHub, Hugging Face, PyPI : HTTP 200), téléchargements, exécution de
llama-server et de la suite de tests — tous concluants.

### D-002 — GPU invisible depuis le bac à sable — ouvert, non bloquant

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

### D-003 — Podman inutilisable depuis le bac à sable — ouvert, non bloquant

`podman --version` échoue : `mkdir /run/user/1001/libpod: read-only file system`.
Podman rootless n'a donc pas été validé. Aucun composant actuel n'en dépend. Sera
nécessaire pour SearXNG et l'essai de logiciels tiers non vérifiés.

### D-004 — Bus systemd utilisateur inaccessible depuis le bac à sable — information

`systemctl --user` échoue (bus injoignable) ; `~/.config` n'est pas inscriptible. Les
unités sont fournies dans `deploy/` et s'installent par `scripts/install-services.sh`
depuis un terminal normal. Le linger est déjà activé.

### D-005 — Bibliothèques d'exécution ROCm absentes — ouvert, non bloquant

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
