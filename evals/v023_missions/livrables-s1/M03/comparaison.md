# Comparaison des backends d'inférence sur AMD Strix Halo

## Configuration matérielle
- **CPU** : AMD Ryzen AI Max+ 395 (Strix Halo)
- **GPU** : Radeon 8060S (gfx1151)
- **Mémoire unifiée** : 128 Gio (96 Gio réservés au GPU, GTT 15,2 Gio) [fygo-docs · ROCM-ANALYSE.md #2/9]
- **Système** : Ubuntu 26.04.1 LTS, noyau 7.0.0-43 (pilote amdgpu intégré) [fygo-docs · ROCM-ANALYSE.md #2/9]

## Tableau de comparaison des performances

| Métrique | Vulkan (llama.cpp) | ROCm (llama.cpp) | Écart / Avantage | Source |
|---|---|---|---|---|
| **Débit prefill (Qwen3-Coder-30B-A3B)** | 1 115 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | 1 345 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | ROCm +20 % [fygo-docs · ROCM-ANALYSE.md #3/9] | [fygo-docs · ROCM-ANALYSE.md #3/9] |
| **Débit prefill (Qwen3.5-122B, ctx 4096)** | 374 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | 523 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | ROCm +40 % [fygo-docs · ROCM-ANALYSE.md #3/9] | [fygo-docs · ROCM-ANALYSE.md #3/9] |
| **Débit decode (Qwen3-Coder-30B-A3B)** | 97,7 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | 73,7 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | Vulkan +32 % [fygo-docs · ROCM-ANALYSE.md #3/9] | [fygo-docs · ROCM-ANALYSE.md #3/9] |
| **Débit decode (autre modèle)** | ~80 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | ~59 t/s [fygo-docs · ROCM-ANALYSE.md #3/9] | Vulkan +35 % [fygo-docs · ROCM-ANALYSE.md #3/9] | [fygo-docs · ROCM-ANALYSE.md #3/9] |
| **Débit production (gpt-oss-20b)** | 75,1 t/s [fygo-docs · ROCM-ANALYSE.md #2/9] | — | — | [fygo-docs · ROCM-ANALYSE.md #2/9] |
| **Débit production (qwen3.6-35b-a3b)** | 61,5 t/s [fygo-docs · ROCM-ANALYSE.md #2/9] | — | — | [fygo-docs · ROCM-ANALYSE.md #2/9] |
| **Utilisation GPU/CPU** | Non mesuré | Non mesuré | — | — |
| **Consommation mémoire** | Non mesuré | Non mesuré | — | — |

## Observations
1. **Prefill (lecture du prompt)** : ROCm affiche un avantage de 20 à 40 % sur Vulkan [fygo-docs · ROCM-ANALYSE.md #3/9].
2. **Decode (génération)** : Vulkan affiche un avantage de 7 à 25 % sur ROCm [fygo-docs · ROCM-ANALYSE.md #3/9].
3. **Concurrence faible (2 à 4 requêtes)** : Vulkan reste devant ou à égalité dans les essais publiés [fygo-docs · ROCM-ANALYSE.md #3/9].
4. **Concurrence élevée (8–16 requêtes)** : ROCm passe devant (mesures Lemonade) [fygo-docs · ROCM-ANALYSE.md #3/9].
5. **Stabilité** : Le conteneur `vulkan-radv` est recommandé comme le plus stable et compatible [inference-locale · strix-halo-toolboxes-README.md #7/30]. Le build ROCm local actuel ne détecte pas le GPU car le runtime n'est pas installé [fygo-docs · ROCM-ANALYSE.md #2/9].

## Limites
- Les métriques d'utilisation GPU/CPU et de consommation mémoire ne sont pas disponibles dans les sources consultées.
- Les mesures ROCm proviennent de benchmarks publics et non de mesures locales sur la machine cible.
- Aucun chiffre d'inférence n'est disponible pour llama.cpp en mode CPU pur sur cette machine.

## Références
- [fygo-docs · ROCM-ANALYSE.md #2/9] — Situation actuelle sur la machine
- [fygo-docs · ROCM-ANALYSE.md #3/9] — Comparaisons publiques Strix Halo
- [inference-locale · strix-halo-toolboxes-README.md #7/30] — Stable Toolboxes
- [inference-locale · strix-halo-toolboxes-README.md #11/30] — Experimental / Custom Toolboxes