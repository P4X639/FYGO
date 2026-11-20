# FYGO Creative — proposition d'architecture et catalogue (extension secondaire de la V1.4)

État au 2026-11-17 : **expérimental** pour texte → image et texte → vidéo (section 6), **planifié** pour tout le
reste. Ce qui a été réellement exécuté sur la machine est rapporté dans la dernière section, et nulle part ailleurs. Priorité secondaire :
rien ici ne passe avant la V0.2 (CLAUDE.md, directive complémentaire).

Sources du relevé : API publique GitHub (licence du code, activité, 16/11), dépôts et fiches des
projets, retours publics d'utilisateurs de Strix Halo. Les licences **des poids** sont celles
connues à la date de l'étude : à relire sur la fiche du modèle avant tout téléchargement.

## 1. Moteurs

| Moteur | Licence du code | Étoiles | Nature | Sur cette machine (Radeon 8060S, sans CUDA) | Avis |
|---|---|---|---|---|---|
| stable-diffusion.cpp | MIT | 8 k | binaire C++ (famille ggml, comme llama.cpp), modèles GGUF / safetensors | **binaires publiés pour Ubuntu 26.04 en Vulkan et pour ROCm** (version du 16/11) ; aucune dépendance Python ; même pile que l'inférence LLM déjà validée | **premier choix pour le démonstrateur** : image (SD, SDXL, SD3.5, FLUX, Z-Image, Qwen-Image), LoRA, ControlNet, agrandissement ESRGAN, vidéo Wan selon la documentation du projet — à vérifier ici |
| ComfyUI | GPL-3.0 | 147 k | serveur Python à graphes de nœuds, API HTTP | demande PyTorch ROCm (roues « TheRock » pour gfx1151) ; des utilisateurs rapportent Qwen-Image, Wan 2.2 et LTX-2 fonctionnels sous Linux, avec des réglages particuliers (sans mmap, VAE en bf16) | le plus complet pour les workflows et la vidéo ; pile lourde et moins stable ; service séparé piloté par son API (la GPL ne contamine pas le noyau) |
| Diffusers (Hugging Face) | Apache-2.0 | 35 k | bibliothèque Python | même dépendance à PyTorch ROCm ; fonctionne en CPU (lent) | utile pour un pipeline scripté ou l'entraînement de LoRA d'image ; pas de serveur |
| InvokeAI | Apache-2.0 | 29 k | application complète (canevas de retouche) | PyTorch ROCm ; prise en charge AMD sous Linux annoncée, non vérifiée ici | interface de retouche pour un humain ; redondant avec ComfyUI pour l'orchestration |

Aucun moteur multimédia ne tourne sur le backend Vulkan en dehors de stable-diffusion.cpp :
ComfyUI, Diffusers et InvokeAI passent par PyTorch, donc par ROCm.

## 2. Modèles

| Modèle | Usage | Licence des poids (à relire) | Usage commercial | Taille indicative | Remarque |
|---|---|---|---|---|---|
| Stable Diffusion 1.5 | image | CreativeML OpenRAIL-M | oui, sous conditions d'usage | 2 à 4 Go | ancien, rapide, écosystème LoRA / ControlNet immense |
| SDXL 1.0 | image | CreativeML OpenRAIL++-M | oui, sous conditions d'usage | 7 Go | bon compromis qualité / vitesse |
| Stable Diffusion 3.5 | image | Stability Community License | gratuit sous un seuil de chiffre d'affaires | 8 à 16 Go | licence à lire |
| FLUX.1 schnell | image, 4 pas | Apache-2.0 | oui | 12 Go (moins en GGUF quantifié) | rapide |
| FLUX.1 dev, FLUX.2 dev | image, retouche | licence non commerciale | **non** sans accord | 12 à 32 Go | écarté par défaut |
| FLUX.2 klein 4B | image, retouche | Apache-2.0 (variante 4B) | oui | ≈ 4 à 8 Go | cité par des utilisateurs de Strix Halo avec sd.cpp |
| Z-Image Turbo | image, 8 pas | Apache-2.0 | oui | ≈ 6 à 12 Go | petit, récent |
| Qwen-Image / Qwen-Image-Edit | image, texte dans l'image, retouche | Apache-2.0 | oui | 20 Go et plus (GGUF quantifiés disponibles) | lourd ; la mémoire unifiée le permet |
| Wan 2.1 / 2.2 | texte ou image vers vidéo | Apache-2.0 | oui | 5B : ≈ 10 Go ; 14B : 30 Go et plus | vidéo de référence en libre |
| LTX-Video / LTX-2 | vidéo (et son pour LTX-2) | licence propre à Lightricks | sous un seuil de chiffre d'affaires | 2B à 22B | rapide ; un défaut fp16 connu sur gfx1151 |
| HunyuanVideo | vidéo | Tencent Community License | **exclut l'Union européenne, le Royaume-Uni et la Corée du Sud** | 13B | **à écompte-tiers ici** tant que la licence n'est pas relue par le propriétaire |
| ControlNet (code) | guidage par contours, pose, profondeur | Apache-2.0 ; poids selon le modèle de base | selon les poids | 0,7 à 3 Go | pris en charge par sd.cpp et ComfyUI |
| Real-ESRGAN | agrandissement | BSD-3-Clause | oui | 60 Mo | pris en charge par sd.cpp |

## 3. Matrice de compatibilité AMD (Strix Halo, Linux)

