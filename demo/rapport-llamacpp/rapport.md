# Rapport d'analyse — llamacpp-ops-CPU.csv

Rapport produit par `fygo data report` (fygo.dataset 0.1). Les chiffres du tableau sont arrondis à 6 chiffres significatifs ; les valeurs exactes sont dans `rapport.json`, recalculables par `python3 -m fygo data verify rapport.json`.

## Provenance

| Champ | Valeur |
|---|---|
| fichier | /home/compte-dev/experiments/fygo-donnees/demo/entrees/llamacpp-ops-CPU.csv |
| SHA-256 | 2974ec405179f27273ee24b8fe8faa7b6dd715e486e6c6e0304d1b8a4af90008 |
| octets | 3494927 |
| format | csv |
| encodage | utf-8 |
| délimiteur | ',' |
| feuille | — |
| enregistrements (total) | 20408 |
| enregistrements utilisés | 20408 |
| filtres | aucun |
| calculé le | 2026-11-19T20:08:54 |
| empreinte du profil | aaad659885ca05daaf24a436cbaed89cf2b0ef9786fd3e338ecf0a586c5628b8 |

## Colonnes

| Colonne | Type | Compte | Manquants | Distincts | Min | Max | Moyenne | Médiane | Écart-type | Q1 | Q3 | Valeurs fréquentes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| backend_name | texte | 20408 | 0 | 1 | — | — | — | — | — | — | — | CPU (20408) |
| op_name | texte | 20408 | 0 | 114 | — | — | — | — | — | — | — | FLASH_ATTN_EXT (5308), CONV_2D (3144), IM2COL_3D (2051), MUL_MAT (1685), OUT_PROD (1415) |
| op_params | texte | 20408 | 0 | 19179 | — | — | — | — | — | — | — | type=f16,ne_a=[128,2,2,2],v=0 (21), type=f16,ne_a=[128,2,2,2],v=1 (21), type=f16,ne_a=[5,7,11,13],v=0 (21), type=f16,ne_a=[5,7,11,13],v=1 (21), type=f32,ne_a=[128,2,2,2],v=0 (21) |
| test_mode | texte | 20408 | 0 | 1 | — | — | — | — | — | — | — | support (20408) |
| supported | entier | 20408 | 0 | 2 | 0 | 1 | 0.852607 | 1 | 0.354506 | 1 | 1 |  |
| error_message | booleen | 20408 | 0 | 2 | — | — | — | — | — | — | — |  |
| backend_reg_name | texte | 20408 | 0 | 1 | — | — | — | — | — | — | — | CPU (20408) |

