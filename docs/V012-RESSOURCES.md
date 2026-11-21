# FYGO OS V0.12 — gestion des modèles et de la mémoire GPU (20/11/2026)

Chantier « ressources » de la V0.12, branche `v012-gpu`. **Rien n'a été chargé, déchargé ni réglé sur la production.**
Le routeur de production (:8080) n'a reçu que des `GET /models`, envoyés par le code FYGO qui lit la clé lui-même.
Le seul essai actif a utilisé un routeur privé : port libre, modèle d'embeddings 0,6B sur CPU, sous le verrou
`~/experiments/.gpu-bench.lock` (§ 2.3).

Statut :

| Élément | Statut |
|---|---|
| Inventaire réel (`fygo resources etat`, `GET /api/ressources`) | **testé** sur la machine, lecture seule |
| Correction de la scrutation `/slots` | **testé** : tests unitaires, source llama.cpp lue, journal relu |
| Prévision et propositions (`prevoir`, `proposer`, message de refus du chat) | **testé** en lecture seule, jamais exécuté |
| Comparaison des stratégies | **simulé** : trace réelle du journal et scénarios synthétiques |
| Déchargement automatique | **non implémenté**, par choix : décision du propriétaire |

## 1. État initial (mesuré le 20/11, lecture seule)

| Source | Ce qu'on y lit |
|---|---|
| `GET /models` du routeur | état de chaque modèle : `loaded`, `sleeping`, `unloaded` ; mémoire « effective » estimée |
| `/proc/<pid>/cmdline` des enfants du routeur | alias, port, fichier du modèle |
| `/proc/<pid>/fdinfo/*` (DRM amdgpu) | mémoire GPU **par processus** : `drm-memory-vram`, `drm-memory-gtt` |
| `/proc/<pid>/status` | mémoire système résidente de chaque instance |
| sysfs amdgpu | `mem_info_vram_used/total`, `mem_info_gtt_used/total` |
| journal de fygo-llm | dernière activité par instance (`launch_slot_`, `release`), veilles, réveils, évictions |

Constats :

- **La mémoire par processus concorde avec l'estimation du routeur.** Mesuré : 20b 12,54 Gio (11,62 VRAM + 0,92 GTT),
  estimation 11,58. Embed 1,68 pour 1,49 estimé ; rerank 1,72 pour 1,49. L'estimation sous-estime donc de 0,2 à 1 Gio.
- **Un modèle en veille libère toute sa mémoire GPU** : 120b en veille, 0,05 Gio.
- **Un modèle en veille garde de la mémoire système.** Le 20b en veille gardait 8,2 Gio de RAM : c'est son cache
  d'invites. Or la RAM système ne fait que 30,5 Gio, et le contrôle d'admission d'une image exige aussi RAM ≥ 12 Gio.
  Ce cache est donc une seconde cause possible de refus. Le plafonner (`--cache-ram`) demande un redémarrage de
  fygo-llm, et donc l'accord du propriétaire (déjà noté en V0.11).
- **Coûts de chargement (médianes du journal, 13 au 20/11)** : 20b 4,0 s ; qwen3.6 8,1 s ; 120b 21,3 s ; embed 0,7 s ;
  rerank 1,0 s. Un réveil coûte autant qu'un chargement (20b 4,05 s ; qwen3.6 8,3 s) : la veille libère vraiment les poids.
- **Mise en veille relue dans le journal** : 133 veilles. La quasi-totalité survient entre 900 et 1 025 s après la
  dernière activité. Trois exceptions :

  | Modèle | Inactif avant la veille |
  |---|---|
  | qwen3.6 | **8 h 35** (nuit du 19 au 20) |
  | gpt-oss-120b | **1 h 44** (20/11, 15 h 54 → 17 h 38) |
  | gpt-oss-120b | 29 min (19/11) |

