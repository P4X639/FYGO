# Rapport d'analyse : LoRA (Low-Rank Adaptation)

**Date : 26 novembre 2026**

## 1. Résumé
LoRA réduit drastiquement les ressources nécessaires au fine-tuning des LLM (10 000× moins de paramètres, 3× moins de VRAM) tout en maintenant une performance équivalente au fine-tuning complet. Cette méthode est particulièrement adaptée aux environnements à mémoire contrainte (comme les 128 Go unifiés de la machine AMD Strix Halo), bien que des limitations subsistent pour le batching multi-tâches et la compatibilité des bibliothèques de quantification sur les GPU non-CUDA.

## 2. Méthode
- **Envisagé** : Adaptation de LoRA pour une machine AMD Strix Halo (128 Go mémoire unifiée, GPU non-CUDA).
- **Simulé** : Analyse des chiffres des papiers fondateurs (GPT-3 175B, LLaMA 7B) pour estimer l'empreinte mémoire.
- **Testé** : Rien. L'étape de vérification indépendante a échoué et aucun test empirique n'a été réalisé sur la cible.
- **Sources** : Extraits de la base `ia-recherche` recopiés dans `sources/` pour vérification locale.

## 3. Résultats
Les chiffres suivants sont extraits des papiers fondateurs et de la base documentaire.

| Indicateur | Valeur | Source |
| :--- | :--- | :--- |
| Réduction paramètres (GPT-3 175B) | 10 000× | [ia-recherche · lora.pdf #2/94] → `sources/lora-pdf-2.txt` |
| Réduction VRAM (GPT-3 175B) | 1,2 TB → 350 GB | [ia-recherche · lora.pdf #19/94] → `sources/lora-pdf-19.txt` |
| Gain throughput (GPT-3 175B) | +25 % | [ia-recherche · lora.pdf #19/94] → `sources/lora-pdf-19.txt` |
| Taille checkpoint (GPT-3 175B) | 350 GB → 35 MB | [ia-recherche · lora.pdf #19/94] → `sources/lora-pdf-19.txt` |
| Mémoire poids LoRA (LLaMA 7B) | 26 MB | [ia-recherche · qlora.pdf #12/96] → `sources/qlora-pdf-12.txt` |
| Mémoire gradients (LLaMA 7B, checkpointing) | 18 MB | [ia-recherche · qlora.pdf #12/96] → `sources/qlora-pdf-12.txt` |

## 4. Limites
- **Batching multi-tâches** : « [passage externe non publié]. » [ia-recherche · lora.pdf #19/94] → `sources/lora-pdf-19.txt`
- **Compatibilité GPU** : Les optimisations comme bitsandbytes (QLoRA) ne sont pas encore portées sur ROCm. [ia-recherche · lora.pdf #18/94] → `[texte retiré par précaution]` [ia-recherche · qlora.pdf #12/96] → `sources/qlora-pdf-12.txt`
- **Capacité mémoire** : Pour GPT-3 175B, même avec LoRA, les 350 GB requis dépassent les 128 GB de la machine cible. [ia-recherche · lora.pdf #19/94] → `sources/lora-pdf-19.txt`
- **Évaluation des biais** : « [passage externe non publié]. » [ia-recherche · qlora.pdf #63/96] → `sources/qlora-pdf-63.txt`

## 5. Recommandations
1. **Utiliser QLoRA (4-bit) pour les modèles > 13B** : Permet de rester sous la limite de 128 Go.
   - *Critère de succès* : Entraînement stable sans erreur OOM (Out of Memory).
2. **Privilégier ROCm pur pour les modèles < 7B ou 13B** : Évite les dépendances CUDA non supportées.
   - *Critère de succès* : Throughput comparable à la référence NVIDIA (± 10 %).
3. **Activer le gradient checkpointing** : Réduit significativement l'empreinte mémoire des gradients.
   - *Critère de succès* : Réduction de la mémoire d'entrée à < 20 MB par séquence.
