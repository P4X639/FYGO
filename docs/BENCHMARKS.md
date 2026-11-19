# BENCHMARKS — mesures réellement exécutées

Machine : Ryzen AI MAX+ 395, Radeon 8060S (96 Gio de VRAM réservée), Ubuntu 26.04.1,
Mesa 26.0.8 (RADV), llama.cpp b12418. Toutes les mesures datent du 2026-11-15 et sont
dans la table `bench` de `var/fygo.db`. Rien ici n'est repris d'une source tierce.

## 1. Débit par backend (llama-bench, 2 répétitions, génération de 128 jetons)

Commande : `python3 -m fygo autotune` (CPU et Vulkan) ; ROCm : même llama-bench dans le
conteneur `kyuz0/amd-strix-halo-toolboxes:rocm-10.0` (voir INSTALLATIONS.md).

| Modèle | Backend | Génération (t/s) | Invite 512 | Invite 4 096 | Invite 16 384 | Mémoire au pic |
|---|---|---|---|---|---|---|
| gpt-oss-20b MXFP4 (12,1 Go) | CPU pur, 16 threads | 40,9 | 243 | 220 | — | 21,1 Gio RAM |
| | **Vulkan**, 8 threads | **75,9** | **2 383** | **2 301** | 1 957 | 11,8 Gio GPU |
| | ROCm 10.0 (conteneur) | 73,1 | 2 092 | 2 118 | 1 772 | non relevée |
| Qwen3.6-35B-A3B UD-Q4_K_M (22,1 Go) | CPU pur, 16 threads | 27,4 ¹ | 226 ¹ | — | — | ≈ 3 Gio en swap ¹ |
| | **Vulkan**, 8 threads | **61,6** | 1 665 | 1 609 | 1 412 | 21,3 Gio GPU |
| | ROCm 10.0 (conteneur) | 56,4 | 1 544 | **1 675** | 1 389 | non relevée |

¹ Mesure isolée faite plus tôt dans le bac à sable ; `autotune` écarte désormais cette
configuration (modèle > 60 % de la RAM système).

Lecture :
- **Vulkan contre CPU** : génération × 1,9 (gpt-oss-20b) et × 2,2 (Qwen) ; traitement de
  l'invite × 10. Latence d'un échange type (4 000 jetons d'invite + 400 générés) :
  28,1 s en CPU, 7,0 s en Vulkan pour gpt-oss-20b ; 9,0 s en Vulkan pour Qwen.
- **Vulkan contre ROCm** : Vulkan devant en génération (+4 % et +9 %), équivalent sur
  l'invite (ROCm devant d'un cheveu sur Qwen à 4 096). Aucun plantage d'un côté ni de
  l'autre jusqu'à 16 384 jetons. Les écarts d'invite sont du même ordre que la dispersion
  entre répétitions de ROCm (écart-type jusqu'à 100 t/s à 512) : ne pas sur-interpréter.
  Flash attention forcée (`-fa on`) sous ROCm : aucun effet mesurable.
- **Stabilité au contexte long** : le débit d'invite baisse de 15 % (Vulkan) à 16 384
  jetons, sans erreur.
- **Threads** : en CPU, 16 threads battent 32 (41 contre 23 t/s). En Vulkan, 8 ou 16
  threads donnent le même débit (61,6 contre 61,5 t/s) : le CPU n'est pas le facteur limitant.
- **Piège de mesure** : avec `-ngl 0`, un build Vulkan délègue encore des opérations au
  GPU (invite à 1 282 t/s au lieu de 243). La base CPU exige `-dev none` ; `fygo bench`
  et les préréglages l'appliquent désormais.

Décision qui en découle : Vulkan pour tous les modèles (plan dans
`var/compute-plan.json`) ; ROCm reste disponible par conteneur pour re-mesurer plus tard.

### Modèles supplémentaires (Vulkan, `fygo autotune`, service arrêté pendant la mesure)

| Modèle | Génération (t/s) | Invite 512 | Invite 4 096 | VRAM au pic | Latence type |
|---|---|---|---|---|---|
| gpt-oss-120b MXFP4 (63,4 Go) | 54,5 | 1 120 | 1 088 | 59,6 Gio | 11,0 s |
| Qwen3.8-27B UD-Q5_K_M (19,9 Go, dense) | 11,0 | 422 | 402 | 19,2 Gio | 46,4 s |

Le modèle de 120 milliards de paramètres (MoE) génère cinq fois plus vite que le modèle
dense de 27 milliards : sur cette machine, le nombre de paramètres **actifs** compte,
pas la taille. Qwen3.8-27B a été retiré (ADR-020).

### Mémoire système : la vraie limite

Avec quatre modèles chargés : 81,9 Gio de VRAM utilisés, mais seulement 8,8 Gio de RAM
système disponibles et 4 Gio de swap entamés. Processus llama-server en veille : 7,5,
4,9 et 2,0 Gio de mémoire résidente. Avec deux modèles chargés : 15 Gio disponibles.
D'où `models_max = 3` (ADR-019).

### llama.cpp b12430 contre b12418 (16/11, Vulkan, 8 threads, 3 répétitions)

| Modèle | Build | Invite 512 | Invite 4 096 | Génération |
|---|---|---|---|---|
| gpt-oss-20b | b12418 | 2 387 ± 39 | 2 353 ± 3 | 76,6 ± 0,6 |
| | b12430 | 2 406 ± 14 | 2 326 ± 25 | 76,1 ± 0,3 |
| Qwen3.6-35B-A3B | b12418 | 1 635 ± 20 | 1 608 ± 6 | 61,5 ± 0,1 |
| | b12430 | 1 659 ± 19 | 1 607 ± 8 | 61,6 ± 0,1 |

Aucune différence au-delà de la dispersion : b12418 reste en service.

## 2. Qualité (suites locales, température 0, 4 096 jetons au plus)

| Modèle | Contexte | `core` (14) | `hard` (19) | Débit en service |
|---|---|---|---|---|
| gpt-oss-20b | CPU, bac à sable | 14/14 | 18/19, 18/19 (2 passes) | 39 t/s |
| gpt-oss-20b | Vulkan, service | — | 19/19 | 73 t/s |
| Qwen3.6-35B-A3B | CPU, bac à sable | — | 18/19 | 27 t/s |
| Qwen3.6-35B-A3B | Vulkan, service | — | 18/19 | 60 t/s |

Tous les échecs concernent la même tâche (`hc3`) et la même cause : le raisonnement
boucle, épuise les 4 096 jetons et la réponse est vide. Ce n'est pas déterministe
(gpt-oss-20b : échec sur 2 passes CPU, réussite sur la passe GPU). **Ces suites ne
départagent pas les modèles** ; l'écart d'un point est dans le bruit.

### Suite agentique (`evals/agentic.json` : 10 tâches complètes, tests cachés, Vulkan)

L'agent développeur travaille avec ses outils dans un espace de travail neuf ; un test
qu'il ne voit pas juge le résultat. Corrigés prouvés par `evals/build_agentic.py --verify`.

| Modèle | Passe 1 | Passe 2 (après ADR-023) | Durée d'une passe | Appels d'outils |
|---|---|---|---|---|
| gpt-oss-120b | **10/10** | — | 364 s | 63 |
| qwen3.6-35b-a3b | 8/10 (a5, a9) | 9/10 (a9) | 380 s, 498 s | 41, 46 |
| gpt-oss-20b | 8/10 (a5, a8) | 8/10 (a5, a7) | 227 s, 352 s | 47, 49 |
| Qwen3.8-27B (retiré) | 8/10 (a5, a8) | — | 2 151 s | 44 |

Lecture prudente : un seul passage par cellule ; gpt-oss-20b échoue sur des tâches
différentes d'une passe à l'autre, donc ±1 tâche est du bruit. Ce qui ressort malgré
cela : gpt-oss-120b est le seul sans échec ; a5 (cache LRU avec expiration) est la tâche
la plus dure ; la relance du développeur muet a débloqué a5 pour Qwen3.6.
Un tout premier passage (5/10 pour gpt-oss-20b) était faussé par le banc lui-même
(`python -I` empêchait les imports locaux) : écarté, défaut corrigé (ADR-022).

Nature des échecs restants : a5 chez gpt-oss-20b = appel d'outil mal formé, deux fois de
suite (contenu avec triples guillemets) ; a9 chez Qwen3.6 = validation du mois oubliée ;
a7 et a8 = erreurs de réalisation (nom de fonction traduit, clé nulle conservée).

### Suite agentique élargie (23 tâches × 2 essais, nuit du 15 au 16 novembre, Vulkan)

Après les correctifs de la session 3 (limite de génération à 8 192 jetons, un emplacement
par modèle, compaction du contexte — ADR-028, 029, 031). Commande :
`scripts/eval-all.sh nuit 2 gpt-oss-20b qwen3.6-35b-a3b gpt-oss-120b` ; détail dans
`var/eval-nuit-<modèle>.json`. **Non comparable au tableau précédent** (banc différent).

| Modèle | Réussite (46 essais) | Jeu `reglage` (20) | Jeu `controle` (26) | Durée | Appels d'outils | Tâches non réussies deux fois |
|---|---|---|---|---|---|---|
| qwen3.6-35b-a3b | 43/46 = 93 % | 90 % | 96 % | 3 279 s | 213 | a9 0/2, b8 1/2 |
| gpt-oss-120b | 42/46 = 91 % | 90 % | 92 % | 3 156 s | 232 | a5, a6, b7, b9 : 1/2 chacune |
| gpt-oss-20b | 41/46 = 89 % | 85 % | 92 % | 3 078 s | 322 | a7, a8, a10, b2, b12 : 1/2 chacune |

Lecture :
- **Les trois modèles ne sont pas départagés.** Un à deux essais d'écart sur 46 ; l'intervalle
  d'incertitude d'un taux de 90 % sur 46 essais est d'environ ±9 points. Dire que Qwen3.6
  « bat » gpt-oss-120b serait une surinterprétation.
- **gpt-oss-120b n'apporte pas de gain mesurable sur ces tâches**, qui tiennent en un fichier
  ou deux. Son intérêt éventuel sur des tâches plus longues reste à mesurer (mission n°6 :
  il a mené à bien les étapes « complexes », un seul cas).
- Le jeu `controle`, jamais utilisé pour régler la boucle d'agent, n'est pas plus dur que
  `reglage` : pas de signe de sur-ajustement de la boucle aux tâches a1–a10.
- Seul échec systématique : a9 pour Qwen3.6 (mois 13 accepté comme date valide, 0/2).
  Tous les autres échecs sont instables d'un essai à l'autre (1/2).
- Nature des échecs : erreurs de réalisation (logique fausse, nom de fonction changé) ;
  deux fois gpt-oss-120b s'arrête sans avoir écrit le fichier demandé (a6, b7) ; une fois
  encore un appel d'outil coupé malgré la limite relevée (b8, Qwen3.6, réponse de plus de
  13 000 caractères). Plus aucun dépassement de contexte.