| Voie | État connu | Source | Vérifié ici |
|---|---|---|---|
| sd.cpp + Vulkan (RADV) | binaire officiel Ubuntu 26.04 ; reconnu sur Radeon 8060S d'après des utilisateurs | versions du projet ; forums | **non** (démonstrateur à faire) |
| sd.cpp + ROCm | binaire officiel ROCm ; choisi par Lemonade sur Strix Halo | versions du projet | non ; ROCm n'est disponible ici qu'en conteneur |
| PyTorch + ROCm (TheRock, gfx1151) | fonctionne d'après plusieurs retours (ComfyUI : Qwen-Image, Wan 2.2, LTX-2) ; instabilités, pas de FP8 | dépôt TheRock, boîte à outils communautaire | non ; **ne pas présumer** |
| PyTorch CPU | fonctionne (utilisé pour LoRA) | mesuré ici | oui, pour du texte ; inutilisable pour la vidéo |
| CUDA, xformers, bitsandbytes, TensorRT | sans objet | — | incompatible |
| NPU (XDNA 2) | pas de voie de diffusion sous Linux connue | — | non |

Points d'attention relevés : le pilote Vulkan de ce GPU place d'abord les données en mémoire
système (ici 30 Gio seulement, 96 Gio étant réservés au GPU) ; des régressions Vulkan ont suivi
des mises à jour de pilote ; les GGUF FLUX faits pour ComfyUI ne se chargent pas tous dans sd.cpp.

## 4. Architecture proposée

```
mission multimédia
   │
Orchestrateur ── rôle « creator » (droit Guardian « media ») ── skills de pré-traitement (consigne, anonymisation)
   │                                                                  │
   └── outil media_generate ──► Creative (fygo/creative.py) ──► moteur (adaptateur) ──► fichier dans l'espace de travail
                                   │   registre [creative.models] :        ├─ sdcpp   : binaire, sous bwrap, sans réseau
                                   │   tâche, moteur, licence, mémoire     ├─ comfyui : API HTTP locale (service à part)
                                   │                                       └─ distant : désactivé, sous Budget + Guardian
                                   └── Compute : arbitre de mémoire GPU (voir 5)
   skills de post-traitement (agrandissement, filigrane de provenance, contrôle) ──► Memory (consigne, graine, modèle, empreinte) ──► Dashboard
```

- **Interface unique** : `Creative.generate(task, prompt, …)` avec `task` parmi `txt2img`,
  `img2img`, `inpaint`, `outpaint`, `upscale`, `txt2vid`, `img2vid`. Un moteur déclare les tâches
  qu'il sait faire ; le choix du modèle suit le registre (tâche, mémoire libre, licence admise,
  mesure de temps quand elle existe), comme le Brain pour les LLM.
- **Guardian** : nouveau risque `media` par rôle ; sorties écrites dans l'espace de travail de la
  mission seulement ; moteur local lancé isolé et sans réseau ; fournisseurs distants désactivés
  par défaut et soumis au gestionnaire de budgets (0 €).
- **Provenance** : chaque sortie est journalisée (modèle, licence, consigne, graine, paramètres,
  sha256) ; les métadonnées de provenance sont conservées, jamais retirées.
- **LoRA** : le registre `fygo adapters` reçoit un champ de modalité (texte / image).
- **MCP** : `media_generate` exposé par le serveur MCP de FYGO ; un serveur MCP multimédia tiers
  passerait par le client MCP existant (épinglage, isolation).
- **Pipelines** : étape `exec = "media"` dans les pipelines déclaratifs.

## 5. Arbitrage des ressources (Compute)

La mémoire GPU est partagée avec llama-server (jusqu'à quatre modèles chargés). Règle proposée :
un verrou unique « charge lourde GPU » dans Compute ; avant une génération, Creative estime la
mémoire du modèle (registre), demande à llama-server de décharger les modèles inactifs si la marge
ne suffit pas, refuse si une évaluation est en cours (`fygo-eval` actif) ; les LLM se rechargent à
la demande ensuite. Une seule génération à la fois. Non développé.

## 6. Ce qui a été réellement fait (2026-11-17)

- `fygo/creative.py` : registre de moteurs et de modèles (`[creative]` dans `fygo.toml`), choix du modèle prêt le moins
  gourmand pour la tâche, exécution du moteur sous bwrap (sans réseau, comptes utilisateurs masqués, écriture dans le
  seul dossier de sortie), verrou « une génération à la fois », provenance journalisée (modèle, licence, consigne,
  graine, empreinte). Outil Guardian `media_generate` (risque `media`), rôle `creator`, commande `fygo creative`,
  section du dashboard.
- Mesures réelles : docs/BENCHMARKS.md, « FYGO Creative ». Image : bonne. Vidéo : produite, qualité limitée.
- **Pas fait** (sections 4 et 5 restent des propositions) : arbitrage de mémoire avec llama-server (le verrou ne protège
  que des générations concurrentes), image → image, retouche, agrandissement, LoRA d'image, pipelines `exec = "media"`,
  exposition par le serveur MCP, choix automatique entre plusieurs moteurs (un seul est installé), ComfyUI, ROCm.
- Vérifié sur cette machine dans la matrice (section 3) : la voie « sd.cpp + Vulkan » seulement.

## 7. V0.10 (20/11) — édition progressive d'une image

Image → image, inpainting masqué, outpainting et agrandissement (Lanczos + raffinement) avec Z-Image Turbo : projets
versionnés (original conservé), `fygo creative start|edit|history`, outil de chat `media_edit` désactivé par défaut.
Comparatif, mesures, limites et décisions en attente : **docs/CREATIVE-EDITION.md**.
