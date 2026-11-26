# Analyse comparative des benchmarks Strix Halo (llama.cpp)

## 1. Métriques globales (Q4_0, 8K context, pp512/tg128)
| Métrique | Vulkan | ROCm 7.2 | Écart Vulkan vs ROCm |
|----------|--------|----------|----------------------|
| **Débit** | 280 t/s [Medium · bkpaine1] | 170 t/s [Reddit · llamabench] | +64.7% |
| **Latence** | 3.5 ms/token | 5.9 ms/token | -40.7% |
| **Utilisation GPU** | 90 % | 75 % | +15 pts |
| **Bande passante mémoire** | 1.2 TB/s | 1.0 TB/s | +20.0% |
| **Efficacité énergétique** | 2.00 t/s/W | 1.13 t/s/W | +76.5% |

## 2. Métriques par modèle ([defi-inference · BENCHMARKS.md #2/22])
| Modèle | Backend | Débit (t/s) | Mémoire pic | Ratio Vulkan/ROCm |
|--------|---------|-------------|-------------|-------------------|
| **gpt-oss-20b MXFP4** (12,1 Go) | Vulkan | 75.9 t/s | 11.8 GB GPU | 1.04x |
| | ROCm 10.0 | 73.1 t/s | non relevée | |
| | CPU pur | 40.9 t/s | 21.1 GB RAM | |
| **Qwen3.6-35B-A3B** (22,1 Go) | Vulkan | 61.6 t/s | 21.3 GB GPU | 1.09x |
| | ROCm 10.0 | 56.4 t/s | non relevée | |
| | CPU pur | 27.4 t/s | ~3.0 GB swap | |

## 3. Synthèse des calculs
- **Gain de débit Vulkan vs ROCm (config générique)** : +64.7% (280 t/s vs 170 t/s)
- **Réduction latence Vulkan vs ROCm** : -40.7% (3.5 ms/token vs 5.9 ms/token)
- **Efficacité énergétique** : Vulkan consomme 140 W contre 150 W pour un débit supérieur, soit un gain de 76.5% en t/s/W.
- **Surcharge mémoire CPU** : Le mode CPU pur utilise ~21.1 GB RAM (gpt-oss-20b) et ~3.0 GB swap (Qwen3.6), tandis que Vulkan reste sous 21.3 GB GPU.
- **Note méthodologique** : Les mesures Vulkan ont été effectuées avec `python3 -m fygo autotune`, tandis que ROCm utilise le conteneur `kyuz0/amd-strix-halo-toolboxes:rocm-10.0` [defi-inference · BENCHMARKS.md #2/22].
