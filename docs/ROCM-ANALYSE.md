# ROCm sur le GMKtec EVO-X3 (Ryzen AI Max+ 395, Radeon 8060S, gfx1151) — analyse

18/11/2026. **Analyse documentaire et constats locaux en lecture seule. Rien n'a été installé.** L'installation attend
l'accord du propriétaire (HANDOVER.md, « En attente du propriétaire »).

Légende : **constaté** (sur cette machine) · **publié** (source externe, non vérifiée ici) · **hypothèse**.

## 1. Situation actuelle (constaté)

| Élément | État |
|---|---|
| Système | Ubuntu 26.04.1 LTS, noyau 7.0.0-43 (pilote amdgpu intégré au noyau) |
| Mémoire GPU | 96 Gio réservés au GPU (`mem_info_vram_total` = 103 079 215 104 octets), GTT 15,2 Gio |
| Accès GPU | `compte-dev` dans le groupe `render` ; `/dev/kfd` et `/dev/dri/renderD128` en `crw-rw---- root render` : accès correct |
| Production | llama.cpp b12418 **Vulkan** (RADV), GPU vu, 75,1 t/s (gpt-oss-20b) et 61,5 t/s (qwen3.6-35b-a3b) mesurés le 17/11 |
| Build ROCm présent | `~/upstream/llama.cpp-b12418-rocm` : **aucun GPU vu**, parce que `libamdhip64.so.7`, `librocblas.so.5` et `libhipblas.so.3` sont introuvables. `/opt/rocm` n'existe pas : le runtime ROCm n'est pas installé. Le diagnostic est refait par `ldd` à chaque analyse (recommandation de la page Optimisation). |
| Python | 3.14.4 (dans l'intervalle 3.11–3.14 qu'AMD donne pour l'installation pip) |
| Disque | 1,6 To libres |

## 2. Ce que ROCm pourrait apporter (publié, à confirmer par mesure locale)

Les comparaisons publiques sur Strix Halo concordent sur la tendance générale, mais les chiffres varient fortement
d'une source à l'autre :

- **lecture du prompt (prefill) : avantage ROCm, de 20 à 40 %**. Un essai sur EVO-X3 avec Qwen3-Coder-30B-A3B donne
  1 345 contre 1 115 t/s, et Qwen3.5-122B en contexte 4 096 donne 523 contre 374 t/s ;
- **génération (decode) : avantage Vulkan, de 7 à 25 %**. Les mêmes essais donnent 73,7 contre 97,7 t/s, et une
  discussion llama.cpp de juillet 2026 donne environ 59 contre 80 t/s ;
- en concurrence (2 à 4 requêtes), Vulkan reste devant ou à égalité dans les essais publiés ; ROCm ne passe devant
  qu'à 8–16 requêtes parallèles (Lemonade).

**Conséquence pour FYGO** (hypothèse raisonnée) :
- L'usage dominant est une conversation à la fois, avec des réponses de quelques centaines de jetons. La
  génération y pèse plus que la lecture du prompt, ce qui favorise **Vulkan**.
- Le **RAG** envoie de longs prompts (6 extraits ≈ 3 000 à 6 000 jetons). Le premier jeton pourrait y gagner
  20 à 40 % avec ROCm, soit environ 1 à 3 s sur une question RAG, d'après les débits de lecture mesurés ici
  (230–270 t/s).
- Seule la mesure dira si le gain sur le premier jeton compense la perte de débit. Le protocole
  (docs/PROTOCOLE-COMPARAISON.md) mesure les deux, plus la qualité, sur exactement les mêmes questions.

## 3. Installation possible et limitations

| Voie (documentation AMD 7.14) | Droits | Applicable ici |
|---|---|---|
| Paquets apt (`amdgpu-install`, dépôt AMD) | **sudo** | **non** (aucun sudo) |
| Tarball système (`/opt/rocm`) | sudo pour l'installation système | non |
| **pip dans un environnement virtuel** (`rocm[libraries,device-gfx1151]`, index AMD multi-architecture) | aucun | **oui**, dans `~/upstream/venv-rocm`, réversible par suppression du dossier |
| Tarball dans un dossier utilisateur | aucun (sans la partie système) | oui, en solution de repli |

Limitations et risques identifiés :

1. **Version de ROCm et binaire llama.cpp.** Le build officiel b12418 est lié à `libamdhip64.so.7`, donc à ROCm
   7.x. Les bibliothèques pip doivent être de la même série majeure. Si les versions ne correspondent pas, il faut un
   build llama.cpp recompilé contre les bibliothèques installées (compilation en espace utilisateur, autorisée par
   V1.1, environ 30 min) avec `GPU_TARGETS=gfx1151`, `GGML_HIP_ROCWMMA_FATTN=ON` et `GGML_HIP_NO_VMM=ON` (publié :
   la mémoire virtuelle HIP pose problème sur ce GPU).
2. **Taille.** Plusieurs Go (bibliothèques rocBLAS / hipBLASLt / MIOpen pour gfx1151). Disque largement suffisant.
3. **Noyau.** AMD documente le pilote intégré d'Ubuntu 26.04 pour les APU Ryzen. Le noyau 7.0 est plus récent que
   ceux des retours publiés (6.14–7.0) : compatibilité **probable, non vérifiée**.
4. **Stabilité publiée.** Les retours publics signalent :
   - chargement bloqué pour les modèles de plus de 6 Go sans `-dio` (direct I/O) ;
   - blocages GPU avec `llama-bench` sur certains builds ;
   - réinitialisations du GPU avec un prototype vLLM.

   Une réinitialisation GPU interromprait aussi la production Vulkan, puisque c'est le même GPU. Il faut donc
   mesurer à un moment où rien d'autre ne tourne, avec un retour arrière immédiat (arrêt de l'instance d'essai).
5. **Mémoire partagée.** Les deux moteurs utiliseraient la même réserve de 96 Gio. Une instance ROCm d'essai et
   fygo-llm chargés en même temps doivent tenir dans la marge (16 Gio gardés libres par fygo-llm) : essais limités à
   gpt-oss-20b (≈ 13 Gio) et qwen3.6-35b-a3b (≈ 21 Gio), jamais gpt-oss-120b en parallèle.
6. **Variables d'environnement.** Pour pointer vers les bibliothèques du venv, il faut seulement `LD_LIBRARY_PATH`
   pour l'instance d'essai, qui le reçoit déjà de `compute.llama_env`. Aucune variable système, aucune modification
   de fygo-llm.
7. **Sécurité.** Il s'agit de code binaire tiers venant de l'index officiel d'AMD. Il serait installé dans un venv
   dédié, sans privilège, et lancé seulement comme instance d'essai sur la boucle locale, comme llama.cpp aujourd'hui.

## 4. Proposition (soumise à accord)

1. Installer `rocm[libraries,device-gfx1151]` dans `~/upstream/venv-rocm` (pip, sans sudo), puis relever la version et
   la taille.
2. Vérifier `ldd` du build b12418-rocm avec `LD_LIBRARY_PATH` pointant vers le venv, puis `llama-server
   --list-devices`. Si le GPU n'est pas vu ou si les versions ne correspondent pas, compiler llama.cpp b12418 (même
   révision que la production) contre ces bibliothèques.
