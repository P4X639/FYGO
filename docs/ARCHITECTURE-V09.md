# Architecture V0.9 — phase 5 : chargement des modèles, mémoire au repos, mise en veille, reprise après incident

Nuit du 19 au 20/11/2026. **Mesures réelles, lecture seule** ; **rien n'a été appliqué** : ni `fygo.toml` de production, ni
préréglages du llama-server, ni services. Toutes les propositions ci-dessous attendent une décision du propriétaire.

Sources (copiées dans `docs/mesures-v09/`) :
- journal systemd du llama-server de production, 15/11 18 h 57 → 20/11 0 h 04 (101 h, ≈ 15 000 requêtes) :
  `fygo labo --collecte` (`fygo/llmjournal.py`) et `scripts/archi-veille.py` ;
- photographie mémoire des services : `scripts/archi-memoire.py` (cgroups systemd, `/proc`, `podman stats`, sysfs GPU) ;
- estimation mémoire du routeur : `GET /models` (champ `memory`) ;
- démarrage de fygo-ui : serveur en processus sur port éphémère (clone, copie des données), 5 essais.

## Critères d'acceptation (fixés au début du chantier)

1. Chaque chiffre vient d'une mesure datée sur la machine (ou d'un journal réel), avec sa source.
2. Aucune modification de la production ; la mise en veille et `models_max` sont **observés** (journal), pas essayés.
3. Chaque proposition est chiffrée (gain, coût, risque) et accompagnée du test qui la validerait.

## 1. Temps de chargement d'un modèle

Mesuré dans le journal : délai entre le lancement de l'instance et « model loaded » (horloge de l'instance).

| Modèle | Fichier | Chargement médian (p10–p90, n) | Réveil après veille, médian (n) |
|---|---|---|---|
| gpt-oss-20b | 12 Gio | 4,0 s (1,3–4,6, n = 35) | 4,1 s (n = 29) |
| qwen3.6-35b-a3b | 21 Gio | 8,0 s (7,4–9,2, n = 25) | 8,2 s (n = 11) |
| gpt-oss-120b | 61 Gio | **21,4 s** (20,1–24,6, n = 19) | — |
| embed / rerank | 0,6 Gio | 0,7 s | 0,7 / 1,0 s |

- Débit de chargement ≈ 2,6 à 3 Gio/s : lecture depuis le cache de pages (« tiède »). Le chargement **à froid** (fichier
  hors cache) n'a pas été mesuré : il faudrait vider le cache (privilège administrateur) ou décharger un modèle en service.
- Le routeur lui-même est prêt en **0,25 s** après son démarrage (journal du 18/11 12 h 02 : `Started` → `listening`) ; les
  modèles se rechargent ensuite à la demande.
- **Un réveil coûte un chargement complet** : `--sleep-idle-seconds` libère les poids. Preuve indirecte concordante : au
  début du banc n° 6 (19/11 15 h 04), tous les modèles dormaient et la mémoire GPU utilisée était de **1,84 Gio**.

## 2. Coût mémoire des services (20/11 0 h 15, `docs/mesures-v09/archi-memoire-20261120-0015.json`)

Machine : 30,5 Gio de RAM hôte (le reste des 128 Go est attribué au GPU : 96 Gio de VRAM), swap 8 Gio.

| Service | Mémoire (cgroup / RSS) | Remarque |
|---|---|---|
| fygo-ui | 47 Mio | serveur Python |
| fygo-chat-adapter | **348 Mio** (pic 407) | le plus gros des services Python |
| fygo-chat (Open WebUI, conteneur) | 92 Mio | `podman stats` |
| fygo-search (SearXNG, conteneur) | 22 Mio | |
| fygo-llm, routeur | 47 Mio | |
| instance embed / rerank | 136 / 167 Mio RSS | |
| instance qwen3.6 | 1 050 Mio RSS | |
| instance **gpt-oss-20b** | **8 332 Mio RSS** | cache d'invites en RAM, voir ci-dessous |
| **Total cgroup fygo-llm** | 18,2 Gio (pic 22,1 Gio) | inclut le cache de pages des fichiers de modèles |
| Hôte | 12,6 Gio disponibles, **2,7 Gio de swap utilisés** | |
| GPU | 36,7 Gio VRAM + 2,1 Gio GTT | 20b + qwen3.6 + embed + rerank chargés ; **1,84 Gio** quand tout dort |

