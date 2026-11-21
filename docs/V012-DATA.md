# V0.12 — Analyse de données : cas réalistes et livrables traçables

Branche `v012-data` (contient la V0.11). Objectif : valider `data_analyse` sur des cas **réalistes** (ventes sur deux ans,
encodages, fichier volumineux) et produire des livrables **traçables** (CSV, XLSX, PDF) que l'on peut relire et vérifier.
Aucun modèle, aucun GPU, aucun service, aucune installation : bibliothèque standard seule. L'outil du chat reste
désactivé par défaut (`[chat] outils_donnees = true`). L'essai réel dans le chat reste à faire (coordinateur).

## 1. État initial (V0.11, `b0c3132`)

Mesuré sur les nouveaux jeux avant toute correction (`evals/data_v012/mesure-avant.json`) : **637 / 880 (72,4 %)**.
Ce qui était déjà juste : lecture des quatre encodages, nombres et dates français, manquants, doublons exacts,
quasi-doublons, variantes d'écriture, regroupements, statistiques, séries mensuelles / trimestrielles et leurs évolutions.

Ce qui manquait ou était faux :

| Constat | Effet sur un cas réel |
|---|---|
| Pas de comparaison sur un an (N / N−1), pas de série annuelle (limite déclarée en V0.11) | 0 / 237 valeurs N−1 et annuelles |
| Valeurs aberrantes signalées dans l'**ordre du fichier** (5 premières), pas par importance | sur `ventes.csv`, la commande à 54 060 € (prix × 100, z = 58) et les quantités 400 n'apparaissaient pas dans les points d'attention ; on y lisait des commandes normales à z = 3,3 (6 / 6 questions fausses) |
| 520 000 lignes : 40 à 45 s et **1,7 Go** de RSS (fichier lu deux fois, une chaîne par cellule) | hors délai du chat, mémoire partagée avec les modèles |
| Livrables : Markdown, HTML, SVG, CSV seulement | ni classeur, ni PDF ; aucun contrôle des livrables par `verify` |

## 2. Cas (synthétiques, indépendants, fictifs)

