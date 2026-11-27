# Rapport de quantification GGUF

## 1. Résumé

La quantification GGUF permet de réduire drastiquement la taille des modèles de langage (jusqu'à 11,5× pour Q2_K_S) au prix d'une dégradation de la précision et de la vitesse de génération. Le format Q4_K_M (4,89 bits/poids, 4,58 GiB pour un modèle 8B) offre le meilleur compromis qualité/taille, tandis que Q8_0 (8,50 bits/poids, 7,95 GiB) conserve une précision proche de F16. Les formats K (Q2_K à Q6_K) utilisent des mélanges de quantification adaptative ; les formats IQ (IQ2, IQ3, IQ4) visent une compression encore plus élevée. Tous les chiffres ci-dessous proviennent de benchmarks sur Llama-3.1-8B [inference-locale · quantize-README.md #16/18].

## 2. Méthode

- **Source des données** : extraits de la base `inference-locale`, fichiers `quantize-README.md` (#14/18, #15/18, #16/18) et `gguf-spec.md` (#14/72, #19/72, #26/72).
- **Benchmark de référence** : modèle Llama-3.1-8B en F32 (32,1 GiB) comme référence de taille.
- **Métriques extraites** : bits/poids, taille en GiB, prompt processing t/s @512, text generation t/s @128.
- **Ce qui n'a pas été fait** : aucun benchmark propre n'a été exécuté ; les chiffres sont repris tels quels de la source. Les ratios de compression ont été calculés à partir de la taille F32 de référence (32,1 GiB).

## 3. Résultats

### Tableau récapitulatif des formats GGUF quantifiés

| Format | Bits/poids | Taille (GiB) | Prompt t/s @512 | Gen t/s @128 | Ratio comp. | Source |
|--------|------------|--------------|-----------------|--------------|-------------|--------|
| **Q2_K_S** | 2,9697 | 2,78 | 798,91 ±6,40 | 90,01 ±0,12 | 11,55 | [inference-locale · quantize-README.md #15/18] |
| **Q2_K** | 3,1593 | 2,95 | 784,45 ±7,85 | 79,85 ±0,20 | 10,88 | [inference-locale · quantize-README.md #15/18] |
| **IQ3_XXS** | 3,2548 | 3,04 | 813,88 ±6,53 | 73,95 ±0,20 | 10,56 | [inference-locale · quantize-README.md #14/18] |
| **Q3_K_S** | 3,6429 | 3,41 | 752,17 ±7,94 | 69,84 ±0,18 | 9,41 | [inference-locale · quantize-README.md #15/18] |
| **IQ3_XS** | 3,4977 | 3,27 | 708,71 ±1,26 | 71,67 ±0,54 | 9,82 | [inference-locale · quantize-README.md #14/18] |
| **IQ3_S** | 3,6606 | 3,42 | 798,78 ±8,81 | 69,31 ±0,63 | 9,39 | [inference-locale · quantize-README.md #14/18] |
| **Q3_K_M** | 3,9960 | 3,74 | 783,44 ±9,92 | 71,68 ±0,22 | 8,58 | [inference-locale · quantize-README.md #15/18] |
| **IQ3_M** | 3,7628 | 3,52 | 768,70 ±13,73 | 70,15 ±0,33 | 9,12 | [inference-locale · quantize-README.md #14/18] |
| **Q3_K_L** | 4,2979 | 4,02 | 761,17 ±7,55 | 69,38 ±0,49 | 7,99 | [inference-locale · quantize-README.md #15/18] |
| **Q4_K_S** | 4,6672 | 4,36 | 818,55 ±9,58 | 76,71 ±0,20 | 7,36 | [inference-locale · quantize-README.md #16/18] |
| **IQ4_XS** | 4,4597 | 4,17 | 771,80 ±11,38 | 77,51 ±0,20 | 7,70 | [inference-locale · quantize-README.md #14/18] |
| **IQ4_NL** | 4,6818 | 4,38 | 806,03 ±7,07 | 76,63 ±0,28 | 7,33 | [inference-locale · quantize-README.md #14/18] |
| **Q4_K_M** | 4,8944 | 4,58 | 821,81 ±21,44 | 71,93 ±1,52 | 7,01 | [inference-locale · quantize-README.md #16/18] |
| **Q5_K_S** | 5,5704 | 5,21 | 752,52 ±0,99 | 69,53 ±0,18 | 6,16 | [inference-locale · quantize-README.md #16/18] |
| **Q5_K_M** | 5,7036 | 5,33 | 758,69 ±7,43 | 67,23 ±1,08 | 6,02 | [inference-locale · quantize-README.md #16/18] |
| **Q6_K** | 6,5633 | 6,14 | 812,01 ±10,82 | 58,67 ±3,13 | 5,23 | [inference-locale · quantize-README.md #16/18] |
| **Q8_0** | 8,5008 | 7,95 | 865,09 ±8,30 | 50,93 ±0,08 | 4,04 | [inference-locale · quantize-README.md #16/18] |
| **F16** | 16,0005 | 14,96 | 923,49 ±0,53 | 29,17 ±0,04 | 2,15 | [inference-locale · quantize-README.md #16/18] |

*Note : le ratio de compression est calculé comme 32,1 GiB (F32) / taille du format.*

### Définitions des types GGUF (extrait de la spécification)

Les types de quantification sont définis dans l'énumération `ggml_type` de la spécification GGUF [inference-locale · gguf-spec.md #14/72] :

- **Q2_K** (code 10), **Q3_K** (11), **Q4_K** (12), **Q5_K** (13), **Q6_K** (14), **Q8_K** (15) : familles K-quant avec mélange adaptatif.
- **IQ2_XXS** (16), **IQ2_XS** (17), **IQ3_XXS** (18), **IQ1_S** (19), **IQ4_NL** (20), **IQ3_S** (21), **IQ2_S** (22), **IQ4_XS** (23) : formats ultra-compressés.
- **Q4_0** (2), **Q4_1** (3), **Q5_0** (6), **Q5_1** (7), **Q8_0** (8), **Q8_1** (9) : formats classiques non-K.
- **F16** (1), **F32** (0) : formats pleine précision.

Les métadonnées standardisées incluent un champ `general.type` indiquant le type majoritaire du fichier, avec des valeurs comme `MOSTLY_Q4_K_M = 15`, `MOSTLY_Q6_K = 18`, `MOSTLY_Q8_0 = 7` [inference-locale · gguf-spec.md #26/72].

### Structure du fichier GGUF v3

Un fichier GGUF v3 est structuré en quatre sections [inference-locale · gguf-spec.md #19/72] :
1. **En-tête** (24 octets) : magic number `0x47475546` ("GGUF"), version (3), nombre de tenseurs, nombre de paires clé-valeur.
2. **Métadonnées** : paires clé-valeur auto-descriptives (architecture, hyperparamètres, tokenizer).
3. **Informations des tenseurs** : descripteurs (nom, dimensions, type, décalage).
4. **Données des tenseurs** : poids alignés sur `general.alignment` (par défaut 32 octets).

## 4. Limites

- **Données simulées/reprises** : tous les chiffres de performance (t/s) et de taille sont extraits d'un seul benchmark sur Llama-3.1-8B [inference-locale · quantize-README.md #16/18]. Ils ne sont pas généralisables à d'autres modèles (taille, architecture).
- **Pas de benchmark propre** : aucune mesure n'a été effectuée sur du matériel réel ; les résultats sont tels quels rapportés par la source.
- **Précision non mesurée** : la perte de qualité (perplexité, KLD) n'est pas chiffrée dans les extraits disponibles. La source mentionne que la quantification "may introduce some accuracy loss" [inference-locale · quantize-README.md #1/18], mais aucun chiffre n'est fourni.
- **Taille de référence** : le ratio de compression suppose un modèle F32 de 32,1 GiB (Llama-3.1-8B). Pour un autre modèle, les ratios diffèrent.

## 5. Recommandations

| # | Action | Critère de succès |
|---|--------|-------------------|
| 1 | Utiliser **Q4_K_M** comme format par défaut pour les modèles 7-13B | Taille ≤ 5 GiB et génération ≥ 70 t/s @128 |
| 2 | Utiliser **Q5_K_M** ou **Q6_K** quand la qualité prime sur la taille | Perplexité dans ±5 % de F16 (à mesurer) |
| 3 | Utiliser **Q8_0** pour les tâches critiques (raisonnement, traduction) | Génération ≥ 50 t/s @128 et taille ≤ 8 GiB |
| 4 | Utiliser **Q2_K** ou **IQ3_XXS** uniquement si la mémoire est < 4 GiB | Le modèle charge sans OOM et génération ≥ 70 t/s |
| 5 | Valider chaque format par un benchmark propre sur la cible matérielle | Écart < 10 % par rapport aux chiffres de la source |