- **Le refus d'image de la V0.11 s'explique** (20/11 vers 17 h 12, 10,2 Gio libres).
  - État du routeur reconstitué depuis le journal : gpt-oss-120b chargé **et éveillé**, inactif depuis 78 min ; 20b,
    embed et rerank actifs.
  - Total : 59,7 + 12,5 + 3,4 + 1,3 (bureau) ≈ 77 Gio, et environ 8 Gio non attribués. Ce sont probablement d'autres
    processus GPU (bancs, instances d'essai) : invérifiable après coup.
  - L'inventaire liste désormais ces consommateurs (`autres_processus_gpu`).
  - Si le 120b s'était endormi à 16 h 09 comme prévu, environ 70 Gio auraient été libres.

## 2. Cause : la lecture de `/slots` repousse la mise en veille

### 2.1 Source

Dans llama.cpp b12418 (`~/upstream/llama.cpp-b12418-src/tools/server`), deux fichiers sont en jeu.

`server-queue.cpp` décide quelles tâches réarment le compteur d'inactivité de `--sleep-idle-seconds` :

```cpp
static bool task_resets_idle_timer(server_task_type type) {
    return type != SERVER_TASK_TYPE_METRICS;
}
```

`server-context.cpp` traite `GET /slots` en postant une tâche `SERVER_TASK_TYPE_SLOT_GET`, qui n'est **pas** exemptée.
Chaque lecture de `/slots?model=X`, relayée par le routeur à l'instance X, repousse donc la veille de X de 900 s.

### 2.2 Qui lit `/slots` dans FYGO

`route.router_state()` interroge `/slots?model=X` pour **chaque modèle chargé**. Elle est appelée par trois endroits :

- **le portail** (`/api/dashboard`, rafraîchi toutes les **15 s**) ;
- le mode conseil ;
- `scripts/labo-stabilite.py`.

Une page de supervision restée ouverte suffit donc à garder éveillé tout modèle chargé.

### 2.3 Essai isolé

`scripts/essai-veille.py` lance un routeur privé : modèle d'embeddings 0,6B sur CPU, `--sleep-idle-seconds 6`. Il
compare la veille sans lecture avec la veille sous lectures répétées de `/models`, `/slots?model=`, `/props?model=` et
`/health`. Il a été exécuté le 20/11 sous le verrou GPU ; le routeur privé a été arrêté par le script.

| Lecture répétée (toutes les 2 s, pendant 18 s) | Endormi pendant les lectures ? | Veille après l'arrêt des lectures |
|---|---|---|
| aucune (témoin) | — | 6,0 s après la requête |
| `GET /models` (routeur) | oui | — |
| **`GET /slots?model=embed`** | **non** (9 lectures, toujours `loaded`) | 4,0 s après la dernière lecture |
| `GET /props?model=embed` | oui | — |
| `GET /health` | oui | — |

**Hypothèse confirmée** par la source et par l'essai : seule `/slots` empêche la veille.

### 2.4 Correction (code FYGO, sans redémarrage)

`router_state(cfg, slots=False)` ne lit plus que `GET /models` ; `occupe` vaut alors `None`, et le portail affiche
« — ». Le cas `slots=True` est réservé à `fygo route` : une lecture ponctuelle, juste avant une vraie décision.

Le mode conseil s'appuie déjà sur le compteur d'appels en cours tenu par le processus (`route.inflight`). Le nouveau
gestionnaire de ressources n'appelle jamais `/slots`.

`fygo resources etat` signale aussi l'anomalie en direct : un modèle `loaded` dont la dernière activité dépasse
`sleep_idle_seconds` + 2 min reçoit un champ `anomalie`, et un constat est émis.

Tests :

- `tests/test_resources.py::TestSlotsPolling` : trois tests échouent sans la correction ;
- `test_dashboard_operations_never_polls_slots` simule trois rafraîchissements du portail.

## 3. Le gestionnaire (`fygo/resources.py`, `python3 -m fygo resources …`)

| Commande | Rôle |
|---|---|
| `fygo resources etat [--json]` | inventaire réel : état, mémoire GPU mesurée (fdinfo) et estimée, RAM de chaque instance, inactivité (journal), coût de rechargement, autres consommateurs du GPU, constats |
| `fygo resources prevoir OP` | besoin mémoire **avant** de lancer `OP` (voir ci-dessous) |
| `fygo resources proposer OP` | décision **en mode proposition** : `lancer`, `liberer_puis_lancer` (avec la liste des déchargements et la requête `POST /models/unload` qui le ferait, **non envoyée**) ou `attendre` (file d'attente au lieu d'un refus sec) |
| `fygo resources simuler [--depuis DATE] [--images N] [--json]` | compare les stratégies (§ 4) ; `--depuis` rejoue aussi le journal réel |
| `GET /api/ressources` | inventaire + proposition pour une image ; droits de lecture du portail, cache 20 s, aucune écriture |

Opérations reconnues par `prevoir` et `proposer` :

| Opération | Besoin calculé |
|---|---|
| `llm:MODELE` | estimation du routeur ; 0 si le modèle est déjà chargé |
| `rag[:MODELE]` | embed + rerank + modèle de conversation |
| `donnees` | modèle de conversation seul (les calculs sont faits sur CPU) |
| `image`, `video` | `memory_gb` du modèle + `gpu_margin_gb`, en GPU **et** en RAM |

**Politique proposée.** Un modèle n'est proposé au déchargement que s'il remplit trois conditions :

1. il est chargé et éveillé ;
2. il n'a pas servi depuis au moins `unload_min_idle_s` = 120 s ;
3. le routeur ne le montre pas occupé.

Choix des modèles à décharger :

- Le score de conservation d'un modèle est `coût_rechargement × exp(−inactivité / 900 s) / Gio libérés`.
- On décharge en priorité **un seul** modèle suffisant, celui dont la perte coûte le moins.
- Sinon, on ajoute des modèles un à un, par score croissant.
- Si rien ne convient, l'opération est mise en **file d'attente** (au plus `queue_max_s` = 30 min), plutôt que refusée.

**Contrôle d'admission.** Quand FYGO Creative refuse faute de mémoire GPU, il joint maintenant la proposition
(`admission()["proposition"]`, `execute: false`). Le chat l'affiche, par exemple : « Le gestionnaire de ressources
propose, sans l'exécuter, de décharger gpt-oss-120b (inactif depuis 78 min, rechargement 21,1 s) : décision de
l'administrateur ». Le refus reste un refus : rien n'est déchargé.

## 4. Stratégies comparées (SIMULATION)

### 4.1 Le simulateur

`fygo/ressim.py` modélise le routeur b12418 tel que le journal le montre :

- un emplacement par modèle ;
- veille après `veille_s` d'inactivité ;
- un réveil ou un chargement coûte le coût mesuré ;
- un chargement exige mémoire libre − besoin ≥ 16 Gio (`memory_margin_mib`) et au plus 4 instances, sinon le routeur
  évince l'instance inactive la moins récemment utilisée (LRU) ;
- la mémoire par modèle est mesurée (fdinfo) ou, à défaut, estimée par le routeur ;
- une image occupe 10 Gio pendant 33 s (mesures de la V0.10) et exige 12 Gio libres ;
- un seul verrou image.

| Stratégie | Description |
|---|---|
| A. actuelle constatée | veille 900 s, mais un portail ouvert lit `/slots` : les modèles chargés ne s'endorment jamais ; refus sec |
| B. actuelle corrigée | veille 900 s effective (la correction du § 2) ; refus sec |
| C. veille agressive | veille 120 s pour tous ; refus sec |
| D. déchargement à la demande | B + avant une image, déchargement d'un modèle inactif depuis au moins 120 s ; file d'attente sinon |
| E. adaptative | D + veille 300 s pour les modèles d'au moins 18 Gio (qwen3.6, 120b), 900 s pour les autres |

Scénarios, une journée chacun (graine fixe) :

| Scénario | Contenu |
|---|---|
| conversation | 12 sessions 20b |
| rag | 40 questions : embed + rerank + 20b |
| donnees | 20 analyses longues |
| image_apres_qwen | sessions qwen3.6, puis images à +5, +20 et +40 min |
| simultane | 20b, qwen3.6, 120b et une rafale d'images en même temps |
| image_apres_mission_120b | **reconstitution du 20/11** (détail ci-dessous) |
| journee_mixte | un mélange des scénarios précédents |
| journal réel | **trace réelle** du 13 au 20/11 : 51 092 requêtes relues dans le journal de fygo-llm, plus 24 ou 100 images à des heures tirées au hasard |

Le scénario image_apres_mission_120b reconstitue le 20/11. Une mission 120b tourne pendant que l'Assistant (20b + RAG)
sert les questions. Cinq minutes après le début de la mission, un autre processus prend 8 Gio du GPU. Les images
arrivent pendant la mission, puis 3, 10, 30 et 90 min après sa fin.

### 4.2 Résultats

Valeurs du tableau :

- **attente** : délai avant le début du traitement (file + chargement ou réveil), moyenne et p95, en secondes ;
- **Gio·h inactifs** : mémoire GPU immobilisée par des modèles chargés qui ne servent pas.

Résultats complets : `fygo resources simuler --json`.

| Scénario | Stratégie | Attente moy. / p95 (s) | Réveils | Recharg. < 10 min | Images refusées | Attente image max (s) | Gio·h inactifs |
|---|---|---|---|---|---|---|---|
| **journal réel + 24 images** (7 j) | A | 0,19 / 0 | 0 | 52 | 0/24 | 0 | **4 732** |
| | B | 0,27 / 0 | 138 | 69 | 0/24 | 0 | 749 |
| | C | 0,33 / **1,5** | **319** | **219** | 0/24 | 0 | 271 |
| | D | 0,27 / 0 | 138 | 69 | 0/24 | 0 | 749 |
| | E | 0,28 / 0 | 146 | 78 | 0/24 | 0 | 549 |
| **journal réel + 100 images** | A, B, C | (idem) | | | **2/100** | — | |
| | D, E | (idem) | | | **0/100** | 24,6 | |
| **image après mission 120b** | A | 0,24 / 0 | 0 | 0 | **10/10** | — | 654 |
| | B | 1,68 / 4,0 | 54 | 3 | 1/10 | 0 | 121 |
| | C | 1,68 / 4,0 | 55 | 3 | 0/10 | 0 | 39 |
| | D | 1,68 / 4,0 | 53 | 3 | **0/10** (1 déchargement) | 0 | 121 |
| | E | 1,68 / 4,0 | 54 | 3 | 0/10 (1 déchargement) | 0 | 110 |
| rag | A / B / C | 0,19 / 1,13 / 1,87 | 0 / 63 / 102 | 0 / 30 / 31 | — | — | 231 / 115 / 19 |
| conversation | A / B / C | 0,05 / 0,61 / 0,61 | 0 / 11 / 11 | — | — | — | 149 / 51 / 18 |
| simultane | toutes | **40 / 142** | 0 à 5 | 46 | 0/12 | 0 | 394 (A) à 8 (C) |

### 4.3 Lecture

- **A → B (la correction)** :
  - mémoire immobilisée sur la semaine réelle divisée par 6,3 (4 732 → 749 Gio·h, soit environ 28 → 4,5 Gio en moyenne) ;
  - cas du 20/11 : 10 images refusées sur 10 deviennent 1 sur 10 ;
  - coût : environ 20 réveils par jour (4 s pour le 20b au premier message après 15 min de pause) et +0,08 s d'attente
    moyenne par requête.
- **La veille agressive (C) paie trop cher** :
  - sur la trace réelle, réveils × 2,3 et rechargements rapprochés × 3,2 (moins de 10 min après la veille) ;
  - le p95 passe de 0 à 1,5 s ;
  - son gain mémoire ne sert à rien la plupart du temps : le routeur garde déjà 16 Gio libres à chaque chargement, plus
    que les 12 d'une image.
- **D (déchargement à la demande + file)** coûte la même chose que B quand rien ne manque. Il élimine les refus
  restants :
  - le refus juste après une mission 120b ;
  - les collisions entre deux images (2 sur 100), mises en file au lieu d'être refusées (attente maximale 24,6 s).
- **E** n'apporte qu'un gain modeste sur D : −27 % de Gio·h sur la trace réelle, pour 8 réveils de plus (dont des 120b
  à 21 s). Autre limite : `--sleep-idle-seconds` est un réglage **global** du routeur. Un délai par modèle dans le
  fichier de préréglages n'a pas été vérifié.
- **Demandes simultanées (20b + qwen3.6 + 120b)** : aucune politique de veille n'y change rien (40 s d'attente moyenne,
  50 évictions LRU). C'est la règle de la V0.11 qui protège : le 120b seulement sur forçage.

