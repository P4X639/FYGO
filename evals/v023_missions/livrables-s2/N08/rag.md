# RAG, LoRA et QLoRA : Principes, Gains et Chiffres Clés

## Principe de LoRA
LoRA (Low‑Rank Adaptation) ajoute de petits modules de rang faible aux couches linéaires d’un modèle pré‑entraîné, tout en laissant les poids du modèle original congelés [ia-recherche · lora.pdf #1/94]. Les seuls paramètres entraînables sont donc les poids des adaptateurs, ce qui réduit drastiquement la taille de l’espace d’apprentissage.
> *« [passage externe non publié]. »*
> [ia-recherche · lora.pdf #2/94]

## Gains en paramètres entraînés
- LoRA réduit le nombre de paramètres entraînables d’environ **10 000×** par rapport à un fine‑tuning complet [ia-recherche · lora.pdf #2/94].
- Dans un exemple de 7 B LLaMA, les poids LoRA représentent **0,2 %** des poids du modèle original [ia-recherche · qlora.pdf #12/96].
> *« with LoRA weights equivalent to commonly used 0.2 % of the original model weights »*
> [ia-recherche · qlora.pdf #12/96]

## Économies de mémoire
- Pour un 7 B LLaMA, la mémoire occupée par les gradients d’entrée LoRA est de **567 MB**, alors que les paramètres LoRA ne prennent que **26 MB** [ia-recherche · qlora.pdf #12/96].
- Le modèle quantifié 4 bits consomme **5 048 MB** de mémoire [ia-recherche · qlora.pdf #12/96].
> *« [passage externe non publié] … the 4‑bit base model consumes 5 048 MB of memory. »*
> [ia-recherche · qlora.pdf #12/96]

## QLoRA et techniques associées
QLoRA combine LoRA avec une quantification 4 bits (NF4) et d’autres techniques pour permettre le fine‑tuning de modèles très grands sur une seule carte GPU.
- Il est possible de fine‑tuner un modèle de **65 B paramètres** sur une seule GPU **48 GB** [ia-recherche · qlora.pdf #1/96].
- Le processus de fine‑tuning prend **24 heures** sur une seule GPU [ia-recherche · qlora.pdf #1/96].
- Le modèle Guanaco, issu de QLoRA, atteint **99,3 %** de la performance de ChatGPT sur le benchmark Vicuna [ia-recherche · qlora.pdf #1/96].
> *« QLORA … reduces memory usage enough to finetune a 65B parameter model on a single 48GB GPU … QLORA … reaching 99.3 % of the performance level of ChatGPT … requiring 24 hours of finetuning on a single GPU. »*
> [ia-recherche · qlora.pdf #1/96]
> [ia-recherche · qlora.pdf #6/96]

### Techniques supplémentaires de QLoRA
- **NF4** : type de données 4 bits optimisé pour les poids normalement distribués.
- **Double Quantization** : quantisation des constantes de quantification pour réduire davantage la mémoire.
- **Paged Optimizers** : gestion de la mémoire GPU via le paging entre GPU et CPU pour éviter les pics de mémoire.
> *« QLORA introduces a number of innovations to save memory … (a) 4‑bit NormalFloat (NF4) … (b) Double Quantization … (c) Paged Optimizers … »*
> [ia-recherche · qlora.pdf #1/96]

## Résumé des chiffres clés
| Indicateur | Valeur | Source |
|------------|--------|--------|
| Réduction paramètres LoRA | 10 000× | [ia-recherche · lora.pdf #2/94] |
| Réduction mémoire LoRA | 3× | [ia-recherche · lora.pdf #2/94] |
| Pourcentage poids LoRA (7 B LLaMA) | 0,2 % | [ia-recherche · qlora.pdf #12/96] |
| Mémoire gradients LoRA | 567 MB | [ia-recherche · qlora.pdf #12/96] |
| Mémoire paramètres LoRA | 26 MB | [ia-recherche · qlora.pdf #12/96] |
| Mémoire modèle 4‑bits | 5 048 MB | [ia-recherche · qlora.pdf #12/96] |
| Taille modèle finetuné (QLoRA) | 65 B | [ia-recherche · qlora.pdf #1/96] |
| GPU requis (QLoRA) | 48 GB | [ia-recherche · qlora.pdf #1/96] |
| Durée fine‑tuning (QLoRA) | 24 h | [ia-recherche · qlora.pdf #1/96] |
| Performance Guanaco | 99,3 % de ChatGPT | [ia-recherche · qlora.pdf #1/96] |

*Ces extraits proviennent directement des documents de la base de connaissances **ia‑recherche**. Aucun autre détail n’est présent dans les sources consultées.*
