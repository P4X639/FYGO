# FYGO Data V0.10 — assistant d'analyse de données local (chantier 3)

Statut : **EXPÉRIMENTAL**, branche `v010-data` (clone `~/experiments/fygo-v010-data`), **non déployé**. Base : V0.9
(`fygo/dataset.py`, `fygo/datachart.py`, `fygo/docreport.py`, outils du chat `data_profile` / `data_query`,
docs/DONNEES.md). Rien n'a été réécrit de ce qui marchait : la V0.10 ajoute ce qui manquait pour un cas réel (« analyse les
ventes… »).

Légende des statuts : **code présent** · **tests unitaires** · **test d'intégration** (plusieurs modules, sans modèle) ·
**test réel** (vrai modèle local, vraie instance d'essai).

## 1. Audit de l'existant (V0.9) et manques constatés

| Besoin du chantier 3 | V0.9 | V0.10 |
|---|---|---|
| Import CSV (séparateur, encodage, virgule décimale), JSON, XLSX en bibliothèque standard | oui (CA-01 à CA-04) | inchangé ; XLSX falsifié → erreur propre (§ 5) |
| Typage entier / décimal (virgule française) / date (ISO, JJ/MM/AAAA, série XLSX) / booléen / texte | oui (CA-05) | inchangé |
| Qualité : manquants (vides + marqueurs), doublons exacts, aberrantes IQR | oui (profil) | + **z-score**, + opération `anomalies` qui **liste les enregistrements** |
| Statistiques, filtres, regroupements, tri, top, pivot | oui | sur **colonnes calculées** |
| **Colonne calculée** (CA = quantité × prix × (1 − remise)) | **non** (limite déclarée) | `--calcul "ca = …"` : analyseur fermé, **aucun eval** |
| **Regroupement par mois** | **non** (courbe par date exacte) | fonctions `mois()`, `trimestre()`, `annee()`, `jour()` |
| **Retrait des doublons** avant calcul | **non** (signalés seulement) | `--dedoublonner` (première occurrence gardée, enregistrements retirés listés) |
| Graphiques SVG accessibles | oui (`datachart`) | réutilisés (barres par région, courbe mensuelle) |
| Rapport synthétique | profil + agrégation | **`fygo data analyse`** : rapport MD + HTML autonome + CSV + SVG |
| Export CSV / JSON / MD | oui | + **HTML** autonome (CSP stricte, aucun script) |
| Traçabilité | provenance + empreintes par résultat, `verify` | + **journal de calcul** : chaque chiffre du rapport porte un identifiant `Cxx` relié à sa formule, ses lignes retenues / exclues (et pourquoi), l'empreinte du fichier ; `verify journal.json` recalcule tout |
| Outils du chat | `data_profile`, `data_query` (désactivés par défaut) | `data_query` + calculs / dédoublonnage / anomalies ; **`data_analyse`** (analyse complète, rapport, graphiques) |
| Exécution de code produit par un modèle | `Guardian.run_python` (bwrap) | **tests ajoutés** : réseau refusé, mémoire, temps, système de fichiers, refus sans bwrap (§ 6) |

## 2. Ce qui a été développé

| Élément | Fichier | Statut |
|---|---|---|
| Colonnes calculées : grammaire fermée `+ - * /`, parenthèses, colonnes (`nom` ou `[nom avec espaces]`), nombres, fonctions `mois annee trimestre jour defaut arrondi abs` ; analyseur à descente récursive + interprète d'arbre ; ≤ 300 caractères, ≤ 60 nœuds, ≤ 8 calculs | `fygo/dataexpr.py` (nouveau) | tests unitaires |
| Intégration : `prepare()` (calculs → typage → filtres → dédoublonnage), `run()` (op. `anomalies`, `colonnes_calculees`, `dedoublonnage` dans le résultat), `describe_op`, export `html`, CLI (`--calcul`, `--dedoublonner`, `--seuil-z`, `anomalies`, `analyse`) ; `verify` accepte un journal | `fygo/dataset.py` (0.2 → 0.3) | tests unitaires + intégration |
| Analyse complète traçable + journal de calcul + rapport MD/HTML + SVG + CSV | `fygo/dataanalyse.py` (nouveau) | tests unitaires + intégration + test réel (§ 4) |
| `report-doc` accepte un `journal.json` comme source `data` | `fygo/docreport.py` (10 lignes) | intégration (`demo-v010/executer.sh`) |
| Outils du chat : `data_query` (calculs, dédoublonnage, `anomalies`), `data_analyse` (nouveau) | `chat/tools.py` | tests unitaires (faux modèle) + **test réel** |
| XLSX à taille déclarée falsifiée → `DataError` (au lieu d'une trace `BadZipFile`) | `fygo/dataset.py` `_xml` | test unitaire |

Compatibilité : sans `calculs` ni `dedoublonner`, l'opération et le résultat ont **exactement** la forme V0.9 (test
`test_previous_results_unchanged`) : les résultats V0.9 restent vérifiables.

### Règle des manquants et des doublons (déclarée dans chaque résultat et dans le journal)

1. **Manquant** = cellule vide ou marqueur `NA`, `N/A`, `null`, `-` (casse ignorée ; configurable `--manquants`).
2. **Colonne calculée** : une variable manquante rend la valeur calculée **manquante** (comme `NULL` en SQL) ; une division par
   zéro aussi. La ligne est **exclue des agrégats de cette mesure** et **comptée par cause** (première variable manquante dans
   l'ordre d'évaluation). `defaut(x, 0)` permet une autre règle explicite.
3. **Doublons** (`--dedoublonner`) : lignes identiques sur toutes les colonnes du fichier (espaces de bord ignorés, après la
   règle 1) ; la **première** occurrence est gardée, les suivantes retirées et listées (numéros d'enregistrement).
4. Valeur de regroupement manquante (région, mois) → groupe `(vide)` (la ligne reste dans le total).

### Journal de calcul (`journal.json`)

Pour chaque calcul `Cxx` : `libelle`, `formule` lisible, `operation` (texte canonique), `filtres`, `colonnes`,
`lignes` = {`fichier`, `retenues`, `exclues_doublons`, `exclues_filtres`, `mesure_manquante` par cause,
`mesure_calculee_sur`, `empreinte_liste`}, `sha256_fichier`, `empreinte_resultat`, `valeurs_cles`, et le **résultat
complet** (provenance, opération exacte, empreinte d'opération). `python3 -m fygo data verify journal.json` relit le fichier,
contrôle son empreinte et **recalcule** chaque `Cxx` ; un chiffre falsifié donne le code 2. Les graphiques sont rattachés à
leur calcul (`graphiques[].calcul`) avec l'empreinte SHA-256 du SVG. Le rapport cite l'identifiant après chaque chiffre
(« ca total : **638 976,82** [C03] »).

Calculs produits par `analyse` : C01 qualité (profil), C02 aberrantes de la mesure (IQR 1,5 et z > 3), C03 total
(somme, comptes, moyenne), C04… classement par dimension (somme, lignes, moyenne, part du total), puis évolution mensuelle
et tableau croisé dimension × mois.

## 3. Cas pratique « ventes » : protocole

- **Jeu synthétique** (`demo-v010/generer_ventes.py`, graine 20261120, sans `fygo`) : 600 commandes de 2025, 6 produits,
  5 régions de poids différents, quantités, prix, remises (fractions), payé (booléen). **Défauts volontaires** : 5 quantités
  vides, 4 prix « NA », 6 remises vides, 3 régions vides, 2 dates vides, 1 quantité aberrante (500), **12 lignes dupliquées
  à l'identique** → 612 lignes. **CSV** à la française (`;`, virgule décimale, JJ/MM/AAAA, `oui`/`non`) et **XLSX écrit à
  la main** (zipfile : nombres, dates en numéro de série style 14, chaînes partagées **et** en ligne, booléens `t="b"`).
  Empreintes : CSV `7dfa3e2a…0c93`, XLSX `27a2ddf4…d733`.
- **Oracle indépendant** (`demo-v010/oracle_ventes.py`, module `csv` + Python pur, n'importe pas `fygo`) : mêmes règles
  (§ 2) implémentées séparément ; quartiles inclusifs codés à la main ; z-score avec écart-type d'échantillon.
- **Comparateur** (`demo-v010/comparer.py`, n'importe pas `fygo`) : 46 chiffres, égalité exacte (entiers, listes,
  classement) ou 1e-9 relatif (montants).

Réponses de l'oracle (extraits) : CA total **638 976,82 €** sur 585 lignes (600 retenues, 12 doublons retirés, CA
manquant : quantité 5, prix 4, remise 6) ; classement **Nord 142 923,79** (22,4 %) > **Sud 132 750,78** > **Centre
129 323,86** > **Ouest 119 665,41** > **Est 110 014,90** > (vide) 4 298,08 ; pic en **octobre 122 157,05** (dû à la commande
aberrante n° 309 : 500 écrans, CA 70 775, z = 22,7 — le Centre doit sa 3e place à cette seule ligne).

## 4. Résultats

### 4.1 Ligne de commande (test d'intégration, `bash demo-v010/executer.sh`)

| Vérification | Résultat |
|---|---|
| `data analyse ventes.csv` vs oracle | **46 / 46 chiffres identiques** (`sorties/comparaison-csv.md`) |
| `data analyse ventes.xlsx` vs oracle | **46 / 46 identiques** (`sorties/comparaison-xlsx.md`) — lecteur XLSX stdlib |
| `data verify journal.json` (CSV, XLSX), `verify` d'un groupby | conforme (code 0) |
| journal avec un chiffre falsifié | **écart détecté** (code 2) |
| `/etc/hostname` ; `--calcul "x = __import__('os')…"` | refusés (hors racine ; caractère non autorisé) |
| exports `ca-par-region.{json,csv,md,html}`, pivot région × produit, impayés par région, barres CA par produit (SVG + JSON vérifiable) | produits |
| `report-doc build` depuis le journal → MD, HTML autonome, ODT, 7 tableaux CSV, manifeste ; `verify --rebuild` | conforme (octets identiques à date déclarée égale) |
| Mesures (CPU, une exécution) | `analyse` CSV 0,07 s / 32 Mo RSS ; XLSX 0,09 s / 34 Mo ; `report-doc` 0,06 s / 30 Mo |

### 4.2 FYGO Assistant avec le vrai modèle local (test réel)

ESSAI_ASSISTANT_RESULTATS

## 5. Lecteur XLSX : robustesse (bibliothèque standard)

Existant V0.9, revérifié : taille de fichier plafonnée ; **bombe ZIP** : somme des tailles décompressées **déclarées**
plafonnée avant lecture (200 Mio par défaut) ; **taille déclarée falsifiée** (nouveau test) : `zipfile` s'arrête à la taille
déclarée puis le CRC échoue → `DataError` propre (avant : trace `BadZipFile` non rattrapée — **défaut corrigé**) ;
**XML** : tout `<!DOCTYPE` / `<!ENTITY` refusé avant analyse (pas d'entité externe ni « billion laughs ») ; macros
(`vbaProject.bin`, `.xlsm`, `.xlsb`) refusées ; formules jamais évaluées (valeur en cache seulement).

## 6. Exécution de code produit par un modèle

- **Chat** : aucun outil d'exécution de code (vérifié par test). L'analyse de données y est **déclarative** : les expressions
  passent par `fygo.dataexpr` (aucun `eval` / `exec` / `compile` / `__import__`, ni `subprocess` / `socket` dans
  `dataset.py`, `dataexpr.py`, `dataanalyse.py` — contrôlé par analyse AST).
- **Agents** (`py_run`) et **espace documentaire** (`--analyze`) : `Guardian.run_python` → bwrap `--unshare-all` (réseau
  coupé), plafond `RLIMIT_AS` (`[guardian] exec_memory_mb`), délai (`exec_timeout_s`) ; sans bwrap et sans dérogation
  explicite : **refus**.
- `tests/test_exec_isolation.py` (8 tests) ; **exécutés hors bac à sable avec le vrai bwrap le 20/11 : 8 / 8 OK** —
  connexion au service de boucle locale de l'hôte, à 1.1.1.1:53 et résolution DNS **toutes refusées** ; 2 Gio alloués sous un
  plafond de 512 Mio → `MemoryError` ; boucle infinie → code 124 en 2 s ; dépôt et `$HOME` invisibles, `/usr` en lecture
  seule ; outil `py_run` d'un agent exécuté dans `/work`. Dans le bac à sable de Claude Code, les 4 tests bwrap sont ignorés
  (bwrap imbriqué impossible) et les 4 autres passent.

## 7. Intégration dans FYGO Chat et le portail

**FYGO Chat (Open WebUI → adaptateur → Assistant)** : rien à ajouter côté interface. Les trois outils `data_*` sont proposés
par le registre `chat/tools.py` au **propriétaire seulement** et **seulement si** `[chat] outils_donnees = true` (défaut :
désactivés, liste d'outils et consigne strictement inchangées). Racines = `[docspace] roots`. `data_analyse` écrit le
rapport dans `var/donnees-analyses/<empreinte>/` (jamais dans l'espace documentaire ; fichier source jamais modifié) et
rend au modèle ≤ 9 000 caractères (3,6 Ko pour le cas pratique). Mise en service = ajouter le réglage dans `fygo.toml` de
production puis redémarrer l'adaptateur — **décision du propriétaire, non faite**.

**Portail** : proposition, non réalisée. Les rapports produits (`rapport.html`) sont déjà autonomes (aucun script, CSP
`default-src 'none'`) : une page `/donnees` en lecture seule (propriétaire) pourrait les lister sous
`var/donnees-analyses/` et les servir tels quels avec un bouton « vérifier » (`dataset.verify`). Conception détaillée :
docs/DONNEES.md § 13 (inchangée). Elle touche fygo-ui (production) : hors de ce chantier.

**Entrées proposées pour `fygo/services.toml`** (non ajoutées : le portail est traité par un autre agent) :

```toml
[[service]]
id = "donnees"
nom = "FYGO Data — analyse de données"
description = "CSV, JSON, XLSX : qualité, statistiques, colonnes calculées, regroupements, tableau croisé, graphiques, rapport traçable (journal de calcul vérifiable)."
categorie = "connaissances"          # pas de catégorie « données » dans fygo/portal.py ; à créer éventuellement
maturite = "experimental"
acces = "proprietaire"
commande = "python3 -m fygo data analyse FICHIER --mesure \"ca = quantite * prix * (1 - remise)\" --dimension region --periode date --dedoublonner --out DOSSIER"
doc = "docs/DATA-V010.md"

[[service]]
id = "documents-produits"
nom = "Documents produits (report-doc)"
description = "Rapport Markdown, HTML autonome et ODT à partir de résultats FYGO ; manifeste SHA-256, reproductible."
categorie = "journaux"
maturite = "experimental"
acces = "proprietaire"
commande = "python3 -m fygo report-doc build SPEC.json --out DOSSIER"
doc = "docs/DONNEES.md"
```

L'outil du chat n'a pas d'entrée propre : il fait partie du service « FYGO Assistant » ; sa description pourrait mentionner
« analyse de données (expérimental, désactivée par défaut) ».

## 8. Limites

- Tout en mémoire (200 000 lignes, 50 Mio ; chat : 100 000 lignes, 20 Mio, 20 s).
- Expressions : arithmétique et 7 fonctions ; pas de condition (`si`), de comparaison, de texte, de jointure.
- La cause d'exclusion comptée est la **première** variable manquante (ordre d'évaluation) : une ligne à deux variables
  manquantes compte une fois.
- `analyse` : jusqu'à 4 dimensions, une mesure, mois seulement (pas de semaine) ; le tableau croisé porte sur la 1re dimension.
- Le rapport arrondit à 2 décimales ; les valeurs exactes sont dans le journal.
- Graphiques : rendu visuel non contrôlé dans un navigateur (SVG validés comme XML seulement).
- `data_analyse` (chat) écrit dans `var/donnees-analyses/` : effet borné à un dossier de FYGO, non nettoyé automatiquement.

## 9. Commandes exactes pour essayer

```bash
cd ~/experiments/fygo-v010-data
bash demo-v010/executer.sh                                   # parcours CLI complet, sorties dans demo-v010/sorties
python3 -m unittest tests.test_data_v010 tests.test_exec_isolation
# à la main (racine autorisée : [data] roots ou [docspace] roots)
python3 -m fygo data analyse F.csv --mesure "ca = quantite * prix_unitaire * (1 - remise)" --dimension region \
    --periode date --dedoublonner --out /tmp/rapport && python3 -m fygo data verify /tmp/rapport/journal.json
python3 -m fygo data groupby F.csv --calcul "ca = quantite * prix_unitaire * (1 - remise)" --calcul "mois = mois(date)" \
    --dedoublonner --by mois --agg somme:ca --format html > ca-mensuel.html
python3 -m fygo data anomalies F.csv --colonne quantite --seuil-z 3 --format md
```

Essai réel de l'Assistant (instance d'essai, jamais la production) : voir § 4.2.
