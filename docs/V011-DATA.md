# V0.11 — Assistant analyste de données (`data_analyse`)

Branche `v011-data` (partie de `main` = V0.10 fusionnée). Objectif : rendre l'outil de chat `data_analyse` exploitable sur
des fichiers « à la française » réels, avec preuves chiffrées. L'outil reste **désactivé par défaut**
(`[chat] outils_donnees = true` pour le proposer au propriétaire). Aucun service, aucun modèle, aucun GPU n'a été utilisé pour
ce chantier : l'essai réel dans le chat reste à faire (voir « Non testé »).

## 1. Mesure avant / après

Trois jeux **synthétiques et indépendants** (graines, colonnes et formats différents ; noms inventés), sous
`evals/data_v011/jeux/`, produits par `evals/data_v011/generer.py` :

| Jeu | Format | Défauts volontaires |
|---|---|---|
| `achats.csv` (84 lignes) | CSV `;`, UTF-8 | montants « 1 234,50 € » (milliers à espace, espace insécable U+00A0, espace fine U+202F), « 980,00 » sans unité, poids « 12 kg » / « 3,5 kg » / « 1 250 kg », dates JJ/MM/AAAA et ISO mélangées, manquants vides / « NA » / « - », 3 doublons exacts, 3 quasi-doublons (montant sans espace, fournisseur en majuscules avec espaces, même date dans l'autre format), colonnes « Montant HT » et « Montant TTC », une valeur aberrante |
| `stocks.xlsx` (63 lignes) | XLSX écrit à la main (zipfile) | dates en numéro de série (style 14) ET en texte (FR et ISO), valeurs numériques ET texte « 1 234,50 € », quantités texte « 1 200 », « NA », « - », en-tête **« montant » répété** (HT / TTC non étiquetés), 2 doublons exacts, 1 quasi-doublon (nombre puis texte) |
| `interventions.json` (59 objets) | liste d'objets | coûts en nombre JSON ou texte « 1 234,50 € », null / clé absente / « NA » / vide, objet imbriqué (`site.ville`), durées en **unités mélangées** (« 1,5 h » / « 45 min »), **aucun relevé en avril** (trou de calendrier), 2 doublons exacts, 2 quasi-doublons (casse, espaces) |

Dix questions (`evals/data_v011/questions.json`) posées comme le fait l'outil du chat (`dataanalyse.analyse`, doublons exacts
retirés). Valeurs attendues : **oracle séparé** `evals/data_v011/oracle.py` — n'importe pas `fygo`, a ses propres lecteurs
CSV / XLSX / JSON et ses propres règles (écrites dans sa docstring) ; résultat dans `attendu.json`. Comparaison valeur par
valeur : `python3 evals/data_v011/mesurer.py` (tolérance 0,005 sur les montants, 0,01 point sur les évolutions).

| Catégorie | Avant (V0.10, `65e45d4`) | Après (V0.11) |
|---|---|---|
| types et unités des colonnes | 4 / 14 | 14 / 14 |
| qualité (lignes, doublons exacts, quasi-doublons) | 0 / 28 | 28 / 28 |
| total et nombre de valeurs de la mesure | 0 / 14 | 14 / 14 |
| regroupements par dimension | 0 / 27 | 27 / 27 |
| séries par mois et par trimestre | 0 / 40 | 40 / 40 |
| évolutions en % (mois, trimestre) | 0 / 34 | 34 / 34 |
| refus explicites, colonnes ambiguës, variantes d'écriture | 0 / 19 | 19 / 19 |
| **Total** | **4 / 176 (2,3 %)** | **176 / 176** |