`evals/data_v012/generer.py` (graines fixes, n'importe pas `fygo`, aucune donnée personnelle) :

| Jeu | Contenu | Défauts volontaires |
|---|---|---|
| `ventes.csv` (6 283 lignes, UTF-8 avec BOM, « ; ») | ventes 2024–2025 : produit, catégorie, région (accents), canal, quantité, prix « 1 234,50 € », remise « 12,5 % » (vide = aucune), retour oui / non | dates FR et ISO mêlées ; milliers à espace, U+00A0, U+202F ; NA / - / vide ; 3 dates manquantes ; quantité 400 (× 2), prix × 100 ; 25 doublons exacts ; 8 quasi-doublons (dont 2 régions en majuscules) |
| `ventes_utf8.csv`, `ventes_cp1252.csv` (CRLF, « € » = 0x80), `ventes_latin1.csv` (« EUR ») | mêmes enregistrements | résultats attendus **identiques** |
| `releves_magasins.csv` (2 770 lignes) | tickets 2023–2024, horodatage ISO avec heure, montants « 1.234,50 » | août 2023 sans ticket (pas de N−1 pour août 2024), magasin ouvert en avril 2024 |
| volumineux (520 000 lignes, 49 Mo, non versionné) | même schéma que `ventes.csv` | — |

Sept questions (`questions.json`) : CA net calculé `ca = [Quantité] * [Prix unitaire] * (1 - defaut([Remise], 0) / 100)`
filtré `Retour = non` par région et catégorie (×4 encodages), quantités retournées par produit et canal, montant par
magasin et rayon, panier moyen `[Montant TTC] / [Articles]` filtré sur une date FR. Valeurs attendues : **oracle
indépendant** `oracle.py` (n'importe pas `fygo` ; décodage, CSV, nombres, dates, agrégats, N−1, z-score, IQR, quasi-doublons
réécrits ; règles dans sa docstring). Comparaison valeur par valeur : `mesurer.py` (tolérance 0,005 ; 0,01 point en %).

## 3. Mesures avant / après

| Catégorie | Avant (V0.11) | Après (V0.12) |
|---|---|---|
| encodage, types, unités | 22 / 22 | 22 / 22 |
| lignes, doublons, quasi-doublons, mesure manquante par cause, total | 47 / 47 | 47 / 47 |
| statistiques (compte, min, max, somme, moyenne, médiane, écart-type) | 28 / 28 | 28 / 28 |
| regroupements et variantes | 96 / 96 | 96 / 96 |
| séries mois / trimestre et évolution sur la période précédente | 422 / 422 | 422 / 422 |
| **séries annuelles** | 0 / 17 | 17 / 17 |
| **évolutions N / N−1** (mois, trimestre, année) | 0 / 220 | 220 / 220 |
| anomalies (nombre z, bornes et nombre IQR, **les plus fortes signalées**) | 22 / 28 | 28 / 28 |
| **Total** | **637 / 880 (72,4 %)** | **880 / 880** |

Non-régression : V0.11 `evals/data_v011` 176 / 176 ; cas V0.10 (oracle `demo-v010`) inchangé.

**Performance** (520 000 lignes, 49 Mo, CPU, sans service ; processus séparé, RSS maximal ; machine partagée, charge ≈ 2,8) :

| | Temps | RSS max | Justesse (oracle) |
|---|---|---|---|
| V0.11 (3 mesures) | 39,8 – 44,8 s | 1 694 – 1 697 Mo | total juste |
| V0.12 (3 mesures, avec la série annuelle en plus) | 26,0 – 30,4 s | 718 – 723 Mo | total, régions, années justes |

Gains : une seule lecture du fichier (`prepare(table=…)`), une chaîne partagée par valeur répétée d'une colonne
(`_square`), analyse des nombres / dates / types / clés de quasi-doublons une fois par texte distinct, arrêt de la
détection de dates à la première cellule non datée. Limites inchangées (décision) : avec les limites par défaut
(200 000 lignes, 50 Mo) le fichier est **refusé explicitement** (`LimitError`, 0,5 s), de même dans le chat (100 000 lignes,
20 Mo, 20 s). Pour l'analyser : `[data] max_lignes` / `max_octets` en ligne de commande (≈ 30 s, ≈ 720 Mo).
Avec écriture de tous les livrables (29 fichiers dont XLSX 23 Ko et PDF 42 Ko) : 29,2 s, 719 Mo, résultats justes. Mesure : `python3 evals/data_v012/perf.py DOSSIER [N] [--ecrire]`.

## 4. Corrections et ajouts

| Correction | Où | Test (échoue sur la V0.11) |
|---|---|---|
| Évolution **N / N−1** (mois M, trimestre Tn, année) ; référence absente → nulle, jamais inventée ; activée par `"n1": true` dans la dérivation (journaux V0.11 recalculés à l'identique) | `dataanalyse.derive`, `_prev_period` | `SeriesN1Tests` (3) |
| Série **annuelle** (`annee([date])`) ; chiffres clés « dernier mois / trimestre / année vs N−1 » ; colonne « Évolution N−1 » | `analyse`, `key_figures`, `render_md` | idem |
| Graphique en **barres groupées** N−1 / N par mois (`graphique_Cxx_n1.svg`, accessible, déterministe) | `datachart.compare_bars`, `_n1_chart` | `test_compare_chart_is_valid_svg_with_two_series` |
| Valeurs aberrantes du z-score listées par **|z| décroissant** avant la troncature à 50 (opération `"ordre": "ecart"`, rejouée par `verify` ; absente = ordre V0.11) ; liste IQR laissée dans l'ordre du fichier | `dataset.anomalies_rows`, `run` | `OutlierOrderTests` (2) |
| Fichier lu **une** fois ; chaînes partagées ; analyses mises en cache par texte distinct | `dataset._square`, `types_of`, `_values`, `normalize_fr`, `quasi_duplicates`, `prepare` | `LargeFileTests` (2) |
| **Livrables** : `rapport.xlsx`, `rapport.pdf`, `tracabilite.csv`, manifeste `livrables.json` | `fygo/datalivrable.py` (nouveau), `analyse(livrables=True)` | `DeliverableTests` (7) |
| `fygo data verify journal.json` contrôle aussi les livrables du dossier | `dataset.verify_file`, `datalivrable.verify_folder` | `test_files_and_manifest`, `test_missing_deliverable…` |
| Outil du chat : série `annuel`, `evolution_n1_pct`, chemins `xlsx` / `pdf` / `manifeste` ; **réductions déclarées** (`troncature`) pour tenir dans 9 000 caractères avec 24 mois + N−1 | `chat/tools.py` (`_fit_analyse`) | `ChatDataV012` |
| Les 880 valeurs contre l'oracle ; quatre encodages identiques | `evals/data_v012` | `OracleCaseTests` |

16 des 19 tests de `tests/test_data_v012.py` échouent sur le code V0.11 (vérifié par `git stash` de `fygo/` et `chat/`) ;
les 3 autres sont des non-régressions (encodages, indépendance de l'oracle, refus des limites).

## 5. Livrables et traçabilité

Un dossier d'analyse contient : `journal.json` (inchangé : chaque calcul Cxx, opération, lignes retenues / exclues,
empreintes), `rapport.md`, `rapport.html`, graphiques SVG, `Cxx.csv` et `Cxx.fr.csv`, et désormais :

- **`rapport.xlsx`** (zipfile + XML écrits à la main) : « Synthèse » (fichier source, SHA-256 de la source et du
  journal, commande de vérification, chiffres clés, points d'attention), une feuille par calcul (en-tête : formule,
  opération, lignes, empreinte du résultat ; puis les valeurs **exactes**, nombres en cellules numériques au format
  `#,##0.00`), « Traçabilité » (une ligne par calcul : opération, lignes, empreintes ; puis les règles). Empreintes aussi
  dans `docProps/core.xml`. Aucune formule, aucune macro, octets déterministes.
- **`rapport.pdf`** (PDF 1.4 écrit à la main, Helvetica, WinAnsi, flux non compressés) : en-tête de traçabilité,
  chiffres clés, points d'attention, graphiques en barres (classements) et barres groupées N−1 / N tracés en vectoriel,
  tableaux de chaque calcul (60 lignes au plus, renvoi au classeur), page « Traçabilité » (opération, empreinte du
  résultat et des lignes de chaque calcul, règles). Empreintes aussi dans `/Info`. Caractères hors CP1252 translittérés
  (« − » → « - », flèches retirées) : SVG → PDF n'a pas été fait (il faudrait un moteur de rendu SVG).
- **`tracabilite.csv`** : la table de traçabilité, neutralisée contre l'injection de formules.
- **`livrables.json`** : source (chemin, SHA-256), journal (SHA-256), chaque fichier (SHA-256, octets, calculs contenus).

`python3 -m fygo data verify DOSSIER/journal.json` : (1) relit la source et **recalcule** chaque opération et chaque
valeur dérivée (V0.10–V0.11) ; (2) contrôle le manifeste (empreinte du journal et de la source) ; (3) pour chaque
livrable : empreinte, puis **relecture** — XLSX par un lecteur de contrôle (parties requises, types de contenu,
relations, XML bien formé, CRC ZIP ; chaque cellule comparée au journal), PDF par un lecteur de contrôle (en-tête,
`startxref`, chaque entrée xref pointe sur le bon objet, `/Length` de chaque flux, `/Count` des pages ; texte extrait :
chiffres clés, empreintes de chaque calcul, empreintes dans `/Info`), CSV comparés octet à octet au rendu du journal.

Relecture **testée** : classeur relu par deux lecteurs (contrôle + lecteur de données `fygo.dataset`, feuille
« Traçabilité ») ; PDF relu par le lecteur de contrôle et par `pdftotext` / `pdfinfo` / Ghostscript (déjà présents sur
la machine, rien installé : 4 pages A4, texte et métadonnées extraits, rendu sans erreur). Falsifications détectées : un
chiffre du PDF modifié à longueur égale, une cellule du classeur, un livrable supprimé, un décalage xref, un octet
inséré. **Non testé** : ouverture dans Excel / LibreOffice (absents de la machine) — la structure suit SpreadsheetML
(mêmes parties que les classeurs produits par les tableurs), sans garantie d'affichage identique.

Exemple sur `ventes.csv` (CA net) : 9 calculs, 6 graphiques, XLSX 24 Ko (11 feuilles), PDF 44 Ko (4 pages), analyse et
écriture 0,2 s, `verify` 43 vérifications conformes en 1 s. Rapport lisible : chiffres clés « année 2025 vs N−1 (2024) :
1 284 253,99 (+23,3 %) [C08] », « dernier trimestre (2025-T4) vs N−1 : +22,1 % [C07] » ; premier point d'attention : la
commande n° 5235 à 54 060 € (z = 58,2) qui pèse 35 % du CA de septembre 2025.

## 6. Testé / non testé

- **Testé** : 19 tests `tests/test_data_v012.py` ; 880 / 880 valeurs de l'oracle ; 176 / 176 V0.11 ; suite complète
  `python3 -m unittest discover -s tests -t .` verte (750 tests, 5 ignorés dans le bac à sable, 352 s) ; 520 000 lignes mesurées trois fois avant et après ; livrables relus (lecteurs stdlib, poppler, Ghostscript).
- **Simulé** : rien. Les jeux sont synthétiques (fictifs), pas des fichiers réels de l'utilisateur.
- **Non testé** : essai réel dans le chat avec le modèle (le modèle recopie-t-il `evolution_n1_pct` avec son [Cxx] ?
  cite-t-il le chemin du PDF ?) ; ouverture dans un tableur ; fichiers > 1 million de lignes.

## 7. Limites et décision

- Limites de taille **non relevées** par défaut (décision : protéger la mémoire partagée avec les modèles) ; le refus est
  explicite. Au-delà d'environ 1 M de lignes, la conception (tout en mémoire, Python pur) n'est plus adaptée.
- N−1 = même mois / trimestre / année calendaire ; pas de calendrier commercial (semaines ISO, jours ouvrés comparables).
- L'oracle et le code ont été écrits par le même agent : indépendance du **code**, pas de l'interprétation des règles.
- PDF : polices standard non incorporées (Helvetica), pas de balisage d'accessibilité (PDF/UA), pas d'images SVG ;
  tableaux de plus de 60 lignes et tableaux croisés larges renvoyés au classeur.
- Chat : sur deux ans de données, la réponse est réduite (graphiques en noms de fichiers, 13 derniers mois, points
  d'attention abrégés) et la réduction est déclarée ; le rapport, le classeur et le journal restent complets.

**Décision proposée** : intégrer (outil toujours désactivé par défaut), après l'essai réel du coordinateur dans le chat
sur `ventes.csv` (CA net, N / N−1) et `releves_magasins.csv`.

## 8. Reproduire

```
python3 evals/data_v012/generer.py                 # jeux (identiques aux fichiers versionnés)
python3 evals/data_v012/oracle.py > evals/data_v012/attendu.json
python3 evals/data_v012/mesurer.py                 # 880 valeurs ; code 0 si tout est juste
python3 evals/data_v012/perf.py /chemin/de/travail  # 520 000 lignes : temps, mémoire, refus des limites, justesse
python3 -m unittest tests.test_data_v012
```
