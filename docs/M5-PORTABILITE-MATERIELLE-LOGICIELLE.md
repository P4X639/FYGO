# M5 — Portabilité matérielle et logicielle de FYGO OS (27/11/2026)

**Nature :** étude de faisabilité et d'architecture, **en lecture seule**. Pendant l'étude :
- rien n'a été installé, modifié ni activé ;
- aucun pilote, moteur, réglage BIOS, service ni configuration n'a été touché ;
- aucun banc, aucun sous-agent ;
- aucune recherche web : seules les données de FYGO et l'état de la machine ont servi.

**Légende de compatibilité :**
- **V** : vérifié sur cette machine (mesure ou essai réel) ;
- **D** : documenté dans les données de FYGO (docs, veille, inventaire) ;
- **T** : théorique, d'après la documentation générale des projets, **non revérifiée ici** ;
- **I** : inconnu.

Aucune performance n'est donnée pour du matériel non mesuré.

## 1. Machine actuelle (relevé du 27/11)

Le système est un Ubuntu 26.04.1 LTS, noyau 7.0.0-44, x86-64. Le processeur Ryzen AI Max+ 395 (GMKtec EVO-X3, documents
du projet) est couplé à un GPU AMD intégré (0x1002:0x1586) en mémoire unifiée : 96 Gio attribués au GPU par le BIOS, 31,2
Gio visibles comme RAM, 15,2 Gio de GTT.

Pile logicielle :
- Mesa 26.0.8 (RADV), libvulkan 1.4.341, Podman 5.7.0, Python 3.14.3 ;
- llama.cpp b12418 Vulkan en service ; les builds b12418 ROCm et b12430 Vulkan sont présents ;
- image de conteneur ROCm `kyuz0/amd-strix-halo-toolboxes:rocm-10.0` (6,1 Go) ;
- le compte appartient au groupe `render` (`/dev/kfd` et `/dev/dri` accessibles sans privilège).

Volumes : modèles 106 Gio (`~/models`), moteurs et environnements 5,7 Gio (`~/upstream`).

## 2. Cartographie des dépendances

