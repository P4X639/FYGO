# Quantification GGUF : Formats, Performance et Compromis

## Introduction

La quantification est une technique essentielle pour optimiser les modèles de langage (LLM) sur du matériel local. En réduisant la précision des poids du modèle (par exemple, de 16 bits à 4 bits), on diminue l'empreinte mémoire (RAM/VRAM) et on accélère l'inférence, au prix d'une perte de qualité parfois imperceptible.

Les fichiers au format **GGUF** (GGML Universal Format) supportent nativement plusieurs niveaux de quantification, permettant d'adapter le modèle aux contraintes matérielles.

## Tableau des Formats GGUF

| Format | Bits par poids | Cas d'usage typique | Fonctionnalité clé |
|--------|----------------|---------------------|--------------------|
| **Q4_K_M** | ~4.8 bits | Défaut pour la plupart des utilisateurs | K-quant (mixte) : couches sensibles en 6-bit, le reste en 4-bit |
| **Q5_K_M** | ~5.7 bits | Chat ou codage de haute qualité | K-quant : plus de bits pour les couches sensibles |
| **Q6_K** | ~6.6 bits | Qualité quasi sans perte | K-quant : encore plus de bits pour les couches sensibles |
| **Q8_0** | ~8.5 bits | Évaluation / haute fidélité | 8-bit uniforme, quasi sans perte |
| **Q4_K_S** | ~4.5 bits | Gain de place VRAM (si Q4_K_M trop gros) | K-quant : moins de couches sensibles en 6-bit |
| **IQ4_XS** | ~4.3 bits | Gain de 1-2 Go par rapport à Q4_K_M | Quantification consciente de l'importance, plus petite |

## Détails des Formats

### Q4_K_M : Le standard équilibré
C'est le choix par défaut pour la majorité des utilisateurs. Il offre un excellent équilibre entre qualité et vitesse.
> *"Q4_K_M is the default choice for most users. It offers very good quality (indistinguishable from F16 for most everyday tasks), the best generation speed among common quantizations, and a reasonable file size."*
— [MLJourney article]

### Q5_K_M : Pour une qualité supérieure
Une étape au-dessus du Q4_K_M, offrant une qualité légèrement meilleure pour un coût mémoire modeste.
> *"Q5_K_M is the next step up – it gives slightly better quality at a modest cost in memory."*
— [MLJourney article]

### Q6_K : Qualité quasi sans perte
Format K-quant à ~6.6 bits. Il vise une fidélité très élevée, proche de la précision originale du modèle.

### Q8_0 : Haute fidélité
Format 8-bit uniforme. Il est recommandé uniquement si des problèmes de qualité persistants sont observés avec les formats Q4.
> *"Q8_0 is worth considering only if you have consistently noticed quality problems with Q4 variants on your specific use case."*
— [MLJourney article]

### Q4_K_S et IQ4_XS : Optimisation VRAM
Ces formats sont destinés aux cas où le modèle ne rentre pas dans la VRAM avec le format standard.

- **Q4_K_S** : Plus petit que Q4_K_M (~4.5 bits). À choisir si l'on est à 1-2 Go de la limite.
  > *"Q4_K_S is usually smaller than Q4_K_M. Choose it only when you are 1–2 GB short of fitting a model."*
  — [RunLocalModel article]

- **IQ4_XS** : Quantification à 4.3 bits.
  > *"IQ4_XS is genuinely useful when you are 1–2 GB short of fitting a Q4_K_M model."*
  — [RunLocalModel article]

## Notes sur la documentation locale

La base de connaissances `inference-locale` documente les outils de quantification GGUF. Par exemple, la commande `llama-quantize` permet d'appliquer la quantification à un modèle GGUF, comme illustré par l'exemple suivant pour le format `Q4_K_M` :

```bash
./build/bin/llama-quantize gemma-4-E2B-it-bf16.gguf gemma-4-E2B-it-Q4_K_M.gguf Q4_K_M
```

Les différents formats de quantification (`Q4_K_M`, `Q5_K_M`, `Q8_0`, etc.) sont supportés par l'outil `[inference-locale · quantize-README.md #4/18]`.

Le format GGUF définit une structure de fichiers avec des types de données spécifiques pour les poids quantifiés. Les types de quantification disponibles incluent `GGML_TYPE_Q4_0`, `GGML_TYPE_Q4_1`, `GGML_TYPE_Q8_0`, `GGML_TYPE_Q4_K`, `GGML_TYPE_Q5_K`, `GGML_TYPE_Q6_K`, et `GGML_TYPE_IQ4_XS` `[inference-locale · gguf-spec.md #14/72]`.

L'exécution d'un modèle quantisé se fait via `llama-cli`, en spécifiant le fichier `.gguf` correspondant `[inference-locale · quantize-README.md #8/18]`.