### 4.4 Calibrage et limites

- **Calibrage.**
  - Sur la même semaine, le journal réel compte 112 chargements (redémarrages compris) et 100 réveils. B en simule 90 et
    138, A 94 et 0. La réalité se situe entre les deux, ce qui est cohérent avec un portail ouvert une partie du temps
    seulement.
  - Les réveils réels sont sous-estimés ou surestimés selon les heures d'ouverture du portail, inconnues.
- **Limites du simulateur.**
  - Les demandes sont traitées dans l'ordre d'arrivée : une image en file ne voit pas les requêtes arrivées pendant son
    attente.
  - Le ralentissement d'environ 30 % de deux générations simultanées n'est pas modélisé.
  - La mémoire d'une instance est constante (pas de croissance du cache).
  - L'occupant extérieur de 8 Gio du scénario 120b est une **hypothèse** ajustée sur les 10,2 Gio observés, pas une
    mesure.
- **Images** : les 24 ou 100 images de la trace réelle sont injectées au hasard (graine fixe), pas relues.

## 5. Décision recommandée

1. **Fusionner la correction `/slots`** : effet A → B. C'est du code FYGO seul, sans redémarrage de fygo-llm ni
   changement de configuration. Retour arrière : `git revert`.
2. **Adopter D en mode proposition** : `fygo resources proposer`, message du chat, `GET /api/ressources`. La file
   d'attente reste une **proposition** affichée à l'utilisateur (« réessayez dans quelques minutes »). Le déchargement
   n'est jamais exécuté par FYGO.