**Constat principal** : l'instance gpt-oss-20b garde **≈ 8 Gio de RAM hôte** privée. C'est le **cache d'invites** du
llama-server (`--cache-ram`, défaut **8 192 Mio**, non réglé par FYGO) : le journal montre 341 évictions « making room for
prompt cache entry » du 19/11 0 h au 20/11 0 h 10 — le cache est plein en permanence. Sur 30,5 Gio de RAM hôte, c'est le premier poste de
consommation, et il explique en partie le swap observé (le commentaire de `models_max` dans `fygo.toml` mentionnait déjà
« swap plein après une nuit »).

## 3. Mise en veille (`sleep_idle_seconds = 900`) et `models_max = 4` — observation

Configuration lue (`fygo.toml`, `var/llama-preset-gpu.ini`) : veille après 900 s sans requête, 4 instances au plus, marge
mémoire 16 Gio, `parallel = 1`. Le préréglage est **par modèle** (sections `[gpt-oss-20b]`, `[embed]`…), donc un seuil
de veille par modèle est techniquement possible.

Observé sur 101 h : 36 mises en veille de 20b, 16 de qwen3.6, 10 de 120b, 34 d'embed, 30 de rerank ; **54 évictions LRU**
(20b 13, qwen3.6 16, 120b 12, embed 11, rerank 2), presque toutes déclenchées par le chargement du 120b (60 Gio).

**Rejeu** (`scripts/archi-veille.py`, `docs/mesures-v09/archi-veille.json`) : à partir des instants réels de chaque
requête, nombre de réveils et mémoire libérée pour d'autres seuils. Ramené à 24 h :

| Seuil | 20b : réveils/j | 20b : attente/j | 20b : VRAM libérée en moyenne | qwen3.6 : réveils/j | qwen3.6 : attente/j | qwen3.6 : VRAM libérée moy. |
|---|---|---|---|---|---|---|
| 300 s | 15,9 | 64 s | 8,3 Gio | 8,8 | 72 s | 18,0 Gio |
| **900 s (actuel)** | **9,2** | **37 s** | **7,4 Gio** | **5,9** | **49 s** | **17,0 Gio** |
| 1 800 s | 8,1 | 33 s | 6,4 Gio | 5,2 | 43 s | 15,9 Gio |
| 3 600 s | 5,5 | 22 s | 4,7 Gio | 4,5 | 37 s | 13,8 Gio |
| 7 200 s | 2,6 | 11 s | 2,8 Gio | 2,8 | 23 s | 10,6 Gio |

(attente = réveils × durée médiane de réveil mesurée ; VRAM libérée = heures de veille × mémoire du modèle / durée observée.)

Lecture : chaque réveil de gpt-oss-20b est une attente de **4 s visible** au premier message du chat ; la VRAM n'est pas la
ressource rare (≈ 59 Gio libres avec 20b + qwen3.6 chargés, 96 Gio au total). Le rejeu suppose les mêmes requêtes aux
mêmes instants (pas de rétroaction) et ignore les évictions.

## 4. Reprise après incident — ce qui existe

| Mécanisme | État constaté |
|---|---|
| systemd `Restart=on-failure` | fygo-llm, fygo-ui, fygo-chat-adapter (5 s), fygo-chat, fygo-search (10 s) ; `NRestarts = 0` pour tous depuis leur dernier démarrage |
| Dernier incident journalisé | fygo-llm, 18/11 11 h 56 : sortie en échec (code 1), relancé à 12 h 00 puis 12 h 02 ; aucun depuis |
| Temps de reprise mesurés | routeur prêt en 0,25 s ; modèles rechargés à la demande (4 / 8 / 21 s) ; fygo-ui prêt en **0,05 s** (médiane de 5 démarrages, 32 Mio RSS, `docs/mesures-v09/archi-demarrage-ui.json`) |
| Missions | reprise sur confirmation (`fygo mission --resume`), validée le 17/11 (`resilience-validation.json` : 3/3 scénarios) |
| Sauvegardes | `fygo-backup.timer` quotidien ; restauration documentée (docs/ROLLBACK.md) |
| `fygo-watch.timer` | désactivé volontairement (remplacé par la veille Intelligence) — sans rôle de reprise |
| Limites | pas de limite mémoire (`MemoryMax`) sur fygo-llm, fygo-ui, l'adaptateur ; pas de contrôle de santé actif qui relance un service bloqué mais vivant (seule la sortie en échec relance) |

