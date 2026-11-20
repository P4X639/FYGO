| colonne | type | compte | manquants | manquants_detail | distincts | min | max | etendue | somme | moyenne | mediane | variance | ecart_type | q1 | q3 | valeurs_frequentes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| commande | texte | 612 | 0 |  | 600 | — | — | — | — | — | — | — | — | — | — | C00063 (2); C00238 (2); C00269 (2); C00294 (2); C00318 (2) |
| date | date | 610 | 2 | « vides » × 2 | 289 | 2025-01-01 | 2025-12-31 | — | — | — | — | — | — | — | — | — |
| produit | texte | 612 | 0 |  | 6 | — | — | — | — | — | — | — | — | — | — | Clavier (114); Souris (109); Écran 27 (107); Station d'accueil (99); Casque (97) |
| region | texte | 609 | 3 | « vides » × 3 | 5 | — | — | — | — | — | — | — | — | — | — | Sud (144); Ouest (136); Nord (135); Est (112); Centre (82) |
| quantite | entier | 607 | 5 | « vides » × 5 | 21 | 1 | 500 | 499 | 6772 | 11.1565 | 10 | 429.693 | 20.729 | 5.5 | 15 | — |
| prix_unitaire | decimal | 608 | 4 | « NA » × 4 | 18 | 18.52 | 261.45 | 242.93 | 60545.8 | 99.582 | 62.9 | 6400.02 | 80.0001 | 39.9 | 149 | — |
| remise | decimal | 606 | 6 | « vides » × 6 | 4 | 0 | 0.15 | 0.15 | 30.15 | 0.0497525 | 0.05 | 0.00334291 | 0.0578179 | 0 | 0.1 | — |
| paye | booleen | 612 | 0 |  | 2 | — | — | — | — | — | — | — | — | — | — | — |

Source : ventes.csv — SHA-256 7dfa3e2a5016dfcdea59a527c64abe9288e80ac4757b21e8168875e90a600c93 — 612 enregistrement(s) utilisé(s) sur 612 — opération profil ; manquants : vides + NA, N/A, null, - — empreinte du résultat 4cfefc9803847dee9d55d8c7beb26e18e031f6808207dde11eb201863af290b0

Doublons : 12 ligne(s) en trop ; constantes : aucune ; aberrantes (IQR) : quantite (1)

Marqueurs de valeur manquante reconnus : prix_unitaire : NA × 4