| Domaine | Dépendance | Où | Nature |
|---|---|---|---|
| Langage | Python (3.14 en service ; version minimale **non établie**, I), **bibliothèque standard seule** pour `fygo/` et `chat/`. Exceptions isolées : `PIL` et `rapidocr` (`chat/ocr_rapid.py`), `docx`, `openpyxl`, `pptx` (`chat/livrable_gen.py`), lancés dans `venv-docling` ; `selenium` (`chat/screenshots.py`, outil de développement) | analyse `ast` | **indispensable**, très portable |
| Environnements | 4 environnements virtuels (`venv-docling` 229 paquets, `venv-tools` 168, `venv-lora` 108, `venv-mcp` 76), **sans fichier de verrouillage** | `~/upstream` | remplaçable, **non reproductible** (M5-R3) |
| Système | systemd utilisateur (23 unités, 7 minuteurs), `bwrap` (isolation de Guardian, des livrables et de l'OCR, qui exige les espaces de noms utilisateur non privilégiés), Podman sans racine avec réseau `pasta` | `deploy/`, `fygo/guardian.py`, `scripts/openwebui.sh` | Linux indispensable ; Podman remplaçable par Docker, sauf l'option `pasta` |
| Conteneurs | Open WebUI `v0.13.3-slim` (épinglée) ; SearXNG **`:latest`** (non épinglée) | `scripts/openwebui.sh:9`, `scripts/searxng.sh:7` | remplaçable ; épinglage incomplet (M5-R3) |
| Moteur d'inférence | llama.cpp en **mode routeur** : `--models-preset`, `--models-memory-margin`, `--sleep-idle-seconds`, `--reasoning-budget`, `--jinja` ; points d'accès `/v1/chat/completions`, `/v1/embeddings`, `/v1/rerank`, `GET /models` | `fygo/compute.py:79-102`, `fygo/llm.py:32-105`, `fygo/resources.py:163` | inférence **portable** (API OpenAI) ; cycle de vie **propre à llama.cpp** (M5-R7) |
| Accélération | Vulkan (production), ROCm (conteneur, mesuré), CPU (profil `cpu`, mesuré) ; choix **mesuré** par `fygo autotune` (`compute.choose`, latence d'un échange type) | `fygo/compute.py:107-272`, `[backends]` | remplaçable par conception |
| Surveillance matérielle | sysfs **amdgpu** (`mem_info_vram/gtt_*`, `gpu_busy_percent`, `power1_average`), hwmon **k10temp** (Tctl), **nvme**, fdinfo DRM (`drm-memory-vram/gtt`) | `fygo/surveillance/collector.py`, `fygo/resources.py:51-96`, `fygo/compute.py:126-293`, `evals/garde_thermique.py` | **spécifique AMD** (M5-R1) |
| Mémoire | hypothèse d'un seul GPU (`resources.gpu_memory` renvoie la **première** carte) ; marges calibrées pour 96 Gio (`memory_margin_mib = 16384`, `models_max = 4`) | `fygo/resources.py:51-61`, `fygo.toml [llm_server]` | **spécifique à la machine** (M5-R5, M5-R9) |
| Modèles | GGUF seulement (MXFP4, Q4_K_M, Q8_0) ; provenance dans `fygo.toml` (`source`) et `docs/INSTALLATIONS.md` (empreintes **tronquées**) | `[models.*]` | portable avec llama.cpp ; à reconvertir pour vLLM ou TensorRT-LLM |
| Verrou GPU | `flock` sur `~/experiments/.gpu-bench.lock`, un seul verrou global | bancs | portable ; mono-GPU |
| Chemins | unités en `%h` ; `fygo.toml` en `~` ; aucun chemin personnel dans `fygo/` et `chat/` (M1) ; chemin absolu dans `evals/fiab2_score.py:38` (M1-R3) | — | bon état |
| Ports | 8080, 8090, 8091, 8092, 8888 codés en dur dans 8 à 9 fichiers chacun (M1-R9) | — | à centraliser |

**Indispensable :** Linux, Python, systemd utilisateur (ou un équivalent), bwrap, un serveur compatible OpenAI.
**Remplaçable :** moteur (Vulkan, ROCm, CPU, CUDA), Podman ou Docker, modèles.
**Propre à cette machine :** sondes AMD, marges mémoire, nombre de fils, `ubatch`, mémoire unifiée.

## 3. Matrice de compatibilité par architecture

| Architecture | Compatible sans modification | Adaptations | Moteurs envisageables | Mémoire | Limites et risques | Effort |
|---|---|---|---|---|---|---|
| **Ryzen AI Max+ 395** (actuelle) | tout (**V**) | — | Vulkan (**V**, 76,6 t/s en génération pour le 20b), ROCm en conteneur (**V**, 73,1 t/s), CPU (**V**, 40,9 t/s) | 96 Gio GPU, réglage BIOS | — | — |
| Générations suivantes de Ryzen AI Max | cœur, chat, RAG (**T**) | vérifier les sondes amdgpu et k10temp ; relancer `fygo autotune` | Vulkan, ROCm (**T**) | selon le BIOS | pilote ou Mesa plus récents requis (**I**) | 0,5 j |
| **Radeon à VRAM dédiée** | cœur ; sondes amdgpu (**T**, même pilote) | marges et `models_max` à recalculer ; 120b non chargeable entièrement sous 64 Gio | Vulkan, ROCm (**T**) | 16 à 32 Gio typiquement : 20b **T** oui ; qwen3.6 Q4 (21 Gio + contexte) **T** juste ; 120b (60 Gio) : délestage partiel des experts vers le CPU (**T**) | mémoire « VRAM » contre « GTT » interprétée autrement qu'en mémoire unifiée (M5-R1) | 1 j |
| **NVIDIA RTX 3090 / 4090 / 5090** | cœur, chat, RAG via Vulkan (**T** : llama.cpp Vulkan fonctionne aussi sur NVIDIA) | sondes : `nvidia-smi` ou NVML à la place de sysfs amdgpu (M5-R1) ; mémoire par processus : pas de fdinfo DRM avec le pilote propriétaire (**T**) | llama.cpp CUDA (**T**, attendu meilleur que Vulkan sur NVIDIA, à mesurer), Vulkan (**T**), vLLM, SGLang, TensorRT-LLM (**T**) | 24 / 24 / 32 Gio : mêmes contraintes que ci-dessus | pilote propriétaire à installer par l'administrateur ; consommation électrique et thermique différentes (garde à recalibrer) | 1,5 à 2 j |
| **GPU externe OCuLink** | comme le GPU interne correspondant (**T**) | aucune, en principe | idem | idem | bande passante PCIe 4.0 x4 : chargements et délestage CPU plus lents (**T**) ; branchement à chaud non géré (**I**) | +0,5 j de mesures |
| **NVIDIA DGX Spark** (ARM64, Grace + GPU Blackwell, mémoire unifiée annoncée) | cœur Python (**T**) | ARM64 (ligne suivante) + CUDA ; sondes NVIDIA | llama.cpp CUDA aarch64, vLLM (**T**) | mémoire unifiée importante (**D** par la presse, **I** ici) | images de conteneur ARM64 à vérifier ; OCR (RapidOCR / torch) sur aarch64 (**I**) | 2 à 3 j |
| **NVIDIA « RTX Spark »** | **I** | — | — | — | **aucune donnée** dans la veille ni les documents de FYGO ; produit à identifier avant toute étude | — |
| **Plusieurs GPU** | un seul GPU utilisé (**V** par lecture du code) | répartition par modèle (un GPU par modèle) **ou** découpage d'un modèle (`--split-mode` de llama.cpp, **T**) ; sondes et admission par carte ; un verrou par GPU | llama.cpp, vLLM (parallélisme tensoriel, **T**) | somme des VRAM | `resources.gpu_memory` ne lit que la première carte (M5-R9) | 2 à 3 j |
| **ARM64** sans GPU dédié | cœur Python, SQLite, systemd (**T**) | builds llama.cpp ARM64 ; images Open WebUI et SearXNG ARM64 (**T**) ; roues ARM64 de RapidOCR, docling, openpyxl (**I** pour l'OCR) | llama.cpp CPU (NEON), Vulkan si GPU (**T**) | RAM | sondes hwmon différentes (M5-R1) ; garde thermique | 2 j |
| **CPU seul** | **V** : profil `cpu` mesuré (20b à 40,9 t/s, qwen3.6 à 27,4 t/s sur 16 fils) | désactiver les modèles trop lents ; plus de délais | llama.cpp CPU | qwen3.6 en CPU : environ 3 Gio en swap constaté | latence du mode approfondi et du 120b hors critères (**T**) | 0,5 j |

## 4. Moteurs d'inférence

| Moteur | État pour FYGO | Chat et outils | Embeddings | Rerank | Cycle de vie multi-modèles | Formats | Matériel |
|---|---|---|---|---|---|---|---|
| llama.cpp Vulkan | **V** (production) | V | V | V (`/v1/rerank`) | V (routeur, sommeil, éviction LRU) | GGUF | AMD, NVIDIA, Intel (T) |
| llama.cpp ROCm | **V** (banc en conteneur) ; non installé sur l'hôte | T (même binaire) | T | T | T | GGUF | AMD |
| llama.cpp CUDA | T | T | T | T | T | GGUF | NVIDIA |
| Lemonade SDK | D (veille : API compatible OpenAI et Ollama, image, audio) | T | T | I | I | GGUF, ONNX (T) | AMD (NPU et GPU, T) |
| Ollama | T | T (API OpenAI) | T | **I** (absence probable d'un point d'accès rerank) | T (chargement à la demande) | GGUF | multiple (T) |
| vLLM | T | T | T | T | **contraire au modèle actuel** : préallocation de la mémoire, un modèle par instance (T) | safetensors, AWQ, FP8 ; GGUF expérimental (T) | CUDA, ROCm (T) |
| SGLang | T | T | T | I | idem vLLM (T) | idem | CUDA, ROCm (T) |
| ONNX Runtime | D (piste OCR de la V0.24) | non pertinent comme serveur de chat | T | T | — | ONNX | CPU, GPU |
| TensorRT-LLM | T | T (`trtllm-serve`) | I | I | moteur compilé par GPU et par modèle (T) | moteur propre | NVIDIA seulement |

**Faut-il une nouvelle couche d'abstraction ?** **Non**, pas maintenant. L'architecture actuelle sépare déjà :
- **l'inférence, les embeddings, le rerank et les appels d'outils**, par `[endpoints.*]` (`base_url`, `remote`, `provider`)
  et le client unique `fygo/llm.py` (API OpenAI). Brain choisit un modèle, puis son point d'accès. Un second moteur
  compatible OpenAI s'ajoute **par configuration**, sans toucher aux composants métier. C'est déjà démontré par le
  fournisseur simulé `sim-cloud` (port 8095) ;
- **le choix du matériel**, par `[backends]` et `fygo autotune`, sur mesures.

Ce qui reste propre à llama.cpp, et qu'aucune couche commune ne résoudrait sans un second moteur réel à comparer :
- le cycle de vie (préréglages, sommeil, éviction, garder chaud) ;
- l'état des modèles (`GET /models`) ;
- `fygo/intel/candidate.py`, `llama-bench`, `--reasoning-budget` ;
- le format de `/rerank`.

Recommandation (M5-R7) : **écrire le contrat**, soit cinq fonctions (état des modèles, chargement, déchargement, mémoire,
version), et ne l'implémenter pour un second moteur qu'au moment d'un besoin réel. Sorties structurées : le
`json_schema` de l'API OpenAI, dont le support varie selon le moteur (**T**) ; à vérifier par un test de contrat.

## 5. Détection automatique du matériel

**Existant (V) :**
- `effective_profile` déduit `cpu` ou `gpu` de `/dev/dri` ;
- `compute.devices` interroge chaque build (`llama-server --list-devices`), ce qui est neutre vis-à-vis du constructeur ;
- `fygo autotune` mesure CPU, Vulkan et ROCm, puis écrit `var/compute-plan.json` ;
- `system_status` lit RAM et VRAM ;
- `fygo doctor` fait le diagnostic.

C'est déjà un mécanisme de **configuration proposée sur mesure**.

**Manque :**
- l'inventaire normalisé : architecture CPU, liste des GPU par constructeur, mémoire unifiée ou dédiée (sur amdgpu,
  `vram_total` comparé à `gtt_total`), pilotes (Mesa, ROCm, CUDA) ;
- la **compatibilité des modèles** : taille du fichier + contexte × KV, comparés à la mémoire disponible. C'est la même
  règle que le filtre « exécutable ici » proposé par M4 ;
- les sondes NVIDIA ;
- le multi-GPU.

**Proposition (V1.2) :** `fygo materiel`, en lecture seule. Il produit un rapport JSON et un **différentiel proposé** de
`fygo.machine.toml` (voir § 7), que le propriétaire applique. Jamais de pilote, de BIOS, de permission ni de réglage
système modifié. Plusieurs GPU : affectation **un modèle par GPU**, d'abord (simple, sans découpage), avec un verrou et
une admission par carte ; le découpage d'un modèle ne vient qu'après une mesure.

## 6. Portabilité logicielle et migration

| Cible | Verdict | Contraintes |
|---|---|---|
| Ubuntu (autres versions LTS) | **T favorable** | version de Python à établir ; AppArmor peut restreindre les espaces de noms utilisateur, donc bwrap (à vérifier par `fygo doctor`) |
| Debian | T favorable | mêmes paquets (Podman, bwrap, Mesa) ; versions de Mesa plus anciennes |
| Fedora, Arch | T | Podman natif ; SELinux à vérifier pour bwrap |
| Windows + WSL2 | T possible, **dégradé** | systemd à activer dans WSL ; GPU par CUDA sur WSL (NVIDIA, T) ; Vulkan ou ROCm sous WSL : I ; bwrap dans WSL : I |
| Windows natif | **non pertinent** | systemd, bwrap, sysfs, Podman sans racine : à réécrire |
| Docker ou Podman (tout FYGO en conteneurs) | T, déconseillé à court terme | bwrap dans un conteneur exige des privilèges supplémentaires ; accès GPU à transmettre (`/dev/dri`, `/dev/kfd`, ou CDI NVIDIA) ; **hybride recommandé** : FYGO natif + Open WebUI et SearXNG en conteneurs (état actuel) |
| Machine virtuelle avec GPU | T | passage du GPU en direct (VFIO) : configuration de l'hôte, hors périmètre |
| Serveurs distants, architecture distribuée | T | `[endpoints]` permet un moteur sur une autre machine ; mais **un seul service exposé sur la boucle locale** est une règle de sécurité : tout lien réseau exigerait chiffrement, authentification et accord |

**Capacité actuelle de migration (même architecture) :**

| Donnée | Couverte par `scripts/fygo-snapshot.py` ? | Action à la migration |
|---|---|---|
| Code et étiquettes | oui (`repo.bundle`, 50 étiquettes) | cloner le bundle |
| Bases RAG, missions, skills, MCP, budgets, journal (`fygo.db`) | oui (API de sauvegarde SQLite) | restaurer ; index FTS et vecteurs inclus, **pas de réindexation** si le modèle d'embedding est identique |
| Comptes et conversations Open WebUI (`webui.db`) | oui (API de sauvegarde) | restaurer |
| Veille (`intel.db`) et surveillance (`surveillance.db`) | dans `var.tar.gz`, **copiés par `tar` pendant le service** (base en mode WAL) | **risque d'incohérence**, à vérifier (M5-R4) |
| Secrets locaux (clés, sessions) | `var.tar.gz` (droits 600, noms seulement dans le manifeste) | restaurer ; **régénérer** la clé du routeur si l'ancienne machine reste en service |
| Unités systemd (23) | oui (`systemd.tar.gz`) | restaurer, mais `scripts/install-services.sh` est **obsolète** (M5-R2) |
| Modèles (23 fichiers, 106 Gio) | **non** (liste seulement) | retélécharger depuis `source` ; vérifier les empreintes, **tronquées** dans INSTALLATIONS (M5-R4) |
| Moteurs llama.cpp, environnements Python, images de conteneur | **non** | réinstaller ; **non reproductible** sans verrouillage (M5-R3) |
| Outils d'exploitation (`fygo-boite`, `claude-ntfy`, hooks) | non (M1-R6) | copier |
| Résultats de bancs | `fygo.db` (table `bench`) et `evals/` dans le dépôt | — |
| Plan de calcul (`var/compute-plan.json`) | oui | **à régénérer** sur une autre machine (`fygo autotune`) |
| Réglages propres à la machine (marges, fils, `ubatch`, BIOS) | mêlés à `fygo.toml` | **à revoir** (M5-R5) |

**Procédure théorique de migration vers une autre machine :**
1. Prendre une sauvegarde complète (`fygo-snapshot`), puis la vérifier avec `--verify`.
2. Sur la cible, installer Linux, Python (version de la source, 3.14), Podman, bwrap et le pilote GPU (par l'administrateur), puis
   lancer `fygo doctor`.
3. Restaurer le dépôt, `fygo.db`, `webui.db` et `var/`. Régénérer la clé locale si les deux machines coexistent.
4. Réinstaller llama.cpp (le build du matériel cible), les environnements Python et les images, épinglés.
5. Retélécharger les modèles et contrôler leurs empreintes complètes.
6. Lancer `fygo autotune` : nouveau plan de calcul, puis ajuster les marges et `models_max` selon la mémoire.
7. Installer les 23 unités et les drop-ins.
8. Contrôler : `release-check`, les 32 parcours quotidiens, `health-check`, une restauration sur copie.
9. Mettre l'ancienne machine en lecture seule pendant 7 jours, puis la retirer.

**Effort :** 1 à 2 jours aujourd'hui, à cause de M5-R2 à M5-R4 ; environ une demi-journée une fois ces points corrigés.

## 7. Architecture cible progressive (sans surarchitecture)

| Couche | Aujourd'hui | Cible |
|---|---|---|
| Cœur fonctionnel et services métier | `fygo/`, `chat/` (bibliothèque standard) | inchangés |
| Moteurs d'inférence | `[endpoints]` + `fygo/llm.py` (portable) ; cycle de vie llama.cpp dans `compute.py` et `resources.py` | **contrat écrit** du cycle de vie ; implémentation llama.cpp seule tant qu'aucun second moteur n'est retenu |
| Adaptateurs matériels | sondes AMD dans trois modules | un module `fygo/materiel/` (sondes amdgpu, NVIDIA, hwmon générique) derrière une fonction `releve()` ; valeur absente = « inconnu » |
| Configuration propre à la machine | mêlée à `fygo.toml` | **`fygo.machine.toml`** en surcouche (marges, fils, `ubatch`, `models_max`, garder chaud, ports), produite par `fygo materiel` et validée par le propriétaire |
| Données persistantes | `var/`, `~/models` | inchangées ; toutes les bases sauvegardées par l'API SQLite |
| Déploiement et supervision | unités dans `deploy/`, installateur partiel | installateur **complet et vérifié** (23 unités, drop-ins), environnements verrouillés, images épinglées |

## 8. Obstacles et anomalies (M5-Rn)

| Réf. | Constat (preuve) | Criticité | Effort | Placement |
|---|---|---|---|---|
| **M5-R1** | Sondes et mémoire GPU propres à AMD (sysfs amdgpu, k10temp, fdinfo DRM : `fygo/surveillance/collector.py`, `fygo/resources.py:51-96`, `fygo/compute.py:126-293`, `evals/garde_thermique.py`). Sur un autre matériel : mesures absentes, donc garde thermique et admission aveugles (T) | moyenne (hors machine actuelle) | 1 à 2 j (NVIDIA + hwmon générique) | V1.2 |
| **M5-R2** | **`scripts/install-services.sh` obsolète** : 6 unités installées sur 23 ; drop-ins de `fygo-chat` (`20-documents.conf`, `25-office.conf`) **absents de `deploy/dropins/`** ; `fygo-observatoire.timer` diffère de sa copie versionnée (commentaire « non installée ») | **élevée pour la restauration de la machine actuelle** : une réinstallation après panne ne reproduirait pas la production | 0,5 j | **avant RC1** (critère C7, avec M1-R5 et M1-R6) |
| **M5-R3** | Environnements Python sans verrouillage (4 environnements, 581 entrées dans leurs `site-packages`) ; image SearXNG `:latest` | moyenne : réinstallation non reproductible | 1 h (figer les versions dans le dépôt) | **avant RC1** |
| **M5-R4** | Sauvegarde complète : `intel.db` et `surveillance.db` copiés par `tar` en mode WAL (risque d'incohérence, **à vérifier**) ; empreintes des modèles tronquées dans INSTALLATIONS | moyenne | 2 h | avant RC1, avec M1-R5 |
| **M5-R5** | Réglages propres à la machine mêlés à la configuration fonctionnelle (`[llm_server]`, `[profiles]`) | faible | 0,5 à 1 j | V1.1 |
| **M5-R6** | Isolation par bwrap (espaces de noms utilisateur) et réseau `pasta` de Podman : indisponibles ou restreints dans Docker, WSL2 et certaines distributions (T) | faible ici, bloquant ailleurs | 0,5 j (contrôle `doctor` + documentation) | V1.2 |
| **M5-R7** | Cycle de vie des modèles et bancs propres au routeur llama.cpp | faible | 0,5 j (contrat écrit) | V1.2 |
| **M5-R8** | Errata de missions précédentes, établis pendant M5 (corrections faites dans les rapports concernés) : voir § 9 | — | fait | — |
| **M5-R9** | Un seul GPU pris en compte (`resources.gpu_memory` renvoie la première carte) ; un seul verrou GPU | faible | 2 à 3 j | ultérieur |

## 9. Errata (M5-R8)

1. **M4, opportunité 8.** « ROCm bloqué sans administrateur » est **faux**. ROCm 10.0 a été **mesuré** sur cette machine
   par conteneur, sans privilège (`docs/BENCHMARKS.md`, lignes 16 à 31) : 73,1 t/s en génération contre 76,6 en Vulkan
   pour le 20b. Seule l'installation de ROCm **sur l'hôte** demanderait un administrateur.
2. **M1-R2.** Les 3 drop-ins de l'adaptateur (`10-palier5-rc5.conf`, `20-documents.conf`, `30-web.conf`) **sont
   versionnés** dans `deploy/dropins/` et identiques à la production. Le constat corrigé : les deux drop-ins de
   `fygo-chat` ne le sont pas, et **aucun contrôle de dérive** n'existe entre `deploy/` et `~/.config/systemd/user`. La
   recommandation M1-R2 (un profil versionné et testé) reste valable.
3. **M2-R8.** Le coût électrique du garder chaud **était déjà mesuré** : « repos 9,5 W inchangé », dans le commentaire de
   `[llm_server.garder_charge]` de `fygo.toml` (V0.21). M2-R8 est clos ; rien à mesurer.

## 10. Feuille de route

| Version | Contenu | Effort |
|---|---|---|
| **V1.0 (avant RC1)** | **M5-R2, M5-R3 et M5-R4** seulement, parce qu'ils conditionnent la **restauration de la machine actuelle** (critère C7). Ils se regroupent avec M1-R5 et M1-R6 dans la préparation de RC1. Aucun élargissement fonctionnel | environ 1 j |
| **V1.1** | M5-R5 (`fygo.machine.toml`) ; procédure de migration éprouvée **sur une copie** (restauration complète dans un dossier temporaire, comme le 26/11) | environ 1,5 j |
| **V1.2** | M5-R1 (`fygo/materiel/`, sondes NVIDIA et génériques) ; `fygo materiel` (détection et différentiel proposé) ; M5-R6 et M5-R7 (contrat du moteur) ; premier portage réel si une machine cible est disponible (NVIDIA ou ARM64) | 3 à 4 j |
| **Ultérieur** | M5-R9 (multi-GPU) ; second moteur réel (CUDA, vLLM ou Lemonade) après mesure ; DGX Spark ou ARM64 selon le matériel disponible | à évaluer |

**Risques principaux :**
- portage annoncé sans mesure, d'où la règle de ce rapport : aucune performance hors **V** ;
- dérive entre `deploy/` et la production ;
- dépendance à l'administrateur pour les pilotes ;
- bwrap indisponible sur certaines cibles, avec perte de l'isolation des livrables et de l'OCR : ces fonctions doivent
  alors **se désactiver**, pas fonctionner sans isolation.

Une mission corrective **M5-C** n'est pas nécessaire avant la V1.0 : M5-R2 à M5-R4 rejoignent la préparation de RC1.
Elle n'est pas lancée.

> **Précision du propriétaire (27/11, après M5) :** le GMKtec EVO-X3 n'est pas remplacé. Un GPU NVIDIA externe par OCuLink
> reste une possibilité si une occasion se présente ; aucun achat ni changement matériel n'est prévu. Aucun développement
> spécifique n'est engagé ; la V1.0 n'est pas retardée.
