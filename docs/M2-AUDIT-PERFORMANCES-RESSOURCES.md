# M2 — Audit des performances et des ressources (27/11/2026, 13 h 35 → 14 h)

**Nature :** audit **en lecture seule**. Aucune modification de production, aucun banc, aucune installation, aucun
sous-agent, aucun réglage BIOS. Sources :
- relevés instantanés : `free`, `/proc/pressure`, sysfs du GPU, `ps`, `ss`, `fygo resources etat` ;
- historiques existants : agrégats horaires de `var/surveillance.db`, évènements de `var/fygo.db`, journaux systemd et
  comptabilité des unités ;
- 3 requêtes par route du portail ; requêtes SQLite chronométrées en lecture seule.

**Légende :**
- **Démontré** : mesuré ici, ou lu dans le code avec sa conséquence observée dans les données.
- **Hypothèse** : plausible, à vérifier avant d'agir.

**Contexte de mesure :** machine allumée depuis 1 j 17 h ; aucune mission en cours ; les 26 et 27/11 comportent des bancs et
essais de missions, exclus des chiffres « au repos » quand c'est indiqué.

## 1. État au repos (démontré)

| Ressource | Valeur | Commentaire |
|---|---|---|
| Charge CPU | 0,12 / 0,27 / 0,20 ; CPU moyen 0,76 % (9 h–12 h, 3 jours) | aucune pression (PSI CPU et mémoire à 0) |
| RAM | 31,2 Gio visibles, 20,3 disponibles | 96 Gio sont attribués au GPU (mémoire unifiée, réglage BIOS : hors périmètre) |
| Swap | 1,2 Gio utilisés sur 8 (moyenne historique 2,0) | pages froides ; aucune pression ; aucune action |
| VRAM | 13,35 / 96 Gio | gpt-oss-20b maintenu chaud (13,06 Gio) ; embed, rerank et qwen3.6 en sommeil ; 120b déchargé |
| GPU | activité 1 %, 15,3 W en moyenne (9 h–12 h), 38 °C | |
| Services résidents (RSS) | llama-server du 20b 1,6 Gio ; Open WebUI 324 Mio ; processus de modèles en sommeil 0,08 à 0,47 Gio ; SearXNG 68 Mio ; portail 55 Mio ; adaptateur 31 Mio ; routeur 79 Mio | |
| Latence du portail | pages : 0,3 à 0,9 ms ; `/api/surveillance/efficacite` 2,5 ms ; `/api/observatoire/qualite` 11 à 16 ms ; `/api/ressources` 0,85 s puis 0,3 ms (cache) ; **`/api/dashboard` 0,69 à 0,71 s à chaque appel** | Open WebUI : 2 à 3 ms |
| Réveil des modèles (mesuré par FYGO) | embed 0,7 s · rerank 1,0 s · 20b 4,0 s · qwen3.6 8,0 s · 120b 21,1 s | sommeil après 900 s d'inactivité |

## 2. Tâches périodiques (démontré, comptabilité systemd du dernier passage)

| Tâche | Fréquence | CPU | Mémoire max | Durée |
|---|---|---|---|---|
| surveillance (collecte) | 5 min | 0,48 s | 36 Mio | 2 s → environ 2,3 min de CPU par jour |
| garder chaud | 10 min | 0,06 s | 14 Mio | < 1 s |
| veille (collecte) | 6 h 15 | 1,18 s | 76 Mio | 2 min |
| veille (`fygo watch`) | 6 h 18 | 0,16 s | 23 Mio | 24 s |
| observatoire | 7 h 45 | 0,59 s | 39 Mio | 3 min |
| synthèse | 7 h / 9 h | 0,13 s | 19 Mio | < 1 s |
| sauvegarde | 3 h 30 | 0,16 s | 102 Mio | < 1 s |

**Constat :** le coût propre des minuteurs est négligeable. **Exception : la réindexation de la base de veille (M2-R1).**

## 3. Données, journaux et disque (démontré)