Écart-type : échantillon (n − 1). Quartiles : méthode « inclusive » (comme QUARTILE.INCLUS d'un tableur).

## Anomalies

- Doublons de lignes : 219 ligne(s) en trop dans 119 groupe(s) — exemples (n° d'enregistrement) : [[7007, 7009, 7011, 7013, 7015, 7017, 7019, 7021], [7023, 7025, 7027, 7029, 7031, 7033, 7035, 7037], [7039, 7041, 7043, 7045, 7047, 7049, 7051, 7053], [7055, 7057, 7059, 7061, 7063, 7065, 7067, 7069],…
- Colonnes constantes : backend_name, test_mode, backend_reg_name
- Colonnes entièrement vides : aucune

Valeurs aberrantes (règle IQR : hors de [Q1 − 1,5 IQR ; Q3 + 1,5 IQR]) :

| Colonne | Borne basse | Borne haute | Nombre | Exemples (enregistrement : valeur) |
|---|---|---|---|---|
| supported | 1 | 1 | 3008 | 586 : 0, 587 : 0, 588 : 0, 589 : 0, 590 : 0, 591 : 0, 592 : 0, 593 : 0 |

## Agrégation : compte(*), somme(supported), moyenne(supported) par op_name

| op_name | compte(*) | somme(supported) | moyenne(supported) |
|---|---|---|---|
| ABS | 8 | 8 | 1 |
| ACC | 6 | 6 | 1 |
| ADD | 92 | 92 | 1 |
| ADD_ID | 36 | 36 | 1 |
| ARANGE | 2 | 2 | 1 |
| ARGMAX | 7 | 7 | 1 |
| ARGSORT | 98 | 98 | 1 |
| CEIL | 14 | 14 | 1 |
| CLAMP | 6 | 6 | 1 |
| COL2IM_1D | 33 | 33 | 1 |
| CONCAT | 192 | 192 | 1 |
| CONT | 78 | 78 | 1 |
| CONV_2D | 3144 | 2030 | 0.645674 |
| CONV_2D_DW | 8 | 8 | 1 |
| CONV_3D | 276 | 276 | 1 |
| CONV_TRANSPOSE_1D | 116 | 116 | 1 |
| CONV_TRANSPOSE_2D | 8 | 8 | 1 |
| COS | 6 | 6 | 1 |
| COUNT_EQUAL | 2 | 2 | 1 |
| CPY | 598 | 493 | 0.824415 |
| CROSS_ENTROPY_LOSS | 2 | 2 | 1 |
| CROSS_ENTROPY_LOSS_BACK | 2 | 2 | 1 |
| CUMSUM | 15 | 15 | 1 |
| DIAG | 3 | 3 | 1 |
| DIV | 92 | 92 | 1 |
| DSV4_HC_COMB | 11 | 11 | 1 |
| DSV4_HC_POST | 6 | 6 | 1 |
| DSV4_HC_PRE | 18 | 18 | 1 |
| DUP | 10 | 10 | 1 |
| ELU | 8 | 8 | 1 |
| EXP | 8 | 8 | 1 |
| EXPM1 | 8 | 8 | 1 |
| FILL | 4 | 4 | 1 |
| FLASH_ATTN_EXT | 5308 | 5308 | 1 |
| FLOOR | 14 | 14 | 1 |
| GATED_DELTA_NET | 36 | 36 | 1 |
| GATED_LINEAR_ATTN | 4 | 4 | 1 |
| GEGLU | 24 | 24 | 1 |
| GEGLU_ERF | 24 | 24 | 1 |
| GEGLU_QUICK | 24 | 24 | 1 |
| GELU | 8 | 8 | 1 |
| GELU_ERF | 8 | 8 | 1 |
| GELU_QUICK | 8 | 8 | 1 |
| GET_ROWS | 240 | 240 | 1 |
| GET_ROWS_BACK | 60 | 6 | 0.1 |
| GROUP_NORM | 2 | 2 | 1 |
| HARDSIGMOID | 8 | 8 | 1 |
| HARDSWISH | 8 | 8 | 1 |
| IM2COL | 92 | 92 | 1 |
| IM2COL_3D | 2051 | 2051 | 1 |
| L2_NORM | 30 | 30 | 1 |
| LEAKY_RELU | 7 | 7 | 1 |
| LIGHTNING_INDEXER | 156 | 156 | 1 |
| LOG | 6 | 6 | 1 |
| MEAN | 10 | 10 | 1 |
| MUL | 92 | 92 | 1 |
| MUL_MAT | 1685 | 1326 | 0.786944 |
| MUL_MAT_HADAMARD | 32 | 32 | 1 |
| MUL_MAT_ID | 945 | 945 | 1 |
| MUL_MAT_ID_W4A4 | 3 | 3 | 1 |
| MUL_MAT_ID_W4A8 | 3 | 3 | 1 |
| MUL_MAT_W4A4 | 3 | 3 | 1 |
| MUL_MAT_W4A8 | 5 | 5 | 1 |
| NEG | 8 | 8 | 1 |
| NORM | 60 | 60 | 1 |
| OPT_STEP_ADAMW | 1 | 1 | 1 |
| OPT_STEP_SGD | 1 | 1 | 1 |
| OUT_PROD | 1415 | 231 | 0.163251 |
| PAD | 34 | 34 | 1 |
| PAD_REFLECT_1D | 2 | 2 | 1 |
| POOL_1D | 216 | 216 | 1 |
| POOL_2D | 128 | 128 | 1 |
| REGLU | 24 | 24 | 1 |
| RELU | 8 | 8 | 1 |
| REPEAT | 18 | 18 | 1 |
| REPEAT_BACK | 10 | 10 | 1 |
| RMS_NORM | 51 | 51 | 1 |
| RMS_NORM_BACK | 10 | 10 | 1 |
| ROLL | 2 | 2 | 1 |
| ROPE | 470 | 470 | 1 |
| ROPE_BACK | 404 | 404 | 1 |
| ROUND | 14 | 14 | 1 |
| RWKV_WKV6 | 4 | 4 | 1 |
| RWKV_WKV7 | 5 | 5 | 1 |
| SCALE | 4 | 4 | 1 |
| SET | 12 | 12 | 1 |
| SET_ROWS | 727 | 559 | 0.768913 |
| SGN | 8 | 8 | 1 |
| SIGMOID | 8 | 8 | 1 |
| SILU | 8 | 8 | 1 |
| SILU_BACK | 1 | 1 | 1 |
| SIN | 6 | 6 | 1 |
| SOFTPLUS | 8 | 8 | 1 |
| SOFT_MAX | 214 | 214 | 1 |
| SOFT_MAX_BACK | 48 | 24 | 0.5 |
| SOLVE_TRI | 24 | 24 | 1 |
| SQR | 6 | 6 | 1 |
| SQRT | 6 | 6 | 1 |
| SSM_CONV | 45 | 45 | 1 |
| SSM_SCAN | 15 | 15 | 1 |
| STEP | 8 | 8 | 1 |
| SUB | 92 | 92 | 1 |
| SUM | 8 | 8 | 1 |
| SUM_ROWS | 10 | 10 | 1 |
| SWIGLU | 24 | 24 | 1 |
| SWIGLU_CLAMP | 8 | 8 | 1 |
| SWIGLU_OAI | 8 | 8 | 1 |
| TANH | 8 | 8 | 1 |
| TIMESTEP_EMBEDDING | 1 | 1 | 1 |
| TOP_K | 359 | 359 | 1 |
| TRI | 4 | 4 | 1 |
| TRUNC | 14 | 14 | 1 |
| UPSCALE | 22 | 22 | 1 |
| XIELU | 4 | 4 | 1 |

Empreinte du résultat : `e4055a3ccba5055e95e8c8d30474587274d5e3a369d79fb59127026fd584c0ae`

## Graphiques

![Valeurs fréquentes de backend_name](barres_01.svg)
![Valeurs fréquentes de op_name](barres_02.svg)
![Valeurs fréquentes de op_params](barres_03.svg)
![Valeurs fréquentes de test_mode](barres_04.svg)
![Distribution de supported (10 classes)](histogramme_05.svg)
![compte(*) par op_name (30 premiers groupes sur 114)](groupby.svg)
