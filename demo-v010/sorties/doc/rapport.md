# Ventes 2025 (jeu synthétique) — rapport FYGO Data V0.10

_FYGO OS — fygo data analyse + fygo report-doc — produit le 2026-11-20T10:00:00 par fygo.docreport 0.1 ; empreintes des entrées et des sorties dans `manifeste.json`._

## Résumé

Rapport produit en ligne de commande, sans modèle de langage : `fygo data analyse` calcule (journal de calcul vérifiable, chaque chiffre identifié par Cxx), `fygo report-doc` met en page (Markdown, HTML autonome, ODT, manifeste SHA-256). Données entièrement synthétiques (demo-v010/generer_ventes.py, graine 20261120).

Règles : CA = quantite × prix_unitaire × (1 − remise) ; une variable manquante exclut la ligne du CA (comptée) ; doublons exacts retirés ; région ou date manquante → groupe « (vide) ».

## Calculs (journal complet)

Chaque tableau reprend un calcul du journal, avec sa source et son empreinte.

**[C01] Qualité des données (profil de toutes les colonnes) — profil ; calculs ca = quantite * prix_unitaire * (1 - remise) ; mois = mois([date]) ; doublons exacts retirés ; manquants : vides + NA, N/A, null, -**

| colonne | type | compte | manquants | manquants_detail | distincts | min | max | etendue | somme | moyenne | mediane | variance | ecart_type | q1 | q3 | valeurs_frequentes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| commande | texte | 600 | 0 |  | 600 | — | — | — | — | — | — | — | — | — | — | C00001 (1); C00002 (1); C00003 (1); C00004 (1); C00005 (1) |
| date | date | 598 | 2 | « vides » × 2 | 289 | 2025-01-01 | 2025-12-31 | — | — | — | — | — | — | — | — | — |
| produit | texte | 600 | 0 |  | 6 | — | — | — | — | — | — | — | — | — | — | Clavier (112); Souris (108); Écran 27 (103); Station d'accueil (97); Casque (96) |
| region | texte | 597 | 3 | « vides » × 3 | 5 | — | — | — | — | — | — | — | — | — | — | Sud (141); Ouest (134); Nord (131); Est (110); Centre (81) |
| quantite | entier | 595 | 5 | « vides » × 5 | 21 | 1 | 500 | 499 | 6675 | 11.2185 | 10 | 437.535 | 20.9173 | 6 | 15.5 | — |
| prix_unitaire | decimal | 596 | 4 | « NA » × 4 | 18 | 18.52 | 261.45 | 242.93 | 58951.8 | 98.9123 | 62.9 | 6341.31 | 79.6324 | 39.9 | 149 | — |
| remise | decimal | 594 | 6 | « vides » × 6 | 4 | 0 | 0.15 | 0.15 | 29.55 | 0.0497475 | 0.05 | 0.00332624 | 0.0576736 | 0 | 0.1 | — |
| paye | booleen | 600 | 0 |  | 2 | — | — | — | — | — | — | — | — | — | — | — |
| ca | decimal | 585 | 15 | « vides » × 15 | 428 | 18.52 | 70775 | 70756.5 | 638977 | 1092.27 | 586.6 | 9.43402e+06 | 3071.48 | 251.4 | 1343.79 | — |
| mois | texte | 598 | 2 | « vides » × 2 | 12 | — | — | — | — | — | — | — | — | — | — | 2025-09 (58); 2025-06 (53); 2025-08 (53); 2025-10 (53); 2025-01 (51) |

_Données du tableau : `tableau_01.csv`._

Anomalies : 0 ligne(s) en double ; colonnes constantes : aucune ; valeurs aberrantes (IQR) : quantite (1), ca (36).

> Données : ventes.csv — SHA-256 7dfa3e2a5016dfcdea59a527c64abe9288e80ac4757b21e8168875e90a600c93 — 600 enregistrement(s) utilisé(s) sur 612 — empreinte du résultat 4c16b57bf0cd6c5356a4eca1cc1c4029af2ed2d19523a73e9e08edb4ef98206a — fygo.dataset 0.3, calculé le 2026-11-20T11:02:19 ; recalculable par `fygo data verify`.

