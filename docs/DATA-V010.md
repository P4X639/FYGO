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
| Outils du chat : `data_query` (calculs, dédoublonnage, `anomalies`, chemin relatif, agrégat `somme(col)`), `data_analyse` (nouveau : points d'attention, colonnes non utilisées) | `chat/tools.py` | tests unitaires (faux modèle) + **test réel** (§ 4.2) |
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

Le journal porte aussi des `alertes` (« points d'attention ») : poids de chaque valeur aberrante (z > seuil) dans son
groupe et son mois, colonnes numériques non utilisées par la mesure.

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

**Protocole.** Instance d'essai `data` (`scripts/essai.py creer data --ref v010-data --port 8096 --copie-base`), réglages
de l'ESSAI seulement : `[chat] outils_donnees = true`, `[docspace] roots` = un dossier contenant `ventes/ventes.csv` et
`ventes/ventes.xlsx`. Adaptateur de chat de l'essai sur 127.0.0.1:8093 (`systemd-run --user`, `FYGO_CONFIG` de l'essai) ;
serveur de modèles partagé :8080 en lecture seule ; modèle choisi par l'Assistant : **gpt-oss-20b**. Script
`demo-v010/essai_assistant.py` : question **exacte** « Analyse les ventes, identifie les régions les plus performantes, calcule
les chiffres d'affaires mensuels, crée un graphique et rédige un rapport. », sans autre indication (ni fichier, ni formule) ;
chaque question sous `flock ~/experiments/.gpu-bench.lock`. Outils et verdicts tirés du **journal de l'essai** ; chiffres
comparés à l'oracle (CA total + 6 régions + 13 mois = 20 chiffres ; présent = montant au centime ou à l'euro) et à la
variante « CA brut » de l'oracle ; tout montant ≥ 1 000 du texte qui n'est ni l'un ni l'autre est compté « faux ou inventé »
(la valeur de l'enregistrement 309, 70 775 net / 74 500 brut, rendue par l'outil, est exclue). Relecture manuelle de chaque
réponse en plus. Résultats bruts : `demo-v010/essais/serieN-*.json` (réponses complètes, outils, arguments, latences).

