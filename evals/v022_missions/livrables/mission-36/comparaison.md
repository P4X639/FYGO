# Comparaison Vulkan vs ROCm sur Strix Halo (llama.cpp)

## 1. Tableau des résultats (débit de génération)

| Modèle | Backend | Débit (t/s) | Source |
|---|---|---|---|
| gpt-oss-20b | Vulkan | 75,9 | [defi-inference · BENCHMARKS.md #2/22] |
| gpt-oss-20b | ROCm 10.0 | 73,1 | [defi-inference · BENCHMARKS.md #2/22] |
| Qwen3.6-35B-A3B | Vulkan | 61,6 | [defi-inference · BENCHMARKS.md #2/22] |
| Qwen3.6-35B-A3B | ROCm 10.0 | 56,4 | [defi-inference · BENCHMARKS.md #2/22] |

## 2. Différences de débit (génération)

| Modèle | Écart Vulkan / ROCm | Source |
|---|---|---|
| gpt-oss-20b | +3,8 % (75,9 vs 73,1 t/s) | [defi-inference · BENCHMARKS.md #2/22] |
| Qwen3.6-35B-A3B | +9,2 % (61,6 vs 56,4 t/s) | [defi-inference · BENCHMARKS.md #2/22] |

## 3. Préfill vs Génération

| Phase | Avantage | Exemple (Qwen3-Coder-30B-A3B) | Source |
|---|---|---|---|
| Préfill (lecture du prompt) | ROCm +20,6 % (1 345 vs 1 115 t/s) | [fygo-docs · ROCM-ANALYSE.md #3/9] |
| Génération (decode) | Vulkan +32,6 % (97,7 vs 73,7 t/s) | [fygo-docs · ROCM-ANALYSE.md #3/9] |

## 4. Interprétation

- **Génération** : Vulkan est en avance de 3,8 à 9,2 % sur les deux modèles testés [defi-inference · BENCHMARKS.md #2/22]. La littérature publique indique un avantage Vulkan de 7 à 25 % en génération sur Strix Halo [fygo-docs · ROCM-ANALYSE.md #3/9].
- **Préfill** : ROCm devance Vulkan de 20 à 40 % en lecture de prompt [fygo-docs · ROCM-ANALYSE.md #3/9].
- **Usage dominant** : une conversation unique favorise Vulkan car la génération pèse plus que le préfill [fygo-docs · ROCM-ANALYSE.md #3/9].
- **RAG** : le préfill long pourrait bénéficier de ROCm (gain de 1 à 3 s sur le premier jeton) [fygo-docs · ROCM-ANALYSE.md #3/9].

## 5. Configuration des backends

| Élément | Vulkan | ROCm |
|---|---|---|
| Conteneur | `vulkan-radv` | `rocm-10.0` |
| Stack | Mesa RADV | ROCm 10.0 (Fedora 44) |
| Cible GPU | gfx1151 | gfx1151 |
| Stabilité | Recommandé pour tous les modèles | Stable, mais nécessite le runtime ROCm |

Sources : [defi-inference · strix-halo-toolboxes-README.md #7/30]