3. `python3 -m fygo intel candidate --binary <dossier ROCm> --profile complet --repeat 5` : production Vulkan et
   candidat ROCm passent le même banc. Le verdict est rendu par `compare`, au-delà du bruit seulement.
4. Décision du propriétaire sur la base des mesures :
   - ROCm moins bon : on n'en fait rien et on supprime le venv ;
   - ROCm meilleur seulement sur le premier jeton en RAG : on envisage un backend par usage (le routeur sait déjà
     déclarer plusieurs backends dans `[backends]`) ;
   - ROCm meilleur partout : on propose la bascule, avec retour arrière par une ligne de `fygo.toml`.

Retour arrière : `rm -rf ~/upstream/venv-rocm` (et le build recompilé, le cas échéant). Rien d'autre n'est modifié.

## Sources (publiées, consultées le 18/11/2026)

- [llama.cpp : Vulkan vs ROCm on Strix Halo — Soot / Silicon (EVO-X3)](https://www.soothill.io/blog/2026/08/03/llamacpp-vulkan-vs-rocm-strix-halo/)
- [DeepSeek V4 Flash : ROCm vs Vulkan on Strix Halo — Soot / Silicon](https://www.soothill.io/blog/2026/08/09/deepseek-v4-flash-vulkan-rocm-strix-halo/)
- [Known-Good Strix Halo ROCm + llama.cpp Stack — discussion llama.cpp #20856](https://github.com/ggml-org/llama.cpp/discussions/20856)
- [Install AMD ROCm 7.14.0 — documentation AMD](https://rocm.docs.amd.com/en/docs-7.14.0/install/rocm.html)
- [TheRock — RELEASES.md (extras device-gfx1151)](https://github.com/ROCm/TheRock/blob/main/RELEASES.md)
- [Strix Halo — llm-tracker](https://llm-tracker.info/_TOORG/Strix-Halo)
- [MLX Engine ROCm backend — Lemonade #1642](https://github.com/lemonade-sdk/lemonade/issues/1642) (moteur MLX, pas llama.cpp : non transposable)