Aucun essai d'arrêt brutal n'a été fait cette nuit : sur la production c'est interdit, et une instance d'essai du
llama-server aurait concurrencé le chantier « fiabilité » sur le GPU. Le port 8099 étant réservé à l'intégration, la mesure
de fygo-ui a été faite avec un serveur en processus (port éphémère).

## 5. Propositions chiffrées (aucune appliquée)

| # | Proposition | Gain attendu (mesuré ou calculé) | Coût / risque | Test de validation |
|---|---|---|---|---|
| A1 | `--cache-ram 2048` pour les modèles de conversation (préréglage généré par `fygo.compute`) | **≈ 6 Gio de RAM hôte** rendus (20b : 8,3 Gio RSS dont ≈ 8 Gio de cache) ; moins de swap | moins de réutilisation d'invites entre conversations : au pire relire l'invite (20b : 1 958 t/s, soit ≈ 2 s pour 4 000 jetons) ; l'emplacement unique (`parallel = 1`) garde déjà sa propre réutilisation (1 032 sélections « LCP » entre 20 h et minuit le 19/11) | instance d'essai avec 2048 puis 8192 : validation de l'Assistant (même jeu), premier jeton médian et p95, RSS et swap après 2 h |
| A2 | Veille de gpt-oss-20b à 3 600 s (les autres modèles inchangés) | réveils 9,2 → 5,5 par jour, attente visible 37 → 22 s/jour | +2,7 Gio de VRAM occupée en moyenne (sur ≈ 59 Gio libres) ; et, si la veille libère aussi le cache d'invites, plus de RAM hôte tenue — à vérifier | une semaine de journal : compter les réveils et la mémoire hôte ; rejeu `archi-veille.py` |
| A3 | Garder 900 s pour qwen3.6 et gpt-oss-120b | — (1 800 s ne retirerait que 0,7 réveil/jour à qwen3.6) | — | — |
| A4 | Option `--metrics` du routeur | file d'attente réelle (`requests_deferred`) pour le routage en mode conseil (docs/ROUTAGE-CONSEIL.md) | redémarrage de fygo-llm ; surcoût négligeable attendu (à mesurer) | `fygo route --advisory-report` avant/après |
| A5 | `MemoryHigh` sur fygo-chat-adapter (ex. 768 Mio) et fygo-ui (256 Mio) | borne un emballement mémoire (adaptateur : 348 Mio, pic 407) | ralentissement si la borne est atteinte ; aucune donnée d'emballement à ce jour | surveiller `MemoryPeak` une semaine avant de fixer la valeur |
| A6 | Contrôle de santé actif (minuterie qui sonde `/health`, `/api/version` et relance après N échecs) | reprise d'un service bloqué mais vivant (non couvert aujourd'hui) | relance intempestive pendant un long calcul : exiger N échecs espacés | scénario d'essai : processus suspendu (SIGSTOP) sur une instance d'essai |
| A7 | Décodage spéculatif (n-grammes, sans modèle d'ébauche ; ou MTP pour qwen3.6 après téléchargement) | gain de génération **non mesuré** (le moteur b12418 le propose : `--spec-type`) | qualité inchangée en principe ; débit variable selon les tâches | banc complet avec et sans, verdict ADR-064 (docs/INNOVATIONS-V09.md) |

Priorité proposée : **A1** (premier poste de RAM hôte, gain chiffré, test simple), puis A2 et A4 (mêmes redémarrage et
fenêtre d'essai), A7 quand le GPU est libre.