- La suite plafonne vers 90 % : elle sert de garde-fou contre les régressions, pas encore à
  classer les modèles. Il faut des tâches plus dures (NEXT_STEPS).

### Suite agentique longue (7 tâches à plusieurs fichiers × 2 essais, 16 novembre, Vulkan)

`evals/agentic_long.json` (ADR-034), 40 appels d'outils permis. Commande :
`SUITE=agentic_long scripts/eval-all.sh long 2 gpt-oss-20b qwen3.6-35b-a3b gpt-oss-120b` ;
détail dans `var/eval-long-<modèle>.json`. Score enregistré sous `agent_long`.

| Modèle | Réussite (14 essais) | Durée | Appels d'outils | c1 | c2 | c3 | c4 | c5 | c6 | c7 |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-oss-20b | 5/14 = 36 % | 5 265 s | 336 | 0/2 | 0/2 | 0/2 | 2/2 | 1/2 | 1/2 | 1/2 |
| qwen3.6-35b-a3b | 5/14 = 36 % | 4 923 s | 129 | 0/2 | 1/2 | 0/2 | 2/2 | 0/2 | 1/2 | 1/2 |
| gpt-oss-120b | 3/14 = 21 % | 4 499 s | 201 | 0/2 | 0/2 | 0/2 | 0/2 | 0/2 | 1/2 | 2/2 |

Lecture :
- **La suite n'est plus saturée** (21 à 36 % contre ≈ 90 % sur la suite courte), mais avec
  14 essais par modèle elle **ne départage toujours pas** : l'écart entre 5/14 et 3/14 n'est
  pas significatif. Elle sert maintenant de métrique pour améliorer la boucle d'agent.
- **gpt-oss-120b ne montre aucun avantage sur les tâches longues non plus** ; il est même
  dernier ici. Rien ne justifie de lui confier par défaut les étapes « complexes ».
- c1 (cinq défauts répartis dans un interpréteur) et c3 (moteur de requêtes d'après une
  spécification) : 0/6, aucun modèle n'y arrive.