Détail : `evals/data_v011/mesure-avant.json`, `mesure-apres.json`. Lecture honnête de l'« avant » : sur ces fichiers, la V0.10
**refusait** toute mesure (« la mesure « Montant HT » n'est pas numérique ») — l'outil était inutilisable, pas « presque
juste ». Pire, sur `stocks.xlsx`, `mesure = "montant"` était **accepté en silence** sur la première des deux colonnes
« montant » (HT ou TTC, au hasard de l'ordre des colonnes). Les 4 valeurs justes étaient des types de dates déjà reconnus.

Performance (CPU, sans service, 100 000 lignes FR, analyse complète sans écriture) : 3,5 s et 227 Mo de RSS, contre 2,1 s et
171 Mo pour le chemin V0.10 sur une colonne déjà « propre » (mesure faite pendant la suite de tests, donc majorée). La copie
des cellules d'origine (doublons exacts sur le texte d'origine) explique l'essentiel du surcoût mémoire. Délai du chat : 20 s.

## 2. Corrections (toutes dans `fygo/dataset.py`, `fygo/dataanalyse.py`, `chat/tools.py`)

| Correction | Où | Test (échoue sur la V0.10) |
|---|---|---|
| Nombres FR : milliers espace / U+00A0 / U+202F, « 1.234,50 », virgule ou point décimal ; code à zéros de tête non converti | `parse_number_fr` | `NumberParsingTests.test_french_numbers_units_and_codes` |
| Unités en suffixe (« 12 kg », « 3,5 € ») retirées et **déclarées** (profil : `unite`) ; une seule unité par colonne | `normalize_fr` | `NormalisationTests.test_types_units_and_legacy_unchanged` |
| Unités mélangées (« h » / « min ») : colonne laissée en texte, signalée ; mesure **refusée** en nommant les unités | `normalize_fr`, `analyse` | `test_heterogeneous_units_and_almost_numeric_not_guessed` |
| Colonne presque numérique (≥ 80 %, ≥ 5 valeurs) : signalée avec exemples, jamais convertie à moitié | idem | idem |
| Dates JJ/MM/AAAA (aussi J/M/AAAA, JJ-MM-AAAA, JJ.MM.AAAA) et ISO mélangées → ISO ; ordre jour/mois **supposé** déclaré quand rien ne le prouve | `parse_date_fr`, `normalize_fr` | `test_french_dates` |
| Doublons exacts sur le **texte d'origine** (pas sur les valeurs normalisées) | `Table.brut`, `duplicate_rows` | `test_exact_duplicates_use_original_text_and_quasi_reported` |
| Quasi-doublons (même contenu, écriture différente) : comptés, exemples, **non retirés** | `quasi_duplicates` | idem |
| Filtres en écriture française (« Montant HT >= 1 000,00 », « Date >= 01/02/2025 ») ; filtre enregistré tel que donné | `normalize_filter` | `test_french_filter_value_on_normalised_column` |
| Colonne ambiguë **refusée** : « montant » → « Montant HT », « Montant TTC » ; en-tête répété refusé même s'il est exact (aussi dans une expression) ; casse / accents seuls : acceptés | `resolve_column` | `AmbiguityTests.test_ambiguous_measure_refused_with_candidates`, `test_repeated_header_refused_even_when_exact` |
| Point d'attention « colonnes ambiguës » (même premier mot que la mesure : HT / TTC), « période ambiguë » (autres dates), « variantes d'une dimension » (« Atelier Bresle » / « ATELIER BRESLE ») | `_v011_alerts` | `test_ambiguous_measure…`, `test_dimension_variants_reported` |
| Série **trimestrielle** et **évolution en %** par rapport à la période calendaire immédiatement précédente ; pas d'évolution inventée après un trou (avril absent → mai sans évolution) | `derive`, `analyse` | `TemporalTests.test_monthly_and_quarterly_evolution` |
| `verify` recalcule aussi les valeurs dérivées (parts, évolutions) : une évolution falsifiée est détectée | `dataset.verify` | `test_charts_fit_the_data_and_verify_covers_derived_values` |
| Graphiques : trimestres et séries de moins de 3 mois en barres (pas de courbe à 2 points) ; troncature des barres à 30 **déclarée** dans le titre | `analyse` | `test_two_months_drawn_as_bars`, `test_dimension_chart_truncation_declared` |
| Export `csv-fr` (BOM, « ; », virgule décimale) : `Cxx.fr.csv` à côté de `Cxx.csv` ; `--format csv-fr` | `to_csv_fr` | `test_csv_fr_export` |
| Rapport : colonne « Évolution » (« ↘ −64,0 % » : la flèche évite la neutralisation anti-formule d'un « - » initial) ; chiffres clés : dernière période vs précédente | `render_md` | `test_charts_fit…` |
| Outil du chat : `trimestriel`, `normalisation` (unités), `quasi_doublons` dans la réponse (≤ 9 000 caractères) ; `data_profile` / `data_query` lisent les formats FR ; description et consigne mises à jour | `chat/tools.py` | `ChatDataV011` (2 tests) |
| Les trois jeux contre l'oracle (176 valeurs) | `evals/data_v011` | `OracleCaseTests.test_all_expected_values_match_oracle` |

Compatibilité : la normalisation est portée par l'opération (`"normaliser": true`, enregistrée dans `operation` et donc rejouée
par `verify`). Sans ce drapeau, `fygo.dataset.run` se comporte exactement comme en V0.10 : les résultats et journaux V0.10
restent vérifiables à l'identique. `fygo data analyse` l'active par défaut (`--brut` pour l'ancien comportement) ; les autres
actions CLI l'activent par `--normaliser`. Le cas pratique V0.10 (`demo-v010`, 46 valeurs de l'oracle) reste juste avec la
normalisation active (tests `SalesCaseTests` inchangés et verts).

Sécurité : aucun `eval` / `exec` ajouté (expressions régulières puis `int()` / `float()`), aucune exécution de code généré,
aucune écriture hors du dossier de sortie ; le chemin `py_run` (bwrap, sans réseau, quotas) n'a pas été modifié. Les CSV
exportés restent neutralisés contre l'injection de formules.

## 3. Testé / non testé

- **Testé (unitaire et intégration, sans service)** : 18 tests `tests/test_data_v011.py`, tous en échec sur le code V0.10
  (vérifié par `git stash` du code), tous verts ensuite ; suite complète `python3 -m unittest discover -s tests -t .` verte
  (649 tests, 5 ignorés dans le bac à sable, 314 s). CLI réelle : `fygo data analyse` sur `achats.csv` puis `fygo data verify` → conforme (11 vérifications).
- **Mesuré** : 176 / 176 valeurs de l'oracle sur les trois jeux ; 100 000 lignes en 3,5 s.
- **Non testé** : l'essai **réel dans le chat** avec le modèle (le modèle choisit-il la bonne colonne après un refus
  « ambiguë » ? recopie-t-il les évolutions avec leur identifiant ?) — à faire par le coordinateur ; fichiers réels de
  l'utilisateur ; fichiers non UTF-8 au format FR (cp1252 lu comme avant, non revérifié ici).