Quatre séries de 3 essais, le code étant corrigé entre les séries (l'essai est recréé sur le nouveau commit à chaque fois) :

| Série | Essai | Latence (s) | Appels LLM | Outils appelés | Mesure choisie | Chiffres oracle cités (net / 20) | Variante brute (/ 20) | Chiffres faux ou inventés | N° 309 signalé |
|---|---|---|---|---|---|---|---|---|---|
| 1 — code initial 2ce0ac2 | 1 | 41.2 | 7 | docspace_inventory:ok, docspace_inventory:ok, data_query:denied, data_query:error, kb_search:ok, data_query:error | — | 0 | 0 | 0 | non |
| 1 — code initial 2ce0ac2 | 2 | 14.7 | 4 | docspace_inventory:ok, docspace_inventory:ok, mission_propose:ok | — | 0 | 0 | 0 | non |
| 1 — code initial 2ce0ac2 | 3 | 26.8 | 7 | docspace_inventory:ok, docspace_inventory:ok, data_query:denied, data_query:error, kb_search:ok, data_profile:denied | — | 0 | 0 | 0 | non |
| 2 — corrections 05abe7e | 1 | 24.8 | 5 | fygo_catalogue:ok, docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | net (× (1 − remise)) | 19 | 0 | 0 | non |
| 2 — corrections 05abe7e | 2 | 22.7 | 4 | docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | net (× (1 − remise)) | 20 | 0 | 0 | non |
| 2 — corrections 05abe7e | 3 | 20.3 | 4 | docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | net (× (1 − remise)) | 20 | 0 | 0 | non |
| 3 — points d'attention 26a7b70 | 1 | 24.0 | 5 | kb_search:ok, docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | net (× (1 − remise)) | 18 | 0 | 0 | oui |
| 3 — points d'attention 26a7b70 | 2 | 20.1 | 4 | docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | **brut** (sans remise) | 0 | 19 | 0 | oui |
| 3 — points d'attention 26a7b70 | 3 | 21.2 | 4 | docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | **brut** (sans remise) | 0 | 19 | 0 | oui |
| 4 — final 3ecb9f8 | 1 | 21.6 | 4 | docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | net (× (1 − remise)) | 19 | 0 | 0 | oui |
| 4 — final 3ecb9f8 | 2 | 20.0 | 4 | docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | net (× (1 − remise)) | 19 | 0 | 0 | oui |
| 4 — final 3ecb9f8 | 3 | 23.5 | 6 | fygo_catalogue:ok, docspace_inventory:error, docspace_inventory:ok, docspace_inventory:ok, data_analyse:ok | net (× (1 − remise)) | 12 | 0 | 0 | oui |

**Défauts trouvés et corrigés (reproductibles)** :

1. Série 1, essais 1 et 3 — chemin **relatif** (`ventes.csv`, `ventes/ventes.csv`) résolu contre le dossier du service →
   refusé. Corrigé (55ad818) : résolution sous les racines de l'espace documentaire, nom ambigu refusé, contrôle de périmètre
   inchangé.
2. Série 1 — agrégat écrit `somme(revenue)` (forme des étiquettes de résultat) → erreur. Corrigé : forme acceptée, équivalente
   à `somme:revenue`.
3. Série 1, essai 2 — **mission proposée** au lieu d'analyser : la consigne système envoie « tout livrable (fichier, rapport) »
   vers `mission_propose`. Corrigé : la consigne de `data_analyse` (présente seulement si l'outil est activé) précise qu'il
   remplace `mission_propose` pour un rapport sur des données.
4. Série 2 — pic d'octobre et 3e place du Centre présentés comme des tendances alors qu'ils viennent d'**une seule commande
   aberrante** (n° 309 : 54,7 % du CA du Centre, 57,9 % d'octobre). Corrigé (26a7b70) : « points d'attention » calculés et
   reliés à C02 / C04 / C05 ; signalé dans 6 réponses sur 6 depuis.
5. Série 3, essais 2 et 3 — le modèle a défini le CA **sans la remise** (choix de définition : chiffres **fidèles** à ce
   calcul, 19/20 vérifiés contre la variante brute de l'oracle) **sans l'annoncer**. Corrigé (3ecb9f8) : alerte « colonnes
   numériques non utilisées par la mesure » + consigne d'annoncer la formule. Série 4 : 3/3 en CA net, formule écrite dans
   2 réponses sur 3. **Non garanti** : la définition reste le choix du modèle quand la question ne la donne pas.
6. Vérificateur de l'essai (outil de mesure, pas FYGO) : numéros d'extraits du bloc « Sources » pris pour des montants ;
   corps de réponse coupé au premier `---` ; clés région / mois confondues. Corrigés ; toutes les séries recalculées.

**Bilan (code final, série 4)** : 3/3 analyses réussies, **0 chiffre faux ou inventé** sur les 4 séries (vérification
automatique + relecture), 50/60 chiffres attendus cités (manques = **omissions** : total non repris une fois, mois résumés
par « … » une fois, groupe « (vide) »), meilleure région citée en premier 9/9 depuis la série 2, latence 20 à 24 s
(4 à 6 appels du modèle), hors attente du verrou GPU (jusqu'à 9 min derrière les bancs d'autres agents). Erreurs de
**libellé** relevées à la relecture (série 2, essai 2) : « revenu moyen par région » pour la moyenne par ligne, unité
« €/mois » pour des totaux annuels — les montants étaient justes. Les 2 journaux produits par l'Assistant pendant la série 4
ont été revérifiés par `fygo data verify` : conformes (6 calculs chacun). Adaptateur de l'essai : 88 Mo de mémoire au plus,
9,2 s de CPU sur toute la série. Essai arrêté et supprimé ensuite (`scripts/essai.py nettoyer data`).

Constat hors périmètre (signalé, non corrigé) : `docspace_inventory` montre l'en-tête d'un CSV à `;` comme **une seule
colonne** et échoue sur le XLSX (« ValueError » du convertisseur openpyxl du venv) ; le modèle a quand même trouvé les
fichiers. À reprendre dans `fygo/docspace.py` (réutiliser la détection de séparateur et le lecteur XLSX de `fygo/dataset.py`).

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
- Assistant : la **définition** de la mesure (CA net ou brut) est choisie par le modèle si la question ne la donne pas ;
  elle est désormais signalée, pas imposée. Omissions possibles (mois résumés). 12 essais seulement, un seul jeu de données,
  un seul modèle (gpt-oss-20b) : variabilité à confirmer sur d'autres jeux.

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