- Une part des échecs vient de la boucle d'agent ou d'habitudes d'outillage, pas du raisonnement :
  - appel d'outil coupé par la limite de génération, qui fait tomber la tâche entière
    (Qwen3.6, c1 et c3, 0 appel abouti) — la limite de 8 192 jetons ne suffit pas quand le
    modèle écrit un gros fichier d'un seul bloc ;
  - fin sans avoir écrit le fichier demandé (gpt-oss-120b, c4 deux fois ; Qwen3.6, c5 deux fois) ;
  - fichier rempli d'un texte de correctif (« *** Begin Patch », « @@ ») au lieu du code
    (gpt-oss-20b, c5 et c6) : le modèle croit disposer d'un outil d'application de correctif ;
  - consigne explicite ignorée (gpt-oss-120b utilise `difflib` malgré l'interdiction, c5 deux fois).
- Les autres échecs sont des erreurs de réalisation face à la spécification (nom de méthode
  changé, format de sortie à deux champs au lieu de trois, cas limites).
- L'outil `fs_grep` a été ajouté après le lancement de cette passe : une passe ultérieure
  ne sera pas strictement comparable.

### Suite longue, seconde passe après corrections de la boucle d'agent (16/11, 12 h 53 → 16 h 07)

Changements entre les deux passes, tous à la fois : budget de réflexion de 3 072 jetons, relance
sur réponse vide, rattrapage d'un appel coupé, outils `fs_edit` et `fs_grep`, refus d'un correctif
écrit à la place du code, consigne de relecture finale (ADR-041). Détail : `var/eval-long2-*.json`.

| Modèle | Passe 1 (matin) | Passe 2 | c1 | c2 | c3 | c4 | c5 | c6 | c7 | Durée | Appels d'outils |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen3.6-35b-a3b | 5/14 | **7/14** | 1/2 | 1/2 | 0/2 | 2/2 | 1/2 | 0/2 | 2/2 | 6 588 s | 302 (129 avant) |
| gpt-oss-20b | 5/14 | **3/14** | 0/2 | 0/2 | 0/2 | 0/2 | 0/2 | 2/2 | 1/2 | 5 037 s | 329 (336 avant) |
| Total | 10/28 | 10/28 | | | | | | | | | |

Lecture honnête :
- **Aucun gain net démontré** : 10/28 avant, 10/28 après. Qwen3.6 monte de deux essais,
  gpt-oss-20b descend de deux ; avec 14 essais par cellule, aucun de ces écarts n'est significatif.
- Ce qui a réellement changé est le comportement : Qwen3.6 agit (302 appels d'outils contre 129)
  et réussit pour la première fois c1 et c5 ; `fs_edit` est adopté (150 appels sur la passe).
- Hypothèse à vérifier, non établie : le budget de réflexion aide Qwen3.6 (qui tournait à vide)
  et gêne gpt-oss-20b (c4 passe de 2/2 à 0/2, sur des erreurs de calcul). Essai dédié lancé :
  gpt-oss-20b sans borne de réflexion, même boucle d'agent.
- Le rattrapage d'un appel d'outil coupé ne suffit pas : deux tâches tombent encore après deux
  relances (c5 gpt-oss-20b, c6 Qwen3.6), le modèle renvoyant le même long code.
- c3 reste à 0/10 sur toutes les passes et tous les modèles.
- **La suite manque de puissance statistique** : il faut au moins 4 à 6 essais par tâche pour
  juger un changement, soit plusieurs heures par bras. À réserver aux nuits.

### Essai dédié : gpt-oss-20b sans borne de réflexion (16/11, 17 h 21 → 18 h 34)

| Réglage | Score | c1 | c2 | c3 | c4 | c5 | c6 | c7 | Durée |
|---|---|---|---|---|---|---|---|---|---|
| budget de 3 072 jetons (passe 2) | 3/14 | 0/2 | 0/2 | 0/2 | 0/2 | 0/2 | 2/2 | 1/2 | 5 037 s |
| sans borne | 3/14 | 0/2 | 0/2 | 0/2 | 1/2 | 0/2 | 1/2 | 1/2 | 4 365 s |

Même score : l'hypothèse « le budget gêne gpt-oss-20b » n'est pas confirmée. **Décision : un
seul réglage, 3 072 jetons pour tous les modèles** ; le sujet est clos pour la V0.1 (directive
V1.3). Trois essais sur quatorze sont tombés sur une erreur du serveur (« output that does not
match the expected peg-native format ») : sortie du modèle que llama-server ne sait pas
analyser, non rattrapée par la boucle — reportée dans ROADMAP.md. Cet essai a tourné avec le
code d'avant ADR-042.

Conséquence sur le routage : les scores `agent` enregistrés sont 0,935 / 0,913 / 0,891 ;
le routeur prend donc Qwen3.6 en « qualité » et gpt-oss-20b en « vitesse » (écart < 0,1).

## 3. Service et bout en bout (services systemd, Vulkan)

- Les deux modèles de conversation et le modèle d'embedding chargés ensemble :
  34,1 Gio de VRAM utilisés sur 96.
- Mission n°1 (CPU, un seul modèle) : réussie, relecture non indépendante.
- Mission n°2 (GPU) : travail correct mais verdict `needs_review` — le relecteur
  indépendant ne voyait que le compte rendu. Défaut corrigé (preuves + accès en lecture).
- Passerelle : `fygo-fast` et `fygo-auto` répondent via gpt-oss-20b (catégories
  `reasoning` et `code` reconnues) ; requête sans clé refusée (401).
- Missions n°4 et n°5 (objectif du propriétaire : segmentation de clients) : échecs, causes dans les ADR-029 et 031.
- Mission n°6 (même objectif, après correctifs) : réussie en 512 s, 36 appels de modèle, 29 appels d'outils ; livrable rejoué à la main.
- Mission n°7 (recherche web + développement, 16/11) : réussie en ≈ 2 min ; chercheur gpt-oss-20b (4 recherches, 3 pages lues, contexte monté à 12 600 jetons), développeur Qwen3.6, relecteur gpt-oss-20b. Livrable rejoué à la main : `speculatif.py` affiche OK ; options `--spec-draft-*` conformes à notre llama-server, `--fa` douteuse (non relevée par le relecteur).
- Mission n°9 (16/11, première mission sur dépôt Git, ADR-038) : 11 min 28 s ; plan en 4 étapes (2 de lecture par gpt-oss-20b, 2 de développement par Qwen3.6 : 31 appels de modèle, 6 `fs_edit`, 6 `tests_run`) ; 43 tests verts ; correctif de 513 lignes. Vérification cachée indépendante : une exigence sur une quinzaine manquée (format de `liste`), non détectée par le relecteur. Le planificateur a fait 11 recherches en mémoire pour un seul plan (gaspillage à corriger).
- Mission n°11 (16/11, document ingéré + Web) : 5 min 29 s, une reprise ; 3 recherches en mémoire, 3 recherches Web, 3 pages lues ; réponses exactes avec citation du morceau ; recoupement Web faible (source circulaire).
- Mission n°10 (16/11, `evolve develop`) : 5 min ; correctif de 12 lignes correct, tests verts ; relecteurs sans verdict (défaut corrigé ensuite).
- Mission n°3 (GPU, après correction) : réussie en 1 min 47 s, relue par Qwen3.6-35B
  (indépendant de l'auteur gpt-oss-20b), fichier vérifié par le relecteur lui-même.

## 4. Non mesuré

Consommation électrique ; débit en requêtes parallèles ;
décodage spéculatif et variantes MTP ; temps de chargement à froid par backend.

## V0.2 — RAG : recherche et réponses avec ou sans bases de connaissances (2026-11-16) [T]

Corpus public de démonstration : trois bases, 127 documents, 6 273 extraits (construction complète en 136 s,
embeddings compris). 31 questions (`evals/rag_demo.json`), dont 3 sans réponse dans le corpus.
Reproduire : `scripts/kb-demo-fetch.sh`, `scripts/kb-demo-build.py`, `python3 evals/rag_eval.py`.

| Recherche (28 questions avec réponse) | Bon document au 1er rang | Dans les 5 premiers | Médiane |
|---|---|---|---|
| Lexicale (BM25) | 0,857 | 0,929 | 0,7 ms |
| Sémantique (embeddings) | 1,0 | 1,0 | 65 ms |
| Hybride (RRF) | 0,929 | 1,0 | 64 ms |
| Hybride + reclassement | 0,964 | 1,0 | 732 ms |

| Réponses (gpt-oss-20b) | Sans RAG | Avec RAG |
|---|---|---|
| Exactes (28 questions) | 12 | 26 (25 comptées par le script ; un faux négatif du contrôle, corrigé depuis) |
| Abstention sur les 3 questions hors corpus | 3/3 | 3/3 |
| Citations invalides | — | 0 |
| Durée médiane | 4,3 s | 3,4 s |

Lecture : le gain de fidélité est net (12 → 26). La métrique de recherche, au niveau du document, est trop facile
pour départager les modes (le sémantique seul la sature) ; il faudrait une métrique au niveau de l'extrait.
Une seule passe, un seul modèle.

## V0.2 — sqlite-vec contre balayage Python (2026-11-16) [T]

6 273 vecteurs de dimension 1 024, 40 voisins : sqlite-vec 0.1.9, 4,5 ms par requête ; balayage Python
(`math.sumprod`), 40,7 ms ; mêmes 40 premiers résultats. Décision : rester sur le balayage (ADR-044).

## V0.2 — Adaptation : un entraînement LoRA réel sur CPU (2026-11-16) [T]

But : prouver la chaîne complète (données → entraînement → conversion → service), pas produire un modèle utile.
Modèle de base : SmolLM2-360M-Instruct. Tâche : traduire une demande en français en commande `fygo`
(14 intentions, 392 commandes distinctes ; 900 exemples d'entraînement ; 49 exemples de test dont **aucune commande
n'apparaît à l'entraînement**). LoRA rang 16 sur les projections d'attention : 3,28 M de paramètres entraînés (0,9 %).

| | Modèle initial | Modèle adapté |
|---|---|---|
| Commande exacte, PyTorch (49 tests) | 0 / 49 | 46 / 49 (93,9 %) |
| Commande exacte, llama-server b12418 CPU, GGUF f16 + `--lora` | 0 / 49 | 46 / 49 |

Entraînement : 3 époques, 171 pas, 557 s sur CPU (16 fils, PyTorch 2.15 CPU, pic d'environ 8 Go de RAM), perte 3,14 → 0,002.
Adaptateur : 13 Mo (safetensors), 6,6 Mo (GGUF). Reproduire : `adapt/make_dataset.py`, `adapt/train_lora.py`,
scripts de conversion de llama.cpp, `adapt/eval_gguf.py`.
Lecture : tâche étroite et synthétique, donc un score élevé est attendu ; le résultat prouve que la chaîne fonctionne
sans CUDA, il ne dit rien de l'adaptation d'un grand modèle. **Non fait** : entraînement sur GPU (ROCm), QLoRA,
adaptation des modèles de conversation de 20 à 120 milliards de paramètres, service de l'adaptateur par `fygo-llm`.
L'adaptateur est inscrit au registre (`fygo adapters list`), désactivé.

## V0.2 — Missions multi-agents réelles (2026-11-16) [T]

| Mission | Plan | Durée | Verdict du relecteur indépendant |
|---|---|---|---|
| n°12 LoRA contre QLoRA | documentaliste ∥ chercheur (105 s en parallèle, deux modèles), vérificateur, expert, développeur | ≈ 15 min | **KO** deux fois : pas de renvois exacts ; état « à relire ». A révélé le défaut d'héritage du Guardian de mission (corrigé) |
| n°13 grand défi (inférence sur Strix Halo) | documentaliste ∥ chercheur (181 s), vérificateur, expert, développeur ; 8 recherches documentaires, 10 recherches web, 5 pages lues | 681 s, 51 appels de modèle | **KO** deux fois : chiffres locaux justes mais sans renvoi `[base · document #n/N]`, méthode en partie inventée ; état « à relire » |

Lecture : l'orchestration (rôles, parallélisme, bases, Web, relecture) fonctionne ; la **qualité du livrable final ne
suit pas** — le rédacteur ne recopie pas les renvois que le documentaliste lui fournit. Le relecteur indépendant a
détecté le défaut les deux fois, ce qui est son rôle. Livrables : `var/workspace/mission-12/` et `mission-13/rapport.md`.

## V0.2 — Orchestration hybride : démonstration **simulée** (2026-11-16) [S]

`fygo hybrid-demo` (faux fournisseur local, prix fictifs) : neuf appels sur les cinq modes. Distant refusé en
`local-only`, `offline`, et `local-first` à budget nul ; servi par le fournisseur simulé sur escalade (`local-first`),
pour le rôle expert (`hybrid`) et en `cloud-first` ; refusé sur un appel confidentiel ; bloqué au quatrième appel par le
plafond de requêtes, avec repli local. Coût fictif réglé 0,001125 € par appel contre 0,004587 € réservés.
Aucun service distant réel n'a été contacté.

## FYGO Creative — démonstrateur image et vidéo (2026-11-17) [T]

Moteur : stable-diffusion.cpp `master-1106-532d2c1`, binaire Vulkan officiel pour Ubuntu 26.04, lancé sous bwrap sans
réseau par `fygo creative generate`. GPU : Radeon 8060S (RADV). Une seule exécution par ligne ; chargement du modèle compris.

| Tâche | Modèle (poids) | Réglages | Durée | Résultat |
|---|---|---|---|---|
| Texte → image | Z-Image Turbo Q4_K + Qwen3-4B Q4_K_M + VAE FLUX (Apache-2.0) | 1024 × 1024, 8 pas | 34,5 s | image nette et conforme à la consigne (`var/creative/phare-1.png`), regardée |
| Texte → image, dans une mission | idem | 768 × 768, 8 pas | 19,4 s | mission n°17 : rôle créateur + rédaction d'une fiche de provenance ; relecteur indépendant OK ; empreinte vérifiée |
| Texte → vidéo | Wan 2.1 T2V 1.3B fp16 + umT5-XXL Q4_K_M | 480 × 320, 33 images, 20 pas | 102,4 s | vidéo WebM lisible (`var/creative/voilier-1.webm`), sujet conforme ; **qualité limitée** : presque pas de mouvement entre la première et la dernière image, stries horizontales sur l'eau |

Non mesuré : mémoire GPU pendant la génération (la lecture directe des compteurs du pilote a été refusée par le
contrôle d'autorisations ; avant le lancement, le dashboard indiquait 37 Gio de VRAM utilisés sur 96). Non essayé :
image → image, retouche, agrandissement, LoRA d'image, image → vidéo, ComfyUI, backend ROCm, modèles plus gros.

## V0.2 — Grand défi rejoué après correctifs (2026-11-17) [T]

Même objectif, une exécution par ligne ; la variance d'un plan à l'autre est forte, ces lignes ne sont pas une mesure statistique.

| Mission | Correctif en place | Renvois exacts `[base · document #n/N]` dans le rapport | Verdict du relecteur |
|---|---|---|---|
| n°13 | aucun | 0 | KO (pas de renvois, méthode en partie inventée) |
| n°16 | notes transmises par parts égales | 38, mais préfixe recopié de travers (`[doc · …]`) | KO (vérification indépendante jugée absente) |
| n°18 | + renvois rétablis après chaque étape, consignes du vérificateur | 12, préfixe exact, 0 `[doc · …]` | KO (quatre recommandations au lieu de trois, fichier nommé `report.md` ; le relecteur affirme aussi à tort que l'extrait #2/22 n'existe pas) |

Décision (directive V1.3, une mesure puis une décision) : les deux correctifs sont gardés — les renvois arrivent bien au
rédacteur — et l'itération s'arrête là. Le défaut restant est la tenue des consignes par le rédacteur et la fiabilité du
relecteur lui-même, pas la tuyauterie : sujet inscrit dans docs/NEXT_STEPS.md, à traiter avec une suite d'évaluation et non au coup par coup.

## FYGO Chat — interface conversationnelle sur le RAG existant (2026-11-17, 8 h 05 à 8 h 50) [T]

Open WebUI v0.13.3 (conteneur) → adaptateur `chat/adapter.py` → RAG du noyau, modèle gpt-oss-20b. Protocole et détail :
docs/CHAT.md, section 6 ; reproduction : `python3 -m chat.validate`. Troisième passage (code livré), 31 questions :

| Mesure | Interface | RAG du noyau |
|---|---|---|
| Réponses exactes (28 questions avec réponse) | 26 | 25 |
| Abstentions correctes (3 questions sans réponse) | 3 | 3 |
| Document attendu cité | 27 | 28 |
| Durée d'une réponse, médiane | 4,2 s (premier fragment : 3,7 s) | 3,9 s |

Liens de source fidèles à l'extrait en base : 47 sur 47. Sources venues d'une autre base que celle choisie : 0 (6 essais
croisés, 3 multi-bases). Conteneur : 350 Mo de RAM, 1,4 % d'un cœur au maximum ; adaptateur : 336 Mo ; mémoire GPU inchangée
(16,7 Go). Sur trois passages, l'interface obtient 25, 26, 26 et le noyau 27, 27, 25 : même niveau, variation du modèle.

### FYGO Chat sur le service en place, et vérification des autres fonctions (2026-11-17, 10 h 25 à 11 h 00) [T]

- Chat, passage 5 (code livré) : 27/28 exactes (noyau 28/28), 40/40 liens fidèles, 0 fuite entre bases, 3/3 modèles choisis
  servis et justes, relance correcte, 4,1 s médiane. Détail et défauts corrigés : docs/CHAT.md, section 6.
- Jeu `evals/rag_demo.json` corrigé : port par défaut de llama-server b12418 = 9931 (vérifié sur le binaire) ; « 2 × » accepté.
- RAG du noyau avec Qwen3.6 : réponse coupée au plafond de 1 200 jetons → plafond 4 096, réponse complète et citée.
- Skills : 21 cas sur 21 (7 skills à script ; 3 skills d'instructions sans cas de test).
- Pipelines : `confidentiel` (courriel et téléphone masqués avant le modèle, rétablis après), `reponse-sourcee`,
  `extraction-json` (JSON valide, 4 clés) — tous « validé », 2 à 4 s.
- MCP : serveur FYGO, 12 outils vérifiés par le client officiel ; client : `time` répond, `git` sert le dépôt autorisé et
  refuse deux autres chemins.
- Agents, mission n°19 (base python-docs + outil MCP `time` + écriture) : terminée, relecteur indépendant « OK », 18 appels
  de modèle. **Relecture humaine : deux défauts non vus par le relecteur** — un contresens (« fonctions pures comme time() ou
  random() » : l'extrait dit l'inverse) et un renvoi vers une page web au lieu d'un extrait de la base. Constat inchangé :
  un livrable multi-agents doit être relu par un humain.

## V0.7 — Contrôles des livrables, FYGO Assistant, routage expliqué (2026-11-17, 11 h 40 à 12 h 35) [T]

**Contrôles indépendants a posteriori** (`fygo mission --verify`, 12 missions passées) — ce que le relecteur seul laissait passer :

| Mission | Statut d'origine (relecteur) | Contrôles | Échec bloquant |
|---|---|---|---|
| 11 | done | conformes | — (renvois `[doc · attention.pdf …]` résolus dans la mémoire) |
| 13, 16, 18 | needs_review | échec | aucun renvoi de base / 8 renvois inexistants et 38 hors base / `report.md` au lieu de `rapport.md` |
| 14 | done | échec | 1 commit listé pour 3 demandés (le dépôt n'en a qu'un : consigne impossible, à trancher par un humain) |
| 19 | done | échec | renvoi Web au lieu d'un extrait ; contresens « fonctions pures comme time() » **CONTREDITE** par gpt-oss-20b |
| 21 | done (contrôles vides, défaut corrigé depuis) | échec | 1 phrase sur 2 non étayée par l'extrait cité |
| 6, 7, 9, 10, 12, 17 | — | aucun échec | (consignes sans livrable nommé : « non vérifiable ») |

Mission rejouée avec les contrôles (n°20, même consigne que la n°19) : `done`, livrable conforme (renvois réels et fournis,
3 phrases confrontées : 2 étayées, 1 non vérifiée faute de réponse du juge — plafond de 1 500 jetons relevé à 4 096 depuis).
Coût des contrôles : 12 appels du juge sur l'après-midi, 5 667 jetons d'entrée, 11 685 générés, 16,8 s en moyenne par phrase.

**FYGO Assistant sur le service** (`python3 -m chat.validate_assistant`, gpt-oss-20b) : 10/10 scénarios sur deux passages
consécutifs (9/10 avant précision de la consigne) ; 2 à 13 s par échange ; 100 appels du modèle sur l'après-midi
(199 867 jetons d'entrée, 14 406 générés, 2,4 s en moyenne). Mission lancée depuis le chat sur « oui » : n°21, 11 appels,
17 587 + 5 192 jetons. Mémoire : adaptateur 313 Mio (assistant compris), interface et supervision inchangées.

**Routage expliqué** (`fygo plan`, sans génération) : question llama-server → RAG sur `defi-inference`, `inference-locale`
(reranking 0,995) ; « Écris rapport.md… » → mission, qwen3.6-35b-a3b (qualité « agent » 0,93 mesurée) ; courriel avec
IBAN → pipeline `confidentiel`, distant interdit ; blague → conversation, gpt-oss-20b ; actualité Web → recherche.

## FYGO Chat : consignes de forme retirées de la requête de recherche (17/11, 15 h, `python3 -m chat.eval_form [--answers]`)

Toutes les bases, 28 questions à réponse connue de `evals/rag_demo.json`, telles quelles et suivies de 4 consignes de forme
(« Compare-les et cite précisément les sources utilisées. », « Réponds en français, sous forme de tableau, en citant tes
sources. », « Sois concis et indique les références exactes. », « Ne présente que les informations réellement accessibles, avec
les sources. ») : 140 recherches par mode.

| Mesure | Avant (requête = question) | Après (consignes retirées) |
|---|---|---|
| Document attendu parmi les 6 extraits | 140 / 140 | 140 / 140 |
| … au premier rang | 134 | 135 |
| Rang moins bon / meilleur | — | 3 (une seule question, le port de llama-server : le mot « sources » aidait par hasard) / 2 |
| Questions de référence modifiées par le nettoyage | — | 0 / 31 |
| Bout en bout, 16 variantes (4 questions × 4 consignes) : réponse exacte | 16 / 16 | 15 / 16 — l'échec rejoué 4 fois : 4 / 4 dans les deux modes (mêmes extraits) : variabilité du modèle |
| Bout en bout, question large du propriétaire (3 essais) : réponse sourcée | 0 / 3 (abstention) | 3 / 3 |

Décision : conservé (équivalent sur le jeu de référence, meilleur sur la question large). Désactivable :
`FYGO_CHAT_FORM_STRIP=0` dans l'environnement de l'adaptateur. Résultats : `var/form-strip-eval.json`.

## Images depuis FYGO Chat (17/11, 16 h, Open WebUI → adaptateur → Guardian → stable-diffusion.cpp Vulkan, z-image-turbo Q4_K, 8 pas)

| Image | Format | Durée de génération | Mémoire GPU libre avant |
|---|---|---|---|
| 1024 × 768 (essai préalable) | PNG | 25,9 s | 79,2 Gio |
| 1024 × 1024 | PNG | 34,1 s | — |
| 1216 × 832 | WebP | 33,1 s | — |
| 832 × 1216 | JPEG | 33,1 s | — |
| 1216 × 832 (capture Firefox) | PNG | 32,9 s | 58,3 Gio (modèles LLM chargés) |

Proposition par le modèle du chat : 2,9 à 4,4 s. Refus (mesure en cours, « non ») : < 1 s, rien sur le GPU.

## Choix automatique des bases (17/11, 17 h 10, `python3 -m chat.eval_autobase`)

28 questions à document connu (+ 3 sans réponse), recherche hybride + reclassement sur les 4 bases du chat.

| Mesure | Toutes les bases (actuel, conservé) | Restriction aux bases pertinentes (écartée) |
|---|---|---|
| Base du bon document en tête de pertinence | 27 / 28 | — |
| Questions avec ≥ 1 extrait du bon document transmis | **28 / 28** | 27 / 28 |
| Extraits du bon document parmi les 6 transmis (total) | 152 | 150 |
| Extraits hors des bases du document | 5 | 4 |

Recherche : 742 ms médiane (dont reclassement). Les 3 questions sans réponse : aucune base au-dessus de 0,3.

## FYGO s'explique lui-même (17/11, 18 h 40, `python3 -m chat.eval_fygo_docs`, par l'adaptateur)

12 questions d'administration (evals/fygo_docs.json) ; juste = commandes attendues + renvoi fygo-docs + bon document.
Assistant consigne seule : 10 / 12 ; avec documentation fournie d'office : 11 / 12 (renvois
12 / 12, témoins 2/2) ; FYGO RAG : 12 / 12. Base fygo-docs : 31 documents, 323 extraits, indexés en 6,5 s.

## FYGO s'explique lui-même — après correction de l'échec restant (17/11, 19 h 05)

Assistant (documentation fournie d'office) : 12 / 12 (était 11) ; consigne seule : 11 / 12 ; FYGO RAG :
11 / 12 (critère strict du document cité ; commandes 12 / 12, renvois 12 / 12) ; témoins 2/2.

## V0.8 lots A et B par Open WebUI (17/11, 21 h 45, compte de test, `python3 -m chat.validate_v08`)

Administration 12 / 12 assistant, 12 / 12 RAG ; question exacte 2 / 2 (liens fidèles 9 / 9) ; choix des bases 5 / 5 ;
non-régression : RAG 28 / 28 bon document, 40 / 40 liens, isolation 0 fuite ; images 7 / 7 ; assistant 10 / 10 ; skills 25 / 25.

## 2026-11-17, 22 h 39 et 22 h 53 — banc de référence Intelligence & Optimization (`fygo intel bench`, lot D)

Mesure locale, serveur `fygo-llm` en service (llama.cpp b12418 Vulkan, profil gpu), température 0, aucune autre charge
(occupation vérifiée vide). Conditions et résultats bruts : `var/intel.db`, table `benches` (n° 1 et 2), page Bancs.
Génération : 2 consignes (courte, ~250 mots) × répétitions ; qualité : 5 questions vérifiables de evals/core.json ;
RAG : 3 premières questions de evals/rag_demo.json sur la base ia-recherche (réponse attendue **et** renvois valides).

| Modèle | Répét. | Génération t/s (médiane) | Lecture t/s | 1er jeton s | Variation | Qualité | RAG | GPU pic Gio | Durée |
|---|---|---|---|---|---|---|---|---|---|
| gpt-oss-20b (MXFP4) | 2 | 75,12 | 230,2 | 0,14 | 0,4 % | 5/5 | 2/3 | 17,95 | 60 s |
| qwen3.6-35b-a3b (UD-Q4_K_M) | 3 | 61,48 | 267,2 | 0,15 | 0,2 % | 5/5 | 3/3 | 39,59 | 232 s |

Lecture : gpt-oss-20b est 22 % plus rapide en génération ; qwen3.6 fait mieux en fidélité RAG sur cet échantillon (3
questions : **indicatif**, pas une évaluation). Stabilité excellente (variation < 0,5 %). Le pic GPU inclut les autres
modèles chargés par le routeur (embeddings, reclassement), pas le seul modèle mesuré.

## Banc « complet » et protocole de comparaison (18/11/2026, mesure locale)

Profil complet (fygo/intel/bench.py) : 3 consignes (courte, longue, long contexte ≈ 3 000 jetons avec aiguille) × 5,
33 questions de qualité (core + hard ; code exécuté isolé, JSON, outils, regex), 43 questions RAG (ia-recherche 31 dont
3 sans réponse — abstention attendue —, fygo-docs 12), température 0. Médianes ; intervalles de confiance à 95 % dans
`var/intel.db` (table benches, champ `results.stats`).

| Banc | Cadre | Génération t/s (CV) | 1er jeton s | Long contexte, lecture t/s | Aiguille | Qualité | RAG fidélité | Abstention | Document retrouvé | GPU pic |
|---|---|---|---|---|---|---|---|---|---|---|
| n° 3 | production 8080, b12418 | 75,2 (1,6 %) | 0,12 | 127,7 | 5/5 | 31/33 | 31/40 ¹ | — ¹ | 33/40 | 18,2 Gio |
| n° 4 | instance d'essai 8085, b12418 | 74,8 (1,4 %) | 0,118 | 127,8 | 5/5 | 33/33 | 33/43 | 3/3 | 33/40 | 33,9 Gio ² |
| n° 5 | instance d'essai 8085, **b12430** | 75,2 (1,9 %) | 0,114 | 129,0 | 5/5 | 33/33 | 30/43 | 3/3 | 33/40 | 33,9 Gio ² |

¹ banc n° 3 : les 3 questions d'abstention faisaient échouer le banc (défaut corrigé ensuite). ² deux serveurs chargés
(production au repos + instance d'essai).

**Verdicts (`fygo intel compare`)**
- **b12418 → b12430** (n° 4 → 5) : **pas de différence mesurable** sur toutes les mesures (génération +0,5 %, lecture du
  prompt +3,7 % et premier jeton −3,4 %, intervalles qui se recouvrent) ; qualité 33 = 33 ; RAG +1 / −4, p = 0,375.
  Même conclusion que la mesure du 16/11 par llama-bench : aucune raison de basculer.
- **A/A, même binaire** (n° 3 → 4) : aucune différence de débit, mais **+2 questions de qualité** et RAG +1 / −2.
  Les réponses varient donc d'un passage à l'autre même à température 0 (calcul GPU non déterministe, modèle à
  raisonnement). La première règle (« plus d'une question d'écart ») annonçait un faux gain en A/A et une fausse perte
  RAG pour b12430 : elle a été remplacée par un **test exact de McNemar** (p < 0,05), qui demande au moins 6 questions
  discordantes dans le même sens.
- ~~Point faible mesuré : sur 7 des 40 questions RAG, le document attendu n'est pas retrouvé ; c'est la recherche qui est
  à améliorer.~~ **Conclusion erronée, corrigée le 18/11.** Analyse question par question : ces 7 questions de
  `evals/rag_demo.json` ont leur document attendu dans `python-docs` ou `inference-locale`, alors que le banc forçait la
  base `ia-recherche` — le document ne *pouvait* pas être retrouvé. Erreur de conception du banc, pas défaut de la
  recherche. Corrigé dans `fygo/intel/bench.py` : rag_demo passe désormais par le choix automatique des bases, comme le
  chat (les bancs n° 3 à 5 ne sont donc plus appariés sur ces questions). La recherche elle-même est mesurée à part,
  section « Stratégies de récupération ».

## Stratégies de récupération RAG (18/11, jeux figés, production inchangée)

Jeux : v1 (40 questions écrites à la main, sha f139690a9de4) et v2 (120 questions générées, 24 par base sur 5 bases,
26 annotées « non autonomes » **avant** mesure, sha ab09ed121012). Recherche seule (`evals/retrieval_compare.py`),
2 passages par stratégie, choix automatique des bases (« auto ») ou bases attendues nommées (« base »). Comparaison
appariée à la production par test exact de McNemar, globale et par base. Rapports : var/reports/retrieval-v2-2026-11-18.json,
retrieval-v1b-2026-11-18.json.

| Stratégie (auto) | v1 recall@1 | v1 recall@6 | v1 MRR | v2 recall@1 | v2 recall@6 | v2 MRR | v2 recall@6 autonomes | Latence médiane / p95 |
|---|---|---|---|---|---|---|---|---|
| **production** (hybride, reclassement des 24 premiers) | 0,875 | 0,975 | 0,929 | **0,700** | **0,808** | **0,748** | **0,851** | 710 / 888 ms |
| sémantique seule | 0,975 | 1,000 | 0,988 | 0,442 | 0,625 | 0,521 | 0,702 | 75 / 80 ms |
| hybride sans reclassement | 0,875 | 0,975 | 0,929 | 0,458 | 0,625 | 0,526 | 0,660 | 74 / 77 ms |
| hybride, sémantique ×2 | 0,900 | 1,000 | 0,944 | 0,600 | 0,692 | 0,641 | 0,766 | 696 / 896 ms |
| reclassement des 12 premiers | 0,875 | 1,000 | 0,929 | 0,642 | 0,725 | 0,677 | 0,766 | 400 / 511 ms |
| lexicale seule | 0,600 | 0,875 | 0,707 | 0,375 | 0,542 | 0,445 | 0,574 | 2 / 3 ms |

- **v1 : aucune différence significative** (sémantique 35→39 au rang 1, p = 0,125). La production reproduit exactement la
  mesure du matin (0,875 / 0,975 / 0,929) ; classements identiques d'un passage à l'autre.
- **v2 : la production l'emporte significativement sur toutes les variantes** (recall@6 97/120 contre 65 à 87, p ≤ 0,002) ;
  aucune base où une variante fait mieux. Le reclassement apporte +22 questions sur 120 au rang 6 par rapport à
  l'hybride seul : l'impression tirée de v1 (« le reclassement rétrograde les bons documents ») ne tenait qu'à 40
  questions faciles.
- **Décision : aucun changement de la production.** Le jeu v1 seul aurait conduit à une mauvaise décision.
- Limite principale mesurée : **le choix automatique des bases** coûte 7,5 points de recall@6 (0,808 contre 0,883 avec la
  bonne base nommée ; 0,851 contre 0,926 sur les questions autonomes) — piste d'amélioration suivante.
- Mémoire : processus de mesure ≈ 350 Mio ; la mémoire GPU relevée est celle de tout le système (modèles chargés par
  ailleurs), elle ne distingue pas les stratégies : le reclassement réutilise le modèle déjà chargé.

## Sélection automatique des bases RAG (18/11, après-midi, production inchangée)

Cause des mauvais aiguillages (diagnostic des 9 questions trouvées avec la base nommée mais perdues en « auto », jeu v2) :
en « auto », toutes les bases partagent un même pool de 40 candidats lexicaux + 40 sémantiques ; 8 fois sur 9 le bon
document n'entre dans **aucun** des deux pools, évincé par `fygo-docs` (seule base en français, 41 des 46 extraits intrus
du top 6) ; 1 fois il est au rang 42 de la fusion, hors fenêtre de reclassement. Note : la réindexation de fygo-docs
(+5 documents français, matin du 18/11) fait passer la production de 0,808 à 0,792 en recall@6 sur v2 : même mécanisme.

Méthodes (`evals/base_selection.py`), composées sans toucher fygo/ ; 2 passages, McNemar apparié.
Rapports : var/reports/base-selection-v2-2026-11-18.json, base-selection-v1-2026-11-18.json.

| Méthode | v2 bonnes bases (top 6) | v2 recall@6 | v2 gagnées/perdues (p) | v2 MRR | v2 autonomes / ambiguës r@6 | v1 recall@6 | Latence médiane |
|---|---|---|---|---|---|---|---|
| **production** | 0,744 | **0,792** | — | 0,746 | 0,851 / 0,577 | **1,000** | 699 ms |
| quota-5 par base | 0,703 | 0,800 | +5/−4 (1,0) | 0,747 | 0,830 / 0,692 | 0,975 | 763 ms |
| quota-8 par base | 0,761 | 0,808 | +5/−3 (0,73) | 0,756 | 0,840 / 0,692 | 0,975 | 1 143 ms |
| RRF par base | 0,682 | 0,792 | +5/−5 (1,0) | 0,734 | 0,819 / 0,692 | 0,975 | 742 ms |
| routage 1 base | 0,908 | 0,833 | +9/−4 (0,27) | 0,781 | 0,862 / 0,731 | 0,950 | 1 302 ms |
| routage 2 bases | 0,831 | 0,817 | +4/−1 (0,38) | 0,766 | 0,862 / 0,654 | 0,975 | 1 339 ms |
| oracle (bases nommées) | 1,000 | 0,883 | +11/−0 (**0,001**) | 0,817 | 0,926 / 0,731 | 1,000 | 653 ms |

- **Décision : aucun changement.** Aucune méthode automatique n'atteint un gain significatif ; toutes perdent au moins une
  question sur v1 (routage 1 base : −2 sur defi-inference sur v1 **et** v2) et coûtent jusqu'à +650 ms.
- La marge existe (oracle +11/−0, p = 0,001) : elle vient surtout des questions ambiguës (0,577 → 0,731).
- Qualité des réponses de bout en bout (`evals/rag_answer_compare.py`) **non lancée** : aucune méthode n'a passé l'étape
  de récupération ; la lancer n'aurait pas pu justifier une adoption.
- Pistes non mesurées : préfixe d'instruction de requête adapté au français/anglais ; pool plus large (80) en « auto » ;
  sélection des bases par le routeur du chat (l'utilisateur nomme la base via `@base`, déjà disponible).

## Taille du pool de candidats en choix automatique (18/11, après-midi, production inchangée)

Protocole identique au précédent (`evals/base_selection.py`, 2 passages, McNemar apparié, mêmes jeux figés v1 f139690a9de4
et v2 ab09ed121012, même corpus). Production = 40 candidats lexicaux + 40 sémantiques, reclassement des 24 premiers.
Occupation des pools : `evals/pool_balance.py`. Rapports : var/reports/pool-size-{v1,v2}-2026-11-18.json,
pool-balance-{v1,v2}-2026-11-18.json.

| Configuration | v2 recall@1 | v2 recall@6 | v2 gagnées/perdues @6 (p) | v2 MRR | v2 porteur@6 | v2 autonomes / ambiguës @6 | v1 recall@6 | Latence médiane / p95 (v2) |
|---|---|---|---|---|---|---|---|---|
| 24 candidats | 0,708 | 0,800 | +1/−0 (1,0) | 0,750 | 0,692 | 0,851 / 0,615 | 1,000 | 711 / 884 ms |
| **40 (production)** | 0,708 | **0,792** | — | 0,746 | 0,708 | 0,851 / 0,577 | **1,000** | 719 / 900 ms |
| 60 candidats | 0,700 | 0,775 | +0/−2 (0,5) | 0,731 | 0,683 | 0,830 / 0,577 | 1,000 | 698 / 880 ms |
| 80 candidats | 0,683 | 0,758 | +0/−4 (0,13) | 0,717 | 0,692 | 0,809 / 0,577 | 1,000 | 716 / 934 ms |
| 80, reclassement des 40 premiers | 0,708 | 0,808 | +2/−0 (0,5) | 0,750 | 0,733 | 0,851 / 0,654 | 0,975 (−1, defi-inference) | 1 140 / 1 378 ms |
| production sans fygo-docs | — | — | hors questions fygo-docs : 74→77 (v2), 28→28 (v1) | — | — | — | — | 699 / 981 ms |

Document attendu présent dans le pool (v2, union lexical + sémantique) : 82,5 % (24) · 85,0 % (40) · 86,7 % (60) · 87,5 % (80) ;
v1 : 100 % dès 24. Par base (v2, 40) : fygo-docs 100 %, defi-inference 92 %, python-docs 83 %, ia-recherche 75 %, inference-locale 75 %.
Part de fygo-docs dans les pools v2 : ≈ 50 % (lexical) et ≈ 47 % (sémantique) à toutes les tailles, pour 5 % des extraits (422 / 7 774).

- **Élargir le pool n'améliore rien** : à fenêtre de reclassement fixe (24), 60 et 80 perdent 2 et 4 questions sur v2 (non
  significatif, aucune gagnée) — les candidats ajoutés évincent les bons de la fenêtre de reclassement. Seul l'élargissement
  conjoint de la fenêtre (80 / 40) gagne 2 questions sur v2 (p = 0,5), mais perd 1 question sur v1 et coûte +420 ms.
- **Le déséquilibre fygo-docs est réel mais secondaire** : fygo-docs occupe la moitié des pools ; la retirer complètement ne
  récupère que 3 des 96 questions des autres bases (74→77), alors qu'une sélection parfaite des bases en récupère 11.
  L'essentiel des pertes vient de la recherche elle-même sur ia-recherche et inference-locale (bon document absent du pool
  pour 25 % des questions, même à 80) : questions françaises sur documents anglais et concurrence entre bases anglaises.
- **Décision : aucun changement** (pool 40, fenêtre 24). Aucune configuration n'a de gain significatif ; la seule qui gagne
  sur v2 régresse sur v1.

## Requête doublée en anglais (18/11, 14 h 20, production inchangée)

Hypothèse issue de l'étude du pool : les pertes viennent de la recherche translinguistique (questions françaises, documents
anglais). Méthodes ajoutées à `evals/base_selection.py`. Le protocole est identique aux études précédentes : jeux figés v1
(sha f139690a9de4) et v2 (ab09ed121012), deux passages et McNemar apparié par base.

- **Traduction** : produite par gpt-oss-20b local, à température 0. Elle est figée dans `evals/rag_traductions_en.json`
  (160 questions, dont 8 déjà en anglais et rendues inchangées). Elle prend 1,6 s en médiane et 2,7 s au p95, **hors** des
  latences du tableau.
- **Méthodes** :
  - `en-seule` : la recherche de production sur la question traduite.
  - `double-fr` : les classements de production (sans reclassement) de la question et de sa traduction sont fusionnés par
    RRF. Les 24 premiers sont reclassés avec la question d'origine.
  - `double-en` : la même chose, avec un reclassement sur la traduction.
- **Rapports** : var/reports/query-en-{v1,v2}-2026-11-18.json (et .log).

| Méthode | v2 recall@1 | v2 recall@6 | v2 gagnées/perdues @6 (p) | v2 MRR | v2 porteur@6 | v2 autonomes / ambiguës @6 | v1 recall@6 (r@1) | Latence médiane / p95 (v2) |
|---|---|---|---|---|---|---|---|---|
| **production** | 0,708 | **0,792** (95) | — | 0,746 | 0,708 | 0,851 / 0,577 | 1,000 (0,875) | 723 / 923 ms |
| en-seule | 0,758 | 0,892 (107) | +15/−3 (**0,008**) | 0,812 | 0,808 | 0,936 / 0,731 | 1,000 (0,900) | 677 / 923 ms + traduction |
| **double-fr** | 0,767 | 0,883 (106) | +12/−1 (**0,003**) | 0,815 | 0,808 | 0,926 / 0,731 | 1,000 (0,875) | 784 / 1 014 ms + traduction |
| double-en | 0,775 | 0,883 (106) | +12/−1 (**0,003**) | 0,825 | 0,808 | 0,926 / 0,731 | 1,000 (0,850) | 773 / 1 000 ms + traduction |
| *rappel : oracle (bases parfaites)* | | *0,883 (106)* | *+11/−0 (0,001)* | | | | | |

Par base sur v2 (recall@6, production → double-fr) :

| Base | Production | double-fr |
|---|---|---|
| defi-inference | 21 | 23 |
| ia-recherche | 17 | 21 |
| inference-locale | 17 | 21 |
| python-docs | 19 | 21 |
| fygo-docs | 21 | 20 (−1) |

- **Premier gain significatif de la série.** La requête doublée gagne 11 questions sur v2 (p = 0,003), autant que
  l'oracle, et ne perd rien sur v1. Sur les seules questions autonomes, le gain est aussi significatif (+8/−1,
  p = 0,039). Le gain se répartit sur les quatre bases anglaises, ce qui confirme le diagnostic translinguistique.
- `en-seule` gagne un peu plus (+12 net), mais perd 3 questions fygo-docs, dont la base est en français. La fusion
  limite ce coût à une seule perte (fygo-docs-19, « Où est stockée la clé d'API locale… »).
- Reclasser avec la question d'origine ou avec la traduction donne le même recall@6. `double-fr` est préférée :
  - elle garde le reclasseur sur les mots de l'utilisateur ;
  - elle est stable sur v1 (r@1 0,875, contre 0,850 pour `double-en`).
- **Coûts et limites** :
  - **Latence** : +60 ms pour la seconde recherche, plus la traduction (1,6 s en médiane). La recherche coûte donc
    environ 3 fois plus. Le modèle de traduction doit aussi être chargé, et il est en concurrence avec la génération de
    la réponse.
  - **Reproductibilité** : une seconde traduction de 20 questions donne 19 textes identiques, la 20e ne différant que
    par la formulation. Le gain mesuré repose sur une traduction figée.
  - **Non mesuré** : la qualité des réponses finales avec citations.
  - v2 a servi au diagnostic, mais v1, resté indépendant, ne régresse pas.
- **Décision : aucun changement en production sans accord du propriétaire.** `double-fr` est le candidat recommandé.
  Avant adoption, trois points restent à faire :
  1. Réduire le coût de traduction : ne traduire que les questions détectées comme françaises, garder un cache, ou
     utiliser un modèle plus petit.
  2. Mesurer la qualité des réponses finales.
  3. Prévoir un repli sans traduction si le modèle est occupé.

## Requête bilingue : composant expérimental, réponses finales, résilience (18/11, 14 h 50 → 16 h 40, production inchangée)

Suite validée par le propriétaire. Composant **expérimental**, non branché sur la production : `evals/bilingual.py`.

- **Détection de langue** sans dépendance : mots outils, élisions, accents ; en cas de doute, la question est traitée
  comme française.
- **Cache SQLite persistant**, dont la clé est formée de la version du prompt, du modèle, de l'effort et de la question
  normalisée.
- **Traduction** par gpt-oss-20b en effort de raisonnement « low », avec un délai maximal.
- **Repli automatique** sur la recherche de production en cas d'erreur, de délai dépassé ou de modèle absent.

Mode « double » : la question et sa traduction sont fusionnées par RRF, puis reclassées sur la question d'origine. Mode
« en » : la recherche porte sur la seule traduction. Bancs utilisés : `evals/base_selection.py` (méthodes `bilingue`,
`bilingue-en`), `evals/bilingual_answers.py`, `evals/bilingual_resilience.py`. Rapports dans var/reports/ :
bilingue-{v1,v1-bis,v2}, bilingue-reponses et bilingue-resilience, tous datés du 2026-11-18.

### Détection de langue (testé)

- **160 questions des jeux** : 160 sur 160 correctes (152 en français, 8 en anglais).
- **35 cas difficiles étiquetés à la main** (`evals/lang_cases.json`) : 28 sur 35.
  - Aucune question française n'est prise pour de l'anglais, ce qui serait l'erreur coûteuse (gain perdu).
  - Les 7 erreurs sont des requêtes anglaises en mots-clés, sans mot outil, prises pour du français. Leur seul coût est
    une traduction inutile (≈ 0,7 s, une seule fois grâce au cache) : si la traduction rend la question à l'identique,
    la recherche est celle de production.

### Récupération (v1 et v2 figés, deux passages, McNemar)

| Méthode | v2 recall@6 (gagnées/perdues, p) | v2 recall@1 | v2 MRR | v2 fygo-docs @6 / @1 | v1 recall@6 | Latence v2 : cache vide / plein |
|---|---|---|---|---|---|---|
| production | 0,792 (95) | 0,700 (84) | 0,740 | 21 / 18 | 40/40 | 728 / 721 ms |
| double, traduction figée (effort par défaut) | 0,883 (+12/−1, **0,003**) | 0,767 (92 ; +10/−2) | 0,815 | 20 / 18 | 40/40 | — / 783 ms |
| **bilingue (double, traduction réelle « low »)** | 0,867 (+10/−1, **0,012**) | 0,767 (92 ; +10/−2) | 0,810 | 20 / 18 | 40/40 | 1 507 / 778 ms |
| anglais seul, traduction figée | 0,892 (+15/−3, **0,008**) | 0,750 (90 ; +16/−10) | 0,808 | 19 / **12** | 40/40 | — / 676 ms |
| bilingue-en (anglais seul, traduction réelle) | 0,892 (+14/−2, **0,004**) | 0,750 (90 ; +15/−9) | 0,812 | 20 / **14** | 40/40 | 678 ms (cache) |

- **Traduction « low » contre traduction figée.** La traduction « low » est 3 à 4 fois plus rapide (0,74 s en médiane,
  1,26 s au p95, 1,54 s au maximum sur 307 appels) et récupère 2 questions de moins. Les deux écarts viennent de la
  formulation (« timeout » traduit par « wait time », par exemple) : la différence n'est pas significative (p = 0,5).
  Une traduction réelle sur trois n'est pas mot pour mot celle du jeu figé (93/120 identiques).
- **Double requête contre anglais seul.**
  - Au rang 6, l'anglais seul récupère 1 à 3 questions de plus.
  - Au rang 1, il déclasse la base française : sur fygo-docs, 7 questions (5 en traduction réelle) perdent leur
    première place, contre 1 pour la double requête. Sur l'ensemble de v2, l'anglais seul gagne 15 premières places et
    en perd 9 ou 10, quand la double requête en gagne 10 et en perd 2.
  - Le document attendu glisse en 2e à 6e position. La réponse finale le cite encore le plus souvent, mais la recherche
    n'est plus stable sur les questions FYGO.
- **Questions FYGO.** La seule question fygo-docs perdue par la double requête (fygo-docs-19, « Où est stockée la clé
  d'API locale… ») remonte `fygo.toml`, qui contient lui aussi le chemin du fichier de clé.
- **Reproductibilité.**
  - Avec cache, la méthode est reproductible : v2 120/120, v1 40/40.
  - Un premier passage v1 à 14 h 50 a été ralenti (1,4 s au lieu de 0,7 s) et n'était reproductible que sur 24/40 pour
    la double requête. Il a été relancé à 15 h 14 : 40/40, latence normale. L'épisode est passager et n'est pas
    expliqué ; le rapport bilingue-v1-bis fait foi.

### Réponses finales et citations (163 questions : v1 40, v2 120, 3 sans réponse ; gpt-oss-20b, réglages du chat)

`knowledge.answer` est appelé tel quel, seule sa recherche est remplacée. L'ordre des stratégies tourne à chaque
question. La production est passée **deux fois** (A/A) pour mesurer le bruit de génération.

| Mesure (163 questions) | production | production bis (A/A) | **bilingue** | bilingue-en |
|---|---|---|---|---|
| réponse correcte (clés + renvois valides) | 73 | 80 | 81 | 85 |
| document attendu cité | 113 | 116 | 125 | 127 |
| citation porteuse (extrait cité du bon document, contenant la réponse) | 108 | 111 | 120 | 118 |
| document attendu dans les extraits | 135 | 135 | 145 | 147 |
| renvois absents ou invalides | 31 | 27 | 21 | 19 |
| abstentions correctes (questions sans réponse) | 3/3 | 3/3 | 3/3 | 3/3 |
| latence de bout en bout, médiane / p95 | 4,7 / 9,7 s | 4,8 / 10,1 s | 5,4 / 9,6 s | 5,2 / 10,4 s |

Comparaisons appariées sur v2, contre production puis contre production bis :

| Mesure (v2) | bilingue contre production | bilingue contre production bis | bilingue-en contre production | bilingue-en contre production bis | A/A |
|---|---|---|---|---|---|
| citation porteuse | +17/−4 (**0,007**) | +16/−5 (**0,027**) | +18/−8 (0,076) | +19/−11 (0,20) | +6/−4 (0,75) |
| document cité | +18/−4 (**0,004**) | +17/−6 (**0,035**) | +20/−6 (**0,009**) | +20/−9 (0,061) | +7/−4 (0,55) |
| réponse correcte | +11/−3 (0,057) | +9/−6 (0,61) | +16/−5 (**0,027**) | +12/−6 (0,24) | +8/−3 (0,23) |
| document dans les extraits | +11/−1 (**0,006**) | +11/−1 (**0,006**) | +14/−2 (**0,004**) | +14/−2 (**0,004**) | 0 |

- **Citations : gain démontré.** Sur v2, la bilingue cite plus souvent le bon document, et l'extrait cité prouve plus
  souvent la réponse. Le gain est significatif contre les deux passages de production, alors que le bruit A/A est
  faible sur ces mesures.
- **Réponse correcte stricte : gain non démontré.** L'écart va dans le même sens (+8 sur v2), mais il est du même ordre
  que le bruit A/A : deux passages identiques de la production diffèrent sur 15 questions. Le critère strict (clés
  exactes et renvois valides) est sévère : moins de la moitié des réponses de production le passent sur v2.
- **Aucune régression mesurée.**
  - Sur v1 : réponses correctes 35 (bilingue), contre 35 et 37 pour les deux passages de production ; aucune différence
    significative.
  - Abstentions : 3/3.
  - Les 4 questions perdues alors que la production les réussit deux fois ont toutes une **réponse juste mais sans renvoi
    valide**. C'est un défaut de génération, aussi fréquent dans les autres stratégies (4 ou 5 réponses justes sans
    renvoi chacune), et non un défaut de récupération.
- **Anglais seul.** Il gagne un peu plus de réponses strictes, mais moins de citations porteuses. Il déclasse aussi
  fygo-docs au rang 1 (voir plus haut).

### Résilience, latence à froid et à chaud, mémoire (`evals/bilingual_resilience.py`)

| Scénario | Ce qui se passe | Mesure |
|---|---|---|
| Modèle de traduction inconnu du routeur | repli (HTTP 400) | 10/10 replis, résultats **identiques** à la production 10/10, 715 ms |
| Serveur injoignable | repli immédiat | 10/10 replis, identiques 10/10, 726 ms |
| Modèle occupé (une longue génération concurrente ; 1 emplacement par modèle) | délai de 4 s dépassé → repli | 8/8 replis ; recherche 5,4 s en médiane, 5,9 s au maximum (**+4,6 s**) |
| À chaud, cache vide | traduction réelle | recherche 1 558 ms (dont traduction 767 ms) ; réponse de bout en bout 5,9 s |
| À chaud, cache plein | aucune traduction | recherche 786 ms (+110 ms contre 676 ms) ; réponse 5,3 s, contre 6,8 s pour la production* |
| À froid, la traduction attend le chargement | le chargement de gpt-oss-20b est simplement avancé | traduction 1,8 et 1,9 s, recherche 2,6 et 3,0 s ; réponse 6,6 et 8,0 s |
| À froid, repli sans traduction | le modèle se charge à la génération | recherche 0,8 et 0,7 s ; réponse 27,3 et 10,0 s |
| À froid, production | référence | réponse 7,5 et 6,7 s |

\* Sur 10 questions, la latence de bout en bout est dominée par la longueur de la réponse générée, qui varie :
seules les latences de recherche se comparent.

- **Mémoire et modèles chargés.**
  - La traduction utilise gpt-oss-20b, le modèle que le chat utilise déjà pour répondre. **Aucun modèle supplémentaire
    n'est chargé.**
  - VRAM : 16 570 Mio avant, 16 569 Mio à chaud, 16 565 Mio à la fin, inchangée.
  - Modèles chargés : embed, rerank et gpt-oss-20b, inchangés (models_max = 4).
  - Le cache pèse ≈ 200 octets par question (64 Kio pour 163 questions).
- **À froid.** Le rechargement de gpt-oss-20b depuis le cache disque prend ≈ 1 s. Après un redémarrage de la machine
  (fichier de 12 Go hors cache disque), il serait plus long : non mesuré.
- **Modèle occupé.** C'est le vrai point faible : la file d'attente du routeur (1 emplacement) fait payer tout le délai
  maximal avant le repli. Sur 307 appels, une traduction à chaud prend au plus 1,54 s. Un délai de **2 s** couvrirait
  donc tous les cas normaux et ramènerait la pénalité « occupé » à ≈ 2 s (estimé, non mesuré).

**Décision : rien n'est déployé.** Les résultats sont soumis au propriétaire (HANDOVER.md). Proposition, si elle est
acceptée : intégrer la recherche bilingue en option, désactivée par défaut, dans `knowledge.search`, avec :
- le mode double ;
- la détection de langue ;
- le cache dans var/ ;
- l'effort « low » ;
- un délai de 2 s ;
- le repli automatique.

Les mesures sur v1 et v2 seraient ensuite refaites avec l'option activée, avant toute activation par défaut.

## Requête bilingue intégrée en option désactivée (18/11, 17 h → 18 h 30, ADR-067)

Le code est dans `fygo/bilingual.py`, branché par `knowledge.search(..., bilingual=…)` ; l'exploitation est décrite dans
docs/RAG-BILINGUE.md. **Option désactivée dans fygo.toml ; aucun service redémarré.** Rapports dans var/reports/ :
integre-{v1,v2}, bilingue-integration, citations-diag et citations-diag-tout, tous datés du 2026-11-18.

### Non-régression et gain (v1, v2, deux passages, McNemar)

| | v1 recall@6 | v1 recall@1 / MRR | v2 recall@6 (gagnées/perdues, p) | v2 recall@1 / MRR | v2 porteur@6 | latence v2 : cache vide / plein (médiane, p95) |
|---|---|---|---|---|---|---|
| option désactivée (production) | 40/40 | 0,875 / 0,921 | 95/120 | 0,700 / 0,740 | 0,708 | 721 / 716 ms ; 901 / 897 ms |
| option activée | 40/40 | 0,900 / 0,942 | 105/120 (+11/−1, **p = 0,006**) | 0,767 / 0,813 | 0,792 | 1 536 / 778 ms ; 2 091 / 1 023 ms |

- **Option désactivée, classement inchangé.** Comparées aux rapports d'avant l'intégration, les listes top 10 sont
  identiques pour 120/120 questions sur v2 et 39/40 sur v1. La différence de v1 (rag_demo-13) ne touche que les rangs 7
  à 10, le top 6 est identique : c'est la variation déjà observée entre deux passages de production (118/120 sur v2).
  Le test unitaire, lui, compare les mêmes ids et les mêmes scores RRF.
- **Option activée.** Mêmes conclusions que le composant expérimental, avec le délai de 2 s : sur v2, +11/−1 ; par base,
  ia-recherche +4, inference-locale +3, defi-inference +2, python-docs +2, fygo-docs −1 (fygo-docs-19, déjà connue).

### Concurrence, modèle occupé, abandon, modèle déchargé (système réel)

| Essai | Résultat | Coût |
|---|---|---|
| Modèle occupé (génération concurrente) | 10/10 retours immédiats, motif « modèle occupé » | vérification ≤ 4 ms ; recherche 1 709 ms, contre 1 592 ms pour la production sous la même charge (GPU partagé) |
| 8 recherches françaises simultanées | 1 traduite, 7 retours immédiats (« traduction en cours »), aucune erreur, toutes avec résultats | médiane 4,4 s, max 5,8 s, contre 3,6 et 5,6 s pour 8 recherches de production simultanées : l'attente vient des modèles d'embedding et de reclassement (1 emplacement chacun), pas de la traduction |
| Première version, sans limite par processus | 7/8 attendaient le délai complet (2 s) avant le repli | corrigé : une traduction à la fois par processus |
| Abandon (délai forcé à 0,3 s) | emplacement libre 150 ms après dans 5 cas sur 5 ; requête suivante en 120 à 190 ms | la génération abandonnée ne continue pas |
| Modèle déchargé | 5/5 retours en 1 à 2 ms ; modèle toujours déchargé 3 s après | aucun chargement provoqué par la recherche |
| Journal | 32 événements (activation, résultat, motif, durée, empreinte, longueur) | aucun texte de question ni de traduction retrouvé |

Mesure préalable sur le serveur : quand une requête ordinaire (sans flux) est abandonnée, la génération s'arrête en
≈ 0,7 s ; en flux, elle s'arrête immédiatement. D'où le choix du flux.

Tests unitaires : `tests/test_bilingual.py` (15). Ils couvrent :
- l'option désactivée : rien ne change ;
- la configuration du dépôt, qui reste désactivée ;
- l'absence de traduction en anglais ;
- la détection de langue ;
- la double requête et le cache ;
- l'activation par configuration ;
- le délai de 2 s ;
- **l'arrêt de la génération abandonnée** ;
- la seconde traduction concurrente ;
- le modèle occupé ;
- le modèle déchargé, en veille ou en chargement ;
- le serveur injoignable et la traduction invalide ;
- le versionnement et l'invalidation du cache ;
- le journal sans contenu ;
- la concurrence.

### Réponses justes sans citation valide (diagnostic séparé)

- **Les 4 cas du banc précédent ne se reproduisent pas.** Chacun, regénéré 4 fois en production et 4 fois avec l'option
  activée, donne 32 réponses justes avec renvois valides sur 32.
- **Passage complet de production (160 questions) : 26 réponses sans renvoi valide.**
  - 22 sont des **abstentions** (« Les sources ne permettent pas de répondre »). C'est le défaut dominant et il est
    distinct : le modèle s'abstient alors que le document est souvent parmi les extraits.
  - 3 sont des réponses justes **sans aucun renvoi** : v1/fygo_docs-08, v2/python-docs-16, v2/defi-inference-09.
  - 1 cite un numéro hors de la liste (« [89] », repris de la bibliographie du document).
  - Aucune réponse n'utilise une forme de renvoi que l'analyse ne lirait pas (`[n, m]`, `(n)`, `[Extrait n]`, `[^n]`,
    `[n†…]`).
- **Cause.** Un oubli sporadique du modèle de réponse, qui génère à température 0,2. Ce n'est ni un défaut d'analyse des
  renvois, ni un effet de l'option bilingue : il se produit dans toutes les stratégies (4 ou 5 fois sur 160).
- **Non corrigé.** Ce serait un changement du comportement de production, hors du périmètre de l'option. Correctif
  proposé (HANDOVER.md) : quand une réponse n'est pas une abstention et n'a aucun renvoi valide, la regénérer une fois
  en rappelant la consigne de citation. Le coût serait une génération de plus dans ≈ 2 à 3 % des cas. Le faire valider,
  puis le mesurer sur v1 et v2 avec un A/A.

### Conditions d'activation proposées

1. **Décision du propriétaire.** Elle se traduit par `enabled = true` et le redémarrage de fygo-ui et
   fygo-chat-adapter (docs/RAG-BILINGUE.md).
2. **gpt-oss-20b reste le modèle de réponse du chat.** Sinon, il est rarement chargé, et l'option revient au mode
   classique presque à chaque fois : sans gain, mais sans dommage.
3. **Période d'observation d'une semaine** avec `fygo kb bilingual stats`. Seuils de retour arrière proposés :
   - part de repli > 30 % ;
   - traduction p95 > 1,8 s ;
   - plainte sur une réponse fygo-docs.
4. **À la fin de la période**, refaire les mesures avec l'option activée :
   - `evals/base_selection.py --jeu v1|v2 integre` ;
   - `evals/bilingual_answers.py`.
   L'activation est confirmée si v1 ne régresse pas et si le gain sur v2 reste significatif.
5. **Points restant ouverts.**
   - Chargement à froid après un redémarrage de la machine : non mesuré. Le modèle n'est de toute façon jamais chargé
     pour traduire.
   - La traduction varie selon la formulation : 1 traduction réelle sur 4 diffère du jeu figé, sans effet significatif
     mesuré.
   - Fausses abstentions : 22/160, chantier distinct.


## Corrections P1–P4 (expérimental, 18/11/2026 ; docs/CORRECTIONS-P1-P4.md)

Mesures avant / après, McNemar exact. Données dans `var/reports/p14-*-2026-11-18.json`. Verdicts relus dans
`evals/validation_verdicts.json` et `evals/audit_verdicts_exp.json`.

| Jeu | Assistant avant → après | RAG avant → après |
|---|---|---|
| Validation 35 (relu) : bonnes réponses | 13 → 23 (p = 0,006) | 27 → 29 (p = 0,63) |
| Validation : hallucinations | 6 → 2 | 0 → 1 |
| Audit 44 (relu) : bonnes réponses | 14 → 28 (p = 0,003) | 31 → 34 (p = 0,38) |
| v1 40 : renvoi porteur | 9 → 20 (p = 0,007) | 37 → 39 |
| v2 120 : renvoi porteur | 6 → 41 (p < 0,0001) | 76 → 78 |
| Sans réponse 48 : réponses produites | — | 5 → 4 |
| Agentique 10 | 10/10 → 10/10 | — |
| Latence médiane : validation | 10,4 s → 12,4 s | 4,7 s → 7,2 s |

## Nuit du 18 au 19/11 — corrections P1–P4 séparées, routage, missions, espace documentaire

**Jeu indépendant n° 2** (35 questions, relu à la main ; détail : docs/CORRECTIONS-P1-P4.md § 8,
`evals/validation2_verdicts.json`, `var/reports/nuit-final-validation2*.json`) :

| Condition | Bonnes | p (McNemar / prod) | Non conclues | Hallucinations | Médiane / p95 (s) |
|---|---|---|---|---|---|
| Assistant production | 9 | — | 11 | 3 | 9,8 / 29,4 |
| P1 | 11 | 0,77 | 0 | 2 | 8,6 / 20,8 |
| P2 | 15 | 0,11 | 4 | 3 | 7,8 / 18,6 |
| P1 + P2 | 14 | 0,23 | 0 | 4 | 7,4 / 23,0 |
| P1–P4 | 22 | **0,002** | 0 | 3 | 15,4 / 28,8 |
| RAG production | 26 | — | 0 | 1 | 5,9 / 9,1 |
| RAG P3–P4 | 27 | 1,0 | 0 | 2 | 7,2 / 19,5 |

**Routage** (`evals/route_run.py`, état simulé, qualités et latences réelles) : 17 / 17 scénarios (16 / 17 au premier
passage). **Missions** : 7 tests (dont 3 d'interruption brutale) ; démonstration réelle SIGKILL (missions 24 et 25,
`var/reports/nuit-demo-mission-kill.txt`) : A reprise sans rejouer l'étape 1 ; B suspendue puis rejouée une fois après
`--confirm`. **Espace documentaire** : analyse sous bwrap 0,02 s, réseau refusé (`var/reports/nuit-docspace-demo.txt`).

## Renvois non ambigus et ablation P1–P4 (19/11, hors production ; docs/CORRECTIONS-P1-P4.md § 9)

| Mesure | Production | P1–P4 sans libellés | P1–P4 + libellés |
|---|---|---|---|
| Jeu n° 3 (validation), bonnes / 35 | 10 | 22 | **32** (p = 0,006 contre sans libellés) |
| Jeu n° 3, latence médiane | 14,9 s | 26,3 s | 19,2 s |
| Jeu n° 2 (développement), bonnes / 35 | 7 | 22 | 29 |

Ablation (jeu n° 2) : sans P1 21, sans P2 23, sans P3 20, sans P4 23. Relecture manuelle :
evals/validation3_verdicts.json, evals/ablation2_verdicts.json ; test : evals/paired_any.py.
