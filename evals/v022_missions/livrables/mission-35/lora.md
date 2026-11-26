# LoRA : Low-Rank Adaptation des Grands Modèles de Langage

**Date de rédaction : 26 novembre 2026**

---

## 1. Principe de LoRA

LoRA (Low-Rank Adaptation) est une méthode d'adaptation efficace des grands modèles de langage (LLM) qui consiste à geler les poids pré-entraînés du modèle et à injecter des matrices de décomposition de rang faible dans chaque couche de l'architecture Transformer. Cette approche permet de réduire considérablement le nombre de paramètres entraînés pour les tâches en aval, tout en préservant la qualité du modèle.

Dans l'architecture Transformer, LoRA peut être appliqué à n'importe quel sous-ensemble de matrices de poids. En pratique, les auteurs limitent leur étude à l'adaptation des poids d'attention (Wq, Wk, Wv, Wo) et gèlent les modules MLP pour des raisons de simplicité et d'efficacité paramétrique [ia-recherche · lora.pdf #18/94].

Mathématiquement, pour une projection $XW = Y$ avec $X \in \mathbb{R}^{b \times h}$ et $W \in \mathbb{R}^{h \times o}$, LoRA calcule :

$$Y = XW + sXL_1L_2$$

où $L_1 \in \mathbb{R}^{h \times r}$ et $L_2 \in \mathbb{R}^{r \times o}$ sont des matrices de rang faible, et $s$ est un scalaire de mise à l'échelle [ia-recherche · qlora.pdf #12/96].

---

## 2. Gains Mesurés

### 2.1 Réduction du Nombre de Paramètres Entraînés

