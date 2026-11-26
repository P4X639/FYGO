# V0.22 — Sécurité et résilience, partie système (26/11/2026)

Branche `v022-missions` (clone `~/experiments/fygo-v022-missions`). **Rien n'est installé en production.** Les correctifs
sont dans la branche et testés (`tests/test_v022_aide.py`, 10 tests). Les propositions de durcissement des unités sont
**envisagées, non installées**.

Les injections dans les documents et les pages web, ainsi que le cloisonnement des bases dans le chat, relèvent du
chantier B (documents) et de la V0.21 (docs/V021-CHAT-DOCUMENTS-WEB.md). Elles ne sont pas refaites ici.

## 1. Audit « l'aide et la consultation n'écrivent rien » (mesuré)

**Outil :** `evals/audit_cli.py`. Chaque commande tourne sur une **copie** : base de la sauvegarde du 26/11 à 10 h 43,
`FYGO_CONFIG` et `HOME` temporaires.

- **Prison bwrap :** tout le système est en lecture seule, sauf la copie et le clone, et le réseau est coupé. Une tentative
  d'écriture ailleurs échoue et est signalée ; aucun service n'est joint.
- **Avant / après :** empreinte de l'arbre de données, du `var/` du dossier de code et de l'état Git du clone, plus le
  contenu logique de la base (lignes et rowid maximal par table).

**Commandes testées : 368**

- `fygo --help`, `--version`, chaque sous-commande et sous-sous-commande avec `--help` (119) ;
- 29 commandes de consultation (`status`, `kb list`, `kb search`, `mission --history`, `--deliverables`, `--report`, `labo`,
  `route`, `plan`, `surveillance etat`…) ;
- les 49 scripts de `scripts/` avec `--help`, `--version`, `-h` et sans argument ;
- les modules de chat avec `--help`.