| Élément | Taille, croissance | Commentaire |
|---|---|---|
| `var/fygo.db` | 78 Mio + 6,8 Mio de WAL ; 34 782 évènements (11,4 Mio) | **≈ 420 évènements par jour au repos, dont ≈ 390 `kb_add` de la veille (93 %)** ; aucune purge des évènements |
| `var/surveillance.db` | 2,4 Mio + 4,1 Mio de WAL ; ≈ 9 200 mesures par jour | rétention en place : 8 jours de mesures brutes, 35 jours d'agrégats |
| `var/intel.db` | 17 Mio | — |
| Requêtes SQLite | 2,7 à 6,2 ms sur `events` (parcours complet, pas d'index (kind, ts)) | sans enjeu à cette taille |
| Journal de `fygo-llm` | 48 lignes par heure au repos ; **165 398 lignes en 24 h** sous charge (3 lignes par requête d'embedding : sélection, lancement, libération) | journaux systemd : 1,7 Gio au total, plafonnés par journald |
| `~/backups` | 3,5 Gio ; 26 sauvegardes complètes, **sans rotation** | |
| `~/experiments` | 7,1 Gio (clones de travail) | |
| `~/.cache/pip` | 551 Mio | purgeable |
| Disque | 168 Gio utilisés, 1,6 Tio libres | aucune urgence |

## 4. Recommandations hiérarchisées

| # | Recommandation | Preuve | Gain | Risque | Effort | V1.0 |
|---|---|---|---|---|---|---|
| **M2-R1** | **Ne plus réindexer les documents de veille inchangés** | démontré | **élevé** | faible | 1 h + test | **avant RC1** |
| **M2-R2** | **Cache et mise en pause de `/api/dashboard`** | démontré (coût), hypothèse (fréquence d'usage) | moyen | faible | 2 h | **oui** (avec V0.28) |
| **M2-R3** | ~~Arrêter le processus résiduel~~ **fait le 27/11** (SIGTERM, accord du propriétaire) ; reste : le harnais doit tuer ses enfants | démontré | faible (25 Mio), fiabilité | nul | 30 min | **avant RC1** |
| M2-R4 | Mesurer séparément la latence du mode approfondi à froid et à chaud | démontré (réveil 8 s) | justesse des mesures (D2) | nul | dans le protocole du jeu 14 | **oui** (beta) |
| M2-R5 | Rotation des sauvegardes complètes | démontré | disque (≈ 130 Mio par sauvegarde) | faible | 1 h | avant RC1 (avec M1-R5) |
| M2-R6 | Réduire la verbosité des processus d'embedding et de rerank | démontré (volume), hypothèse (option de llama.cpp b12418) | faible | faible | 1 h | après V1.0 |
| M2-R7 | Purge des évènements et index (kind, ts) | démontré (croissance) | faible aujourd'hui | faible | 2 h | après V1.0 (M2-R1 suffit d'ici là) |
| M2-R8 | Garder chaud : garder pour la V1.0, mesurer son coût électrique | hypothèse (écart en watts non mesuré) | à mesurer | — | 1 relevé | aucune action avant mesure |
| M2-R9 | Surveillance, veille, minuteurs, latence du portail, SQLite, swap | démontré | — | — | — | **aucune action** |

### M2-R1 — La veille réindexe chaque jour des documents dont le contenu utile n'a pas changé (démontré, gain élevé)

- **Code :** `fygo/intel/kb.py:45-46`. Le texte indexé contient « vu pour la dernière fois le {last_seen} ({seen}
  passage(s)) » et le statut, qui changent à chaque collecte. `fygo/knowledge.py:211` saute un document seulement si son
  empreinte SHA-256 est inchangée : le document est donc remplacé, redécoupé et réembarqué.
- **Données (6 jours, évènements `kb_add`) :**
  - 846 documents distincts, dont **663 réimportés plusieurs fois avec une taille identique** ;
  - **6 312 extraits réembarqués** ;
  - 390 à 407 imports par jour, à 7 h et 19 h ;
  - chaque import supprime puis réinsère ses extraits (`DELETE` / `INSERT`), ce qui fait croître le WAL de `fygo.db`.
- **Conséquences :**
  - environ 1 000 calculs d'embedding par jour sans utilité, qui réveillent le modèle d'embedding deux fois par jour ;
  - 93 % de la croissance des évènements ;
  - de l'écriture disque ;
  - une contention possible avec le chat si un utilisateur pose une question à 7 h ou 19 h. **Ce dernier point est une
    hypothèse**, non mesurée.
- **Recommandation :** sortir la date de dernière vue, le nombre de passages (et le statut, s'il ne sert pas à la
  recherche) du texte indexé, pour les mettre dans les métadonnées (`meta`). Les documents réellement modifiés restent
  réindexés.
- **Gain attendu, à vérifier après correction :** environ 30 imports par jour au lieu de 390, sur le compte des « réellement
  nouveaux ».

### M2-R2 — `/api/dashboard` coûte 0,7 s à chaque appel et la page l'interroge toutes les 15 s, même cachée (démontré)

- **Code :**
  - `fygo/web.py:419-421` appelle `dashboard.snapshot` sans cache ;
  - `fygo/dashboard.py:115-156, 255, 643-683` lance à chaque appel des sous-processus : `llama-server --version`,
    `podman images`, `--version` de plusieurs outils, `systemctl --user show` par unité, `list-timers`, `git log`,
    `git rev-list` ;
  - `fygo/dashboard.html:279, 286` : `setInterval(tick, 15000)` **sans** test `document.hidden`. Le portail le fait
    (`portal.html:260`), comme les missions (`missions.html:245`).
- **Mesure :** 0,69 à 0,71 s par appel, sur trois appels consécutifs.
- **Conséquence :** un onglet de tableau de bord ouvert occupe environ 4,7 % d'un cœur en permanence. **Hypothèse sur
  l'impact réel :** le portail ne journalise pas les requêtes, donc la fréquence d'ouverture est inconnue.
- **Recommandation :**
  - cache de 60 à 300 s pour les parties stables (versions, images, licences, unités) ;
  - mise en pause quand l'onglet est caché ;
  - **à mesurer après correction**, avec un objectif inférieur à 100 ms, non démontré.
- **V1.0 :** oui ; cela entre naturellement dans V0.28 (tableau de bord dans la navigation).

### M2-R3 — Processus résiduel de l'audit de la ligne de commande de la V0.22 (démontré)

- **Constat :**
  - le processus PID 429947, `python3 -m chat.adapter --help`, tourne depuis le **26/11 à 11 h 06** (26 h) ;
  - son répertoire courant est le clone `~/experiments/fygo-v022-missions` (code antérieur au correctif V0.22 de
    `--help`, `chat/adapter.py:777`) ;
  - il tourne dans un **espace réseau privé** (net 4026534205, différent de l'hôte), donc il est invisible de `ss`, et
    sert un adaptateur complet sur une copie de base **supprimée** (`/tmp/audit-cli-1zdh91p8/var/fygo.db`, descripteurs
    `(deleted)`) ;
  - il occupe 25 Mio de RSS.
- **Conséquence :** aucune sur la production (réseau isolé, base copiée). C'est en revanche une erreur expérimentale
  du même type que celles de `docs/PROTOCOLE-EXPERIMENTAL.md` : le harnais `evals/audit_cli.py` ne termine pas les
  processus lancés quand une commande ne rend pas la main. Un résidu de ce genre pourrait fausser une mesure de mémoire
  ou garder un verrou.
- **Recommandation :**
  - **avec votre accord**, `kill 429947`. Je ne l'ai pas fait : la mission était en lecture seule ;
  - dans le harnais, lancer chaque commande dans son propre groupe de processus et tuer le groupe à l'échéance ;
  - ajouter à la fiche d'identité du protocole un contrôle « aucun processus d'essai résiduel » avant une mesure.

### M2-R4 — Latence du mode approfondi : distinguer le réveil (démontré)

qwen3.6 se met en sommeil après 900 s ; son réveil coûte 8,0 s, contre 4,0 s pour le 20b, qui est maintenu chaud de 8 h à
22 h. Sans distinction, la latence du mode approfondi mélangera réveil et calcul. **Recommandation** pour le protocole du
jeu 14 (D2) : publier la latence à froid (première question après sommeil) et à chaud. Il ne faut **pas** maintenir
qwen3.6 chaud par défaut sans mesure : 21 Gio de VRAM, et l'usage réel est inconnu.

### M2-R5 — Rotation des sauvegardes complètes (démontré)

26 dossiers `fygo-full-*` occupent 3,5 Gio, et la sauvegarde complète n'a pas de rotation. Ce n'est pas urgent (1,6 Tio
libres). À traiter avec M1-R5 (sauvegarde complète automatique) avant RC1 : conserver par exemple les 7 dernières, plus
celle de chaque étiquette `prod-avant-*`.

### M2-R6 — Verbosité des processus de modèles (démontré pour le volume)

En charge, `fygo-llm` écrit 3 lignes par requête d'embedding, soit 165 000 lignes par jour pendant les bancs. journald les
plafonne, mais ils noient les lignes utiles. **Hypothèse :** une option de verbosité de llama.cpp b12418 permet de les
réduire pour embed et rerank. Elle est à vérifier dans `--help` avant toute modification. Après la V1.0.

### M2-R7 — Évènements sans purge ni index (kind, ts) (démontré, sans enjeu immédiat)

Les requêtes prennent 2,7 à 6,2 ms sur 34 782 lignes. Une fois M2-R1 appliquée, la croissance tombe vers 30 à 50 lignes par
jour (estimation). Une politique de rétention et un index (kind, ts) ne valent la peine qu'au-delà de quelques centaines
de milliers de lignes. Après la V1.0.

### M2-R8 — Garder chaud (hypothèse sur le coût)

Le coût mesuré est de 13 Gio de VRAM (sur 82 libres, sans contention constatée) et d'un ping toutes les 10 min. Le gain mesuré
en V0.20 est un premier jeton à 0,04 s au lieu de 6,3 s. **Non mesuré :** l'écart de consommation entre le GPU avec et sans
modèle chargé. Un relevé de `ressources.puissance_gpu_w` vers 22 h 30, après la mise en sommeil, suffirait. Aucune action
avant la mesure. Pour la V1.0, le confort d'usage plaide pour le conserver.

### M2-R9 — Sans action (démontré)

- surveillance : environ 2,3 min de CPU par jour, rétention en place ;
- minuteurs de veille : moins de 2 s de CPU chacun ;
- latences du portail en millisecondes, hors M2-R2 ;
- SQLite : quelques millisecondes ;
- swap : froid, sans pression ;
- Open WebUI : 324 Mio, sous son plafond de 3 Gio ;
- contention GPU : aucun refus d'admission constaté au repos. Un seul dépassement de délai du chat en 7 jours (26/11 à
  10 h 53, 29,1 s), pendant une période de bancs.

## 5. Hors périmètre ou écarté

- **Répartition RAM / VRAM (96 Gio au GPU) :** réglage BIOS, exclu. Au maximum historique, la VRAM utilisée était de
  57,4 Gio.
- **Benchmark de débit des modèles :** exclu ; les mesures existantes sont dans `docs/BENCHMARKS.md`.
- **Mise à jour de llama.cpp :** déjà reportée (feuille de route V1.0).

## 5 bis. Suite donnée (27/11)

- **M2-R3 :** processus 429947 vérifié avant l'arrêt. Lancé le 26/11 à 11 h 04 ; répertoire `~/experiments/fygo-v022-missions` ; base
  `/tmp/audit-cli-1zdh91p8` supprimée ; espace réseau privé ; scope tmux, aucune unité FYGO ; aucun enfant ; distinct des
  5 processus principaux des services. Arrêté par **SIGTERM**, sorti en 2 s environ. Ensuite : 5 services actifs, PID
  inchangés, `health-check` VERT, portail et Open WebUI 200. Reste à faire avant RC1 : le correctif du harnais `evals/audit_cli.py`.
- Conclusions validées par le propriétaire ; **pas de M2-C** ; orientations : voir le registre des corrections de
  `docs/V027-CONVERGENCE-V1.0.md` § 8 ter.

## 6. Effet sur la planification

| Où | Recommandations | Effort |
|---|---|---|
| V0.28 (alpha) | M2-R2 | 2 h |
| Protocole du jeu 14 (beta) | M2-R4 | nul |
| Avant RC1 | M2-R1, M2-R3 (`kill` sur accord + correctif du harnais), M2-R5 (avec M1-R5) | environ 0,5 j |
| Après V1.0 | M2-R6, M2-R7 ; M2-R8 après une mesure | environ 0,5 j |

Une mission corrective M2-C n'est pas nécessaire : l'effort total est inférieur à une journée, et il se répartit entre
V0.28, M1-C et RC1.

> **Erratum (M5-R8, 27/11) :** M2-R8 est **clos** — le coût électrique du garder chaud était déjà mesuré en V0.21 (« repos 9,5 W
> inchangé », commentaire de `[llm_server.garder_charge]` dans `fygo.toml`).
