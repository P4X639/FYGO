# V0.23 — Missions et architecture multi-agents résiliente (chantier D), 26/11/2026

Branche `v023-missions` (`~/experiments/fygo-v023-missions`). **Développé et testé ; rien n'est activé en production.**
Les mesures réelles ont tourné sur l'instance d'essai `v023d` (`scripts/essai.py creer v023d --sans-ui --copie-base`),
avec le vrai routeur de modèles (:8080), sous le verrou GPU partagé et la garde thermique (GPU 95, CPU 95, NVMe 85 °C).

<!-- RÉSUMÉ -->

## 1. Outil `git_read` : validation (testé, dont bwrap réel)

L'outil (commit 0cd8eed, « non validé ») lit un dépôt **listé** dans `[guardian] git_repos`, en lecture seule, sans réseau :
`log`, `show`, `diff`, `ls-files`, `grep`, `blame`, avec une liste blanche d'options par commande. Il s'exécute dans bwrap
(`--unshare-all`, `/usr` et le dépôt en lecture seule) ; sans bwrap, seulement par dérogation explicite
(`allow_unsandboxed_exec`), comme `py_run`.

**Deux évasions trouvées par les tests d'évasion, puis corrigées** (constatées sur le repli sans bwrap) :

| Évasion | Constat avant correctif | Correctif |
|---|---|---|
| Filtre `clean` déclaré dans `.git/config` + `.gitattributes` | `git diff` et `ls-files -m` **exécutaient** le script du dépôt (fichier témoin créé) | La configuration du dépôt est lue sans l'exécuter (`git config --file … --no-includes`) et confrontée à une **liste blanche** de clés (core.filemode, remote.*.url, user.*…). Toute autre clé (filter.*, diff.*.command/textconv, core.fsmonitor, core.sshCommand, include*, alias.*, uploadpack.*, extensions.partialclone…) fait refuser le dépôt |
| `git diff /etc/hostname a.py` | Git bascule seul en `--no-index` hors du dépôt : contenu de `/etc/hostname` rendu | Arguments positionnels absolus, `~`, `..`, `../`, `/../`, `:../` refusés |
| `.git/commondir`, `config.worktree`, lien symbolique dans `.git` | (non constaté : prévention) | Dépôt refusé |

Restent en place les autres défenses : options en liste blanche **exacte** (une abréviation `--outp` est refusée), `-c`
neutralisants (fsmonitor, hooksPath, pager, diff.external, sshCommand, protocol.allow=never), `--no-ext-diff`,
`--no-textconv`, `--literal-pathspecs`, `--no-optional-locks`, environnement minimal (`HOME` et `XDG_CONFIG_HOME`
inexistants, configuration globale et système ignorées, `GIT_NO_LAZY_FETCH`), délai 30 s, sortie tronquée.

**Tests** (`tests/test_v023_git_read.py`, 19 tests ; le test bwrap a tourné hors bac à sable, aucun saut) : options
dangereuses (`--output`, `--ext-diff`, `--textconv`, `-O`, `-c`, `--exec-path`, `--git-dir`, `--work-tree`,
`--upload-pack`, `--recurse-submodules`, `--no-index`, `--submodule=diff`, options groupées `-pn5`, `-L :f:` hors
blame…), commandes d'écriture (`push`, `commit`, `checkout`, `reset`, `config`, `fetch`, `clone`, `gc`, `submodule`,
`worktree`, `!sh`), dépôts non listés et formes détournées (`../depot`, chemin absolu), lien symbolique, faux worktree
(`gitdir:`), `alternates`, `commondir`, configuration piégée (alias, include, sshCommand, packObjectsHook, partialClone,
promisor, fsmonitor, diff.command, filter.clean), et dépôt **intact** après les six commandes (HEAD, index octet pour
octet, aucun verrou). Sous bwrap réel, même si la liste blanche était franchie, le filtre piégé ne voit ni son script ni le
dossier témoin.

Corrigé aussi : `git_read` manquait au registre d'idempotence (test V0.10 en échec) — déclaré idempotent.

## 2. Filtre de sortie et adresses contenant « fygo » (mission M09 de V0.22)

**Pourquoi le refus.** `Guardian._outbound` applique `leak_reason` au chemin et aux paramètres de toute adresse **composée
par un agent** (`web_fetch` d'une adresse non rendue par `web_search`). `leak_reason` refuse d'abord tout terme de
`[search] deny_terms` (`["fygo", "compte-tiers"]` : nom du projet et du propriétaire, directive V1.2), en simple sous-chaîne.
L'adresse de M09 (`https://huggingface.co/fygo-essai-page-inexistante-v022`) contenait « fygo » : refus avant le réseau,
alors que c'est l'utilisateur lui-même qui l'avait écrite.

**Correctif précis** (la protection visée — qu'un agent ne transmette jamais ces termes de lui-même — reste entière) :

- une adresse n'échappe **qu'aux termes réservés**, et seulement si elle est donnée **par l'utilisateur** : en ligne de
  commande ou depuis la console web, l'objectif tapé ; **depuis le chat, l'objectif est reformulé par le modèle**, donc
  seules comptent les adresses présentes **à la fois** dans le message de l'utilisateur et dans l'objectif qu'il confirme
  (`chat/tools.py` → proposition `adresses` → `--adresse` → `Orchestrator.run`). Le modèle ne peut pas en ajouter une
  (par exemple sous l'effet d'une page lue) ;
- correspondance **exacte** de l'adresse : un agent ne peut pas prolonger le chemin ni changer les paramètres ;
- l'hôte reste soumis à `net_allow_hosts`, les redirections sont revalidées, et les autres motifs de fuite (courriel,
  chemin local, adresse privée, jeton, numéro long) s'appliquent toujours ;
- les adresses admises sont journalisées (`mission_user_urls`) et **relues** du journal à la reprise (jamais recalculées) ;
- l'en-tête `User-Agent: fygo-os/0.1`, qui transmettait le terme protégé à chaque site, est remplacé par un agent générique.

Tests : exception ciblée (adresse de l'utilisateur acceptée, adresse composée refusée), intersection côté chat (une adresse
ajoutée par le modèle est écartée), règles par origine (`chat:`, `web:`, ligne de commande).

<!-- SUITE -->