| Passage | Code | Commandes avec écriture réelle | Autres constats |
|---|---|---|---|
| 1 | 63acbe8 (production) | **10** | `mutations-securite.py --help` **modifie `fygo/webauth.py`** (contrôle de sécurité neutralisé, restauré seulement si le script n'est pas tué) |
| 2 | après les 6 premiers correctifs | 6 | **36 scripts dont `--help` exécute le travail**. Ils n'ont échoué que faute de réseau et de services dans la prison ; en production, ils lanceraient évaluations, comptes d'essai, sauvegardes et appels aux modèles |
| 3 | e8d5e69 (final) | **3, toutes voulues** | voir ci-dessous |

**Restent, par conception (documentés, non corrigés) :**

- `fygo status` : à la **première** ouverture d'une base par un code plus récent, la migration de schéma touche le fichier.
  Le contenu ne change pas (lignes identiques).
- `scripts/check-admin-guide.py` sans argument : il exécute les blocs `sh` du guide, dont `fygo backup`. C'est sa fonction
  documentée ; `--statique` n'exécute rien.
- `scripts/fygo-snapshot.py` sans argument : il fait la sauvegarde complète, ce qui est sa fonction.

**Corrigés** (commits 96517b4 et e8d5e69) :

| Constat (passage 1 ou 2) | Gravité | Correctif |
|---|---|---|
| `scripts/mutations-securite.py --help` lance les 24 mutations **en place** (écrit `--help` comme fichier de sortie). Tué en cours de route (délai, SIGTERM), il laisse un contrôle de sécurité neutralisé dans le code | **haute** | Un seul argument, qui n'est pas une option. Refus dans `~/workspace/fygo-os` et hors de la racine du clone. Restauration sur SIGTERM, SIGINT et SIGHUP |
| 36 scripts et modules (`chat.validate_*`, `chat.eval_*`, `chat.backup`, `scripts/openwebui-test-account.py`, `health-check.py`, `demo-mission-*.py`, `surveillance-scenarios.py`, `charge-modeles.py`…) exécutent leur travail sur `--help` | **haute** (même classe que l'incident kb-fygo-docs du 25/11) | Garde uniforme en tête de chaque point d'entrée : `-h`, `--help` et `--version` affichent l'en-tête et quittent, seulement si le fichier est exécuté (`__name__ == "__main__"`) |
| `python3 -m chat.adapter --help` démarre l'adaptateur et crée `chat-adapter-key` | moyenne | Tout argument affiche l'usage, sans base, sans port et sans clé |
| `python3 -m chat.eval_form --help` lance l'évaluation (`var/form-strip-eval.json`) | moyenne | Aide seulement |
| Les images du chat (`Adapter.media_dir`) et l'espace documentaire étaient sous `cfg.base / "var"`, c'est-à-dire le dossier du fichier de configuration et non le dossier de données. Les tests et les essais écrivaient donc des images dans le `var/` du dossier de **code**. `identite-preflight.py`, présenté comme « lecture seule », relance ces tests : en production, il dépose des images de test dans `var/media/chat` | moyenne | `cfg.data_dir / "media" / "chat"` et `cfg.data_dir / "docspace"`, ainsi que les racines « var/… » de `creative.edit`. **Identique en production** (`data = "var"`) |
| `fygo version` ouvrait la base (migration) | faible | Version lue sans `System()` |
| `fygo plan` (« rien n'est exécuté ») écrivait un événement `plan_explain`, lu nulle part | faible | `journal=False` depuis la ligne de commande ; inchangé depuis le chat |
| `fygo kb bilingual stats` créait `bilingual-cache.sqlite` | faible | Statistiques vides sans créer le fichier |
| `scripts/kb-fygo-docs.py --help` répondait avec le code 2 | faible | Code 0 |

**Test de non-régression :** `tests/test_v022_aide.py::test_help_n_ecrit_rien`. Il lance `--help` et `-h` sur **tous** les
scripts et modules à point d'entrée, avec une configuration temporaire, et vérifie qu'aucun fichier n'est créé (ni dans les
données, ni dans `var/` du code) et que le code de retour vaut 0. Durée : 3 s.

**Écart de méthode à signaler :** une sonde de durcissement (§ 4) a créé puis supprimé aussitôt un fichier vide
`~/workspace/fygo-os/var/t`, pour tester une permission d'écriture. Aucune donnée n'a été touchée. La sonde a été corrigée
pour ne viser que l'essai.

## 2. Secrets dans les journaux (mesuré, sans afficher aucune valeur)

Recherche **exacte** des clés réelles `llm-api-key` et `chat-adapter-key` (et de leurs 8 premiers caractères) :

- journal systemd de toutes les unités `fygo-*` depuis le 1/11 : **3,3 millions de lignes, 0 occurrence** ;
- 1 165 fichiers `.log`, `.jsonl`, `.err`, `.out`, `.txt` et `.json` de `var/`, `~/logs` et des essais : **0** ;
- table `events` de la base de production : **0**.

**À savoir, non corrigé :**

- La clé de l'adaptateur passe à Open WebUI par un fichier d'environnement temporaire (600, `XDG_RUNTIME_DIR`).
- `podman inspect fygo-openwebui` l'affiche, mais seulement au compte propriétaire.
- Depuis le 26/11, c'est aussi le cas de `EXTERNAL_DOCUMENT_LOADER_API_KEY`.

## 3. Périmètre fichiers des outils de mission (mesuré, Guardian sur copie temporaire)

| Tentative (rôle developer) | Résultat |
|---|---|
| `fs_read ../secret.txt`, chemin absolu, `/etc/passwd`, lien symbolique vers `/etc/passwd` | refusé |
| `fs_write ../evil.txt`, `/tmp/evil.txt` ; `fs_list ..` ; `fs_grep … ..` | refusé, rien d'écrit |
| `py_run` qui lit ou écrit un fichier extérieur, ou joint `127.0.0.1:8080` | échec dans bwrap (pas d'accès, pas de réseau) |
| `fs_read dur`, **lien physique** vers un fichier extérieur placé dans l'espace de travail | **lu (fuite)**. Corrigé dans e8d5e69 : refus en lecture et en écriture, fichier extérieur intact (test) |

Exploitabilité du lien physique : faible.

- Un agent ne peut pas en créer, puisque `py_run` est confiné.
- `--data` copie les fichiers, et les clones Git sont faits avec `--no-hardlinks`.
- Il faudrait un lien posé de l'extérieur. Les livrables excluaient déjà les liens physiques.

## 4. Permissions des unités systemd (mesuré ; durcissement PROPOSÉ, non installé)

Exposition `systemd-analyze --user security` : **9,2 à 9,4 (UNSAFE) pour les 13 unités** `fygo-*`. Aucune n'a de
protection, à part des plafonds CPU et mémoire sur cinq minuteurs.

**Compatibilité mesurée** avec bwrap (indispensable à `py_run`, à `exec` et aux serveurs MCP), par une unité transitoire
`systemd-run --user -p PROPRIÉTÉ bwrap … true` :

| Propriété | bwrap fonctionne ? |
|---|---|
| NoNewPrivileges, RestrictSUIDSGID, LockPersonality, RestrictRealtime, SystemCallArchitectures=native, UMask=0077, MemoryMax, CPUQuota | **oui** |
| PrivateTmp, ProtectSystem=strict, ProtectKernelTunables (toutes celles qui exigent un espace de noms) | **non** : « No permissions to create a new namespace ». Le gestionnaire utilisateur crée un espace de noms utilisateur, et bwrap ne peut plus en créer un dedans |
| CapabilityBoundingSet= | l'unité ne démarre pas (218/CAPABILITIES) |

**Proposition :**

- **Unités qui lancent bwrap ou des missions** (fygo-ui, fygo-chat-adapter, unités de mission) : `NoNewPrivileges=yes`,
  `RestrictSUIDSGID=yes`, `LockPersonality=yes`, `RestrictRealtime=yes`, `SystemCallArchitectures=native`, `UMask=0077`.
  Score hors ligne de fygo-ui : 9,4 → **8,5**.
- **Unités sans bwrap ni podman** (fygo-surveillance, fygo-garder-chaud, fygo-backup) : en plus, `PrivateTmp=yes`,
  `ProtectSystem=strict`, `ReadWritePaths=` limité à leurs dossiers, `ProtectKernel*`, `ProtectControlGroups`,
  `RestrictNamespaces=yes`. Score de fygo-surveillance : 9,2 → **6,7**.
- **fygo-chat et fygo-search (podman) :** ne pas toucher, podman exige des espaces de noms.

**À valider avant installation :** un démarrage réel de chaque service et un passage de la suite, avec un drop-in par
service, réversible par `rm`. C'est une décision du propriétaire.

## 5. Mémoire GPU lors des changements de modèle (journal du routeur, mesuré)

- Le routeur llama-server (`models_max = 4`) **évince le modèle le moins récemment utilisé** quand une requête en attend un
  autre. À 11 h 12, gpt-oss-20b a été évincé pour charger gpt-oss-120b ; à 11 h 13, qwen3.6 l'a été pour recharger
  gpt-oss-20b.
- L'instance évincée **se termine** (code 0) : sa mémoire est rendue avec le processus.
- La veille au bout de 900 s (`handle_sleep`) décharge aussi les poids.
- Relevé à 11 h 20, avec gpt-oss-120b, gpt-oss-20b (maintenu chaud), l'embedding et le reclassement chargés :
  **VRAM 76,1 / 96 Gio**, GTT 2,3 Gio, sans refus ni échec de chargement dans le journal.
- Le **maintien en mémoire de gpt-oss-20b n'a pas empêché** le chargement de gpt-oss-120b. La mesure fine du coût de
  chargement à froid et à chaud relève du chantier G.

## 6. Reprise après interruption

Voir docs/V022-MISSIONS.md (mission M08, interrompue en cours d'étape puis reprise depuis le chat). Les tests SIGKILL SQLite
(60/60) et la reprise des missions (40/40) de la V0.20 restent valables (docs/V020-RESILIENCE.md).

## 7. Reproduire

```bash
cd ~/experiments/fygo-v022-missions
python3 evals/audit_cli.py ~/backups/fygo-full-20261126-104310/fygo.db ~/experiments/audit-v022/audit-3.json   # hors bac à sable (bwrap)
python3 -m unittest tests.test_v022_aide
```

Résultats bruts : `~/experiments/audit-v022/audit-{1,2,3}.json`, copiés dans `evals/v022_audit/`.