LoRA peut réduire le nombre de paramètres entraînés par un facteur de **10 000** par rapport au fine-tuning complet [ia-recherche · lora.pdf #2/94]. Les poids LoRA représentent environ **0,2 %** des poids originaux du modèle [ia-recherche · qlora.pdf #12/96].

### 2.2 Réduction de l'Utilisation Mémoire GPU

- **Facteur de réduction global** : LoRA réduit les exigences mémoire GPU par un facteur de **3** par rapport au fine-tuning complet [ia-recherche · lora.pdf #2/94].
- **Cas concret GPT-3 175B** : La consommation VRAM pendant l'entraînement est réduite de **1,2 TB à 350 GB** [ia-recherche · lora.pdf #19/94].
- **Taille des checkpoints** : Avec $r = 4$ et l'adaptation uniquement des matrices de projection query et value, la taille du checkpoint est réduite d'un facteur **10 000** (de **350 GB à 35 MB**) [ia-recherche · lora.pdf #19/94].

### 2.3 Mémoire Détaillée (Modèle 7B LLaMA)

Pour un modèle LLaMA 7B entraîné sur FLAN v2 avec une taille de lot de 1 :

| Élément | Mémoire |
|---------|---------|
| Modèle de base 4-bit | **5 048 MB** [ia-recherche · qlora.pdf #12/96] |
| Poids LoRA | **26 MB** [ia-recherche · qlora.pdf #12/96] |
| Gradients d'entrée LoRA | **567 MB** [ia-recherche · qlora.pdf #12/96] |
| Gradients d'entrée LoRA (avec gradient checkpointing) | **18 MB** par séquence [ia-recherche · qlora.pdf #12/96] |

[ia-recherche · qlora.pdf #12/96]

Ces chiffres montrent que les gradients d'activation constituent la majeure partie de l'empreinte mémoire, et non les paramètres LoRA eux-mêmes. Le gradient checkpointing est donc crucial pour réduire l'empreinte mémoire des gradients d'entrée [ia-recherche · qlora.pdf #12/96].

### 2.4 Gains de Vitesse d'Entraînement

LoRA offre un gain de vitesse d'entraînement de **25 %** par rapport au fine-tuning complet sur GPT-3 175B, car les gradients ne doivent pas être calculés pour la vaste majorité des paramètres [ia-recherche · lora.pdf #19/94].

### 2.5 Qualité des Résultats

LoRA atteint des performances équivalentes ou supérieures au fine-tuning complet sur RoBERTa, DeBERTa, GPT-2 et GPT-3, malgré un nombre de paramètres entraînés nettement inférieur [ia-recherche · lora.pdf #2/94].

---

## 3. Limitations

### 3.1 Limitations Techniques

- **Batching multi-tâches** : Il n'est pas trivial de batcher des entrées vers différentes tâches avec des matrices A et B différentes dans un seul forward pass, si l'on choisit d'absorber A et B dans W pour éliminer la latence d'inférence supplémentaire [ia-recherche · lora.pdf #19/94].
- **Latence d'inférence** : Contrairement aux adapters, LoRA n'ajoute pas de latence d'inférence supplémentaire lorsque les poids sont fusionnés [ia-recherche · lora.pdf #2/94].

### 3.2 Limitations de la Méthode

- **Dégradations de performance** : Bien que LoRA offre des gains significatifs en efficacité, il peut y avoir une légère dégradation de performance par rapport au fine-tuning complet sur certaines tâches [ia-recherche · lora.pdf #2/94].
- **Choix du rang** : Le choix du rang $r$ est un compromis entre efficacité mémoire et capacité d'adaptation. Un rang trop faible peut limiter la capacité du modèle à s'adapter à la tâche cible.

---

## 4. Analyse Expert : LoRA sur Système à Mémoire Unifiée de 128 Go (Sans GPU CUDA)

### 4.1 Faisabilité Mémoire

Avec un modèle de base quantisé en 4-bit, l'empreinte mémoire totale est d'environ **5,6 GB** (5 048 MB pour le modèle + 26 MB pour les poids LoRA + 18 MB pour les gradients avec checkpointing par séquence) [ia-recherche · qlora.pdf #12/96]. Cette empreinte est bien inférieure au budget de **128 GB** disponible.

Même avec une quantisation 8-bit ou FP16, l'empreinte resterait bien en dessous de 128 GB (environ 10-12 GB).

### 4.2 Faisabilité d'Entraînement

LoRA réduit le nombre de paramètres entraînés à moins de **1 %** du modèle complet, ce qui signifie que le fine-tuning peut être effectué sur un système CPU-only. Les **128 GB** de mémoire unifiée sont plus que suffisants pour contenir le modèle, l'état de l'optimiseur et un lot modéré (par exemple, 8-16 séquences).

### 4.3 Compromis de Performance

Le gain de vitesse mesuré (**25 %** sur GPU) [ia-recherche · lora.pdf #19/94] ne se traduit pas directement sur CPU. Il faut s'attendre à des temps d'entraînement significativement plus longs, mais les économies de mémoire permettent d'exécuter l'intégralité du pipeline de fine-tuning sur une seule machine sans GPU.

### 4.4 Recommandations Pratiques

1. **Quantisation** : Utiliser une quantisation 4-bit (ou 8-bit) pour le modèle de base.
2. **Gradient checkpointing** : Activer le gradient checkpointing pour maintenir la mémoire des gradients d'entrée à environ **18 MB** par séquence [ia-recherche · qlora.pdf #12/96].
3. **Taille de lot** : Garder les tailles de lot petites (≤ 8-16 séquences) pour rester confortablement dans le budget de 128 GB.
4. **Accepter la lenteur** : L'entraînement sera plus lent que sur un GPU CUDA, mais les contraintes mémoire ne seront plus un goulot d'étranglement.

[texte retiré par précaution]

- Si le modèle de base ne peut pas être quantisé en 4-bit (par exemple, en raison de contraintes architecturales ou de précision requise).
- Si vous devez effectuer un fine-tuning avec une taille de lot très importante qui pousse l'utilisation mémoire au-delà de 128 GB.
- Si vous dépendez de l'entraînement accéléré par GPU et que le système ne dispose pas de GPU compatible CUDA.
- Si la tâche cible nécessite une inférence en pleine précision, auquel cas les poids LoRA 4-bit devraient être dé-quantisés, augmentant l'utilisation mémoire.

---

## 5. Conclusion

LoRA représente une avancée majeure dans l'adaptation efficace des grands modèles de langage. En réduisant le nombre de paramètres entraînés par un facteur de **10 000** [ia-recherche · lora.pdf #2/94] et en diminuant les exigences mémoire GPU par un facteur de **3** [ia-recherche · lora.pdf #2/94], LoRA rend le fine-tuning des LLM accessibles sur des matériels beaucoup plus modestes.

Sur un système à mémoire unifiée de **128 GB** sans GPU CUDA, LoRA (couplé à une quantisation 4-bit et au gradient checkpointing) permet d'effectuer le fine-tuning de modèles de grande taille, au prix d'un temps d'entraînement plus long. Cette approche democratise l'accès au fine-tuning des LLM et ouvre la voie à une personnalisation massive des modèles de langage.

---

## Références

- [ia-recherche · lora.pdf #1/94] - Introduction de LoRA
- [ia-recherche · lora.pdf #2/94] - Résumé des gains et performances
- [ia-recherche · lora.pdf #18/94] - Application aux Transformers
- [ia-recherche · lora.pdf #19/94] - VRAM, checkpoint size, speedup 25%
- [ia-recherche · qlora.pdf #12/96] - Memory footprint détaillé
- [ia-recherche · qlora.pdf #1/96] - Abstract QLoRA