**[C02] Valeurs aberrantes de ca — anomalies ; calculs ca = quantite * prix_unitaire * (1 - remise) ; mois = mois([date]) ; doublons exacts retirés ; IQR 1,5 et z-score &gt; 3.0 ; manquants : vides + NA, N/A, null, -**

| colonne | valeurs | manquants | iqr_borne_basse | iqr_borne_haute | iqr_compte | moyenne | ecart_type | seuil_z | z_compte | enregistrements_z |
|---|---|---|---|---|---|---|---|---|---|---|
| ca | 585 | 15 | -1387.19 | 2982.38 | 36 | 1092.27 | 3071.48 | 3 | 1 | 309 |

_Données du tableau : `tableau_02.csv`._

> Données : ventes.csv — SHA-256 7dfa3e2a5016dfcdea59a527c64abe9288e80ac4757b21e8168875e90a600c93 — 600 enregistrement(s) utilisé(s) sur 612 — empreinte du résultat ad0b5fba30fd10e92e05d329e2d5b37c8a24d94dd186a8e66d68bb38c38b5202 — fygo.dataset 0.3, calculé le 2026-11-20T11:02:19 ; recalculable par `fygo data verify`.

**[C03] Total de ca — groupby ; par (global) ; somme(ca), compte(ca), moyenne(ca), compte(*) ; calculs ca = quantite * prix_unitaire * (1 - remise) ; mois = mois([date]) ; doublons exacts retirés ; manquants : vides + NA, N/A, null, -**

| somme(ca) | compte(ca) | moyenne(ca) | compte(*) |
|---|---|---|---|
| 638977 | 585 | 1092.27 | 600 |

[texte retiré par précaution]

> Données : ventes.csv — SHA-256 7dfa3e2a5016dfcdea59a527c64abe9288e80ac4757b21e8168875e90a600c93 — 600 enregistrement(s) utilisé(s) sur 612 — empreinte du résultat 8907852d1f54fd6fa7ef33bfe304c3b08e2ff102a322901bdb4960c80d089779 — fygo.dataset 0.3, calculé le 2026-11-20T11:02:19 ; recalculable par `fygo data verify`.

**[C04] ca par region (classement) — groupby ; par region ; somme(ca), compte(ca), moyenne(ca) ; tri somme(ca) desc ; calculs ca = quantite * prix_unitaire * (1 - remise) ; mois = mois([date]) ; doublons exacts retirés ; manquants : vides + NA, N/A, null, -**

| region | somme(ca) | compte(ca) | moyenne(ca) |
|---|---|---|---|
| Nord | 142924 | 129 | 1107.94 |
| Sud | 132751 | 138 | 961.962 |
| Centre | 129324 | 77 | 1679.53 |
| Ouest | 119665 | 131 | 913.476 |
| Est | 110015 | 107 | 1028.18 |
| (vide) | 4298.08 | 3 | 1432.69 |

_Données du tableau : `tableau_04.csv`._

> Données : ventes.csv — SHA-256 7dfa3e2a5016dfcdea59a527c64abe9288e80ac4757b21e8168875e90a600c93 — 600 enregistrement(s) utilisé(s) sur 612 — empreinte du résultat 901326b7e14a96da7e52d91d81ee1a8dcf4dfdac039890e11d65859f5564138f — fygo.dataset 0.3, calculé le 2026-11-20T11:02:19 ; recalculable par `fygo data verify`.

**[C05] ca mensuel — groupby ; par mois ; somme(ca), compte(ca) ; calculs ca = quantite * prix_unitaire * (1 - remise) ; mois = mois([date]) ; doublons exacts retirés ; manquants : vides + NA, N/A, null, -**

| mois | somme(ca) | compte(ca) |
|---|---|---|
| 2025-01 | 59665.6 | 51 |
| 2025-02 | 40366.5 | 50 |
| 2025-03 | 45025.7 | 45 |
| 2025-04 | 55472.6 | 43 |
| 2025-05 | 47248 | 49 |
| 2025-06 | 44778.6 | 52 |
| 2025-07 | 45039.2 | 45 |
| 2025-08 | 47106.1 | 52 |
| 2025-09 | 51665.3 | 55 |
| 2025-10 | 122157 | 52 |
| 2025-11 | 31954.6 | 41 |
| 2025-12 | 44744.6 | 48 |
| (vide) | 3753.09 | 2 |