## 4. Limites connues

- L'oracle et le code ont été écrits par le même agent à partir de la même spécification : l'indépendance est celle du
  **code** (aucun import, lecteurs distincts), pas celle de l'interprétation. Une règle mal choisie serait juste des deux côtés.
- Pas de conversion d'unités (g → kg, min → h) : refus explicite. Pas d'unité en préfixe (« € 12 »), ni de pourcentage
  converti en fraction (« 12 % » = 12, unité « % »).
- Une colonne mêlant « 1,234 » (milliers à l'anglaise) et « 1.5 » est lue 1,234 et 1,5 : la notation anglaise des milliers
  n'est pas détectée. Les dates américaines MM/JJ ne sont jamais supposées (ordre FR déclaré « supposé » si non prouvé).
- Numéro de série XLSX **sans** style date dans une colonne de dates : reste un nombre (colonne mixte → texte).
- Évolution : uniquement par rapport à la période **immédiatement** précédente ; pas de comparaison sur un an (N / N−1).
- Variantes de dimension signalées, jamais fusionnées ; quasi-doublons signalés, jamais retirés (choix délibéré).
- Similarité des noms de colonnes : mots exacts (« montant » ⊂ « Montant HT ») ; pas de synonymes (« CA » ≠ « chiffre d'affaires »).
- `docspace_inventory` d'un CSV `;` / XLSX (défaut connu de la V0.10) : hors périmètre, non corrigé.

## 5. Reproduire

```
python3 evals/data_v011/generer.py            # régénère les jeux (identiques aux fichiers versionnés)
python3 evals/data_v011/oracle.py > evals/data_v011/attendu.json
python3 evals/data_v011/mesurer.py            # tableau valeur par valeur ; code 0 si tout est juste
python3 -m unittest tests.test_data_v011
```

## 6. Reste à faire

1. Essai réel dans le chat (coordinateur) sur les trois jeux, dont les deux refus « ambiguë » (A2, B2) et « unités » (C2).
2. Comparaison sur un an (N / N−1) et choix explicite de la colonne de date quand il y en a plusieurs.
3. Conversion d'unités opt-in (table fermée g / kg / t, min / h) déclarée dans le journal.
4. Corriger l'inventaire `docspace` des CSV `;` et XLSX.