3. **Décision du propriétaire, plus tard** : autoriser l'exécution du déchargement proposé (`POST /models/unload` sur le
   routeur), d'abord derrière une option désactivée par défaut et une confirmation humaine. **Non implémenté.**
4. **Ne pas adopter C.** E n'est utile que si les images deviennent fréquentes ; à réévaluer avec `fygo resources
   simuler --depuis …` quand le journal en contiendra.
5. **À mesurer ensuite** :
   - la RAM gardée en veille par le cache d'invites (8,2 Gio pour le 20b), avec `--cache-ram` ;
   - l'origine des Gio « hors modèles » (désormais listés par `autres_processus_gpu`).

## 6. Reproduire

```
python3 -m fygo resources etat                       # hors bac à sable (journal, routeur)
python3 -m fygo resources proposer image
python3 -m fygo resources simuler                    # scénarios synthétiques (bac à sable possible)
python3 -m fygo resources simuler --depuis 2026-11-13 --images 24
flock ~/experiments/.gpu-bench.lock python3 scripts/essai-veille.py --idle 6   # routeur privé, embeddings 0,6B sur CPU
python3 -m unittest tests.test_resources
```

Données de cette étude, hors dépôt : `~/experiments/fygo-v012-gpu-data/`. On y trouve :

- `evts.txt` : extrait filtré du journal ;
- `trace-13-20.json` : 51 092 requêtes ;
- `simulation.json` et `simulation.md` ;
- `essai-veille.json`.