_Données du tableau : `tableau_05.csv`._

> Données : ventes.csv — SHA-256 7dfa3e2a5016dfcdea59a527c64abe9288e80ac4757b21e8168875e90a600c93 — 600 enregistrement(s) utilisé(s) sur 612 — empreinte du résultat a3c415f5a52e706b107ff71b65e14c09a67297589d6e01b3227773cd6768294c — fygo.dataset 0.3, calculé le 2026-11-20T11:02:19 ; recalculable par `fygo data verify`.

**[C06] ca par region et par mois — pivot ; somme(ca) ; lignes region × colonnes mois ; calculs ca = quantite * prix_unitaire * (1 - remise) ; mois = mois([date]) ; doublons exacts retirés ; manquants : vides + NA, N/A, null, -**

| region | 2025-01 | 2025-02 | 2025-03 | 2025-04 | 2025-05 | 2025-06 | 2025-07 | 2025-08 | 2025-09 | 2025-10 | 2025-11 | 2025-12 | (vide) | (total) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Centre | 5032.69 | 3385.74 | 6886.45 | 4381.6 | 4055.01 | 6803.49 | 4869.75 | 6639.73 | 8584.59 | 76918.3 | 473.1 | 1293.38 | — | 129324 |
| Est | 11579 | 6866.39 | 8044.42 | 18684.6 | 3477.08 | 4820.02 | 11773.5 | 8092.21 | 2356.88 | 14823.2 | 9846.08 | 9651.48 | — | 110015 |
| Nord | 15784.3 | 13731.2 | 11954.8 | 13519 | 16312.1 | 17495.9 | 7887.79 | 11249.9 | 5858.05 | 9207.68 | 3398.88 | 12975.9 | 3548.25 | 142924 |
| Ouest | 13562.9 | 8561.22 | 7380.5 | 12611.9 | 4092.96 | 10049 | 7872.96 | 12562.1 | 10824.3 | 12355.4 | 5964.31 | 13623.1 | 204.84 | 119665 |
| Sud | 13706.7 | 7821.98 | 10759.5 | 6275.47 | 19310.8 | 5610.1 | 12635.1 | 8420.69 | 23196.6 | 8852.51 | 8960.5 | 7200.7 | — | 132751 |
| (vide) | — | — | — | — | — | — | — | 141.55 | 844.83 | — | 3311.7 | — | — | 4298.08 |
| (total) | 59665.6 | 40366.5 | 45025.7 | 55472.6 | 47248 | 44778.6 | 45039.2 | 47106.1 | 51665.3 | 122157 | 31954.6 | 44744.6 | 3753.09 | 638977 |

[texte retiré par précaution]

> Données : ventes.csv — SHA-256 7dfa3e2a5016dfcdea59a527c64abe9288e80ac4757b21e8168875e90a600c93 — 600 enregistrement(s) utilisé(s) sur 612 — empreinte du résultat 65142ae49fd85446a7046143cc9ea0cf1e0e909a17ecf0736e762355b74af5bf — fygo.dataset 0.3, calculé le 2026-11-20T11:02:19 ; recalculable par `fygo data verify`.

> Entrée : analyse/journal.json — SHA-256 94e59cd5fc38e553908d758bc726a4689db3fc3aee84c8eeac65601fdba71dfe — 58342 octets

## CA par région (export CSV du calcul C04)

**analyse/C04.csv**

| region | somme(ca) | compte(ca) | moyenne(ca) |
|---|---|---|---|
| Nord | 142924 | 129 | 1107.94 |
| Sud | 132751 | 138 | 961.962 |
| Centre | 129324 | 77 | 1679.53 |
| Ouest | 119665 | 131 | 913.476 |
| Est | 110015 | 107 | 1028.18 |
| (vide) | 4298.08 | 3 | 1432.69 |

_Données du tableau : `tableau_07.csv`._

> Entrée : analyse/C04.csv — SHA-256 a5da8e4fae544f25f7f30d3a70f4fe459d42e010c19db1013098f3b2c9f9b92a — 278 octets
