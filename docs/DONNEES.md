# Assistant d'analyse de données (prototype, branche `donnees`)

Statut : **EXPÉRIMENTAL** — prototype isolé, non mis en service. Module `fygo/dataset.py`, commande `python3 -m fygo data`.

## 1. Critères d'acceptation (fixés avant le développement)

Ces critères ont été écrits et commités **avant** la première ligne de code du module. Le statut de chacun est
tenu à jour en section 8 (testé / non testé).

| N° | Critère | Comment il est vérifié |
|----|---------|------------------------|
| CA-01 | Lire un CSV : séparateur détecté (`,` `;` tabulation `\|`), BOM UTF-8 retiré, encodage UTF-8 sinon CP1252 / Latin-1, déclaré dans la provenance | tests unitaires |
| CA-02 | Lire un JSON « tableau d'objets » et un JSON Lines ; refuser toute autre structure avec un message clair | tests unitaires |
| CA-03 | Lire un XLSX **sans dépendance tierce** (openpyxl absent) : valeurs en cache seulement, **aucune formule évaluée** (les formules sont comptées et signalées), classeur à macros refusé | tests unitaires sur classeurs construits à la main + fichier de démonstration existant |
| CA-04 | Limites strictes, jamais de troncature silencieuse : taille de fichier, lignes, colonnes, longueur de cellule, profondeur JSON, taille décompressée XLSX, délai ; plafond mémoire du processus dans la CLI | tests unitaires (dont un sous-processus pour le plafond mémoire) |
| CA-05 | Typage des colonnes : entier, décimal, date, booléen, texte, vide (types mélangés → texte, avec le détail des types observés) | tests unitaires |
| CA-06 | Profil par colonne : compte, manquants, distincts ; min / max / moyenne / médiane / écart-type / quartiles pour les nombres ; valeurs fréquentes pour le texte — chiffres **vérifiés à la main** dans les tests | tests unitaires à valeurs calculées à la main |
| CA-07 | Anomalies : doublons de lignes, valeurs aberrantes (règle IQR 1,5), colonnes constantes, lignes de largeur incorrecte | tests unitaires |
| CA-08 | Agrégation group-by (une ou plusieurs colonnes) + somme / moyenne / compte / min / max | tests unitaires à valeurs calculées à la main |
| CA-09 | Filtre déclaratif (`colonne opérateur valeur`) **sans `eval` ni `exec`** de texte fourni | tests unitaires + inspection du code (aucun `eval`/`exec`) |
| CA-10 | Provenance de chaque résultat (fichier, SHA-256, enregistrements utilisés, opération exacte) et **recalcul** : `fygo data verify` relit le fichier, contrôle l'empreinte et compare | tests unitaires (conforme / fichier modifié) + démonstration |
| CA-11 | Rapport Markdown + JSON + graphiques SVG sans dépendance, texte échappé | tests unitaires (SVG analysé comme XML, texte hostile échappé) |
| CA-12 | Lecture seulement sous un répertoire autorisé : `..` refusé, lien symbolique refusé, cible hors racine refusée, fichier non régulier refusé | tests unitaires |
| CA-13 | Injection de formules (cellules commençant par `=` `+` `-` `@`, tabulation, retour chariot) neutralisée dans les sorties tabulaires (Markdown, CSV) | tests unitaires |
| CA-14 | CLI `data profile`, `data groupby`, `data report` (+ `data verify`) intégrée à `fygo/__main__.py` sans casser les commandes existantes | tests unitaires de la CLI + suite complète |
| CA-15 | `python3 -m unittest discover -s tests -t .` passe **en entier** | exécution de la suite |
| CA-16 | Démonstration réelle sur un jeu de données public présent sur la machine, sorties conservées dans `demo/`, quelques chiffres **recalculés indépendamment** (autre outil) | démonstration + note de vérification |

## 2. Usage

Les fichiers ne sont lus que sous les **racines autorisées** : `[data] roots` de `fygo.toml` s'il existe, sinon exactement
celles de l'espace documentaire (`[docspace] roots`, par défaut `var/docspace` et `evals/docspace_demo`).

```bash
python3 -m fygo data profile  FICHIER [--feuille NOM] [--filtre "colonne op valeur"]...
python3 -m fygo data groupby  FICHIER --by COL [--by COL2] --agg somme:COL [--agg moyenne:COL] [--agg compte] \
                              [--filtre ...] [--format json|md|csv]
python3 -m fygo data report   FICHIER --out DOSSIER [--by COL --agg ...] [--filtre ...]
python3 -m fygo data verify   RESULTAT.json            # rapport.json ou sortie JSON de profile / groupby ; code 0 = conforme, 2 = écart
```

- Formats : `.csv` `.tsv` `.txt` (séparateur détecté parmi `,` `;` tabulation `|`), `.json` (tableau d'objets ; plusieurs
  objets à la suite → JSON Lines), `.jsonl` / `.ndjson`, `.xlsx` (première feuille, ou `--feuille`).
- Agrégats : `somme`, `moyenne` (colonnes numériques), `compte` (lignes du groupe ; `compte:COL` = valeurs non vides),
  `min`, `max` (nombres, dates ou texte).
- Filtres (ET logique entre `--filtre`) : `=` `!=` `<` `<=` `>` `>=` `contient` `commence_par` `vide` `non_vide`. La comparaison
  suit le type de la colonne (nombre, date ISO ou JJ/MM/AAAA, booléen, sinon texte exact). Une cellule vide ne satisfait
  que `vide` et `!=`.
- Exemples (démonstration, section 7) :
  `python3 -m fygo data groupby demo/entrees/llamacpp-ops-CPU.csv --by op_name --agg compte --filtre "supported = 0" --format csv`
  `python3 -m fygo data profile demo/entrees/ubuntu.csv --filtre "version contient LTS" --filtre "eol >= 2026-11-19"`

Sorties de `report` : `rapport.json` (résultats complets, provenance, empreintes), `rapport.md` (lisible, arrondi à
6 chiffres significatifs), `histogramme_NN.svg` (colonnes numériques, 10 classes, 6 au plus), `barres_NN.svg` (valeurs
fréquentes des colonnes texte, 4 au plus), `groupby.svg` (30 premiers groupes).

## 3. Architecture

`fygo/dataset.py` (bibliothèque standard seulement), une chaîne linéaire :

1. **Périmètre** — `allowed_roots(cfg)` puis `check_path()` : refus de `..`, de tout lien symbolique entre la racine et le
   fichier, de toute cible hors racine, de tout fichier non régulier (FIFO, dossier, périphérique). `read_bytes()` ouvre
   avec `O_NOFOLLOW`, contrôle la taille sur le descripteur ouvert et lit **une seule fois** : l'empreinte SHA-256 porte
   sur les octets exactement analysés.
2. **Lecture** — `detect_format()` (extension + signature ZIP), puis `_read_csv` / `_read_json` / `_read_xlsx`. Tout est
   ramené à une `Table` de cellules **texte**, quel que soit le format (JSON : nombres réécrits par `json.dumps`, `null` → vide,
   objets imbriqués aplatis en `a.b`, listes gardées en texte JSON ; XLSX : valeurs en cache, dates converties en ISO
   d'après le style de la cellule, base 1900 ou 1904).
3. **Typage** — `classify()` par cellule, `column_type()` par colonne : un seul type si toutes les valeurs non vides le
   satisfont (entier ⊂ décimal), sinon `texte` avec le détail `types_observes`. Le typage porte sur **toute** la table,
   avant filtrage (un filtre ne change pas le type d'une colonne).
4. **Opérations déclaratives** — `apply_filters()`, `profile_rows()` (profil + anomalies), `groupby_rows()`.
5. **Résultat vérifiable** — `run(operation)` retourne `provenance` (fichier, chemin, SHA-256, octets, format, encodage,
   délimiteur, feuille, notes de lecture), `operation` (filtres analysés, regroupement, agrégats), `limites`,
   `enregistrements_utilises` (compte, liste — tronquée à 200 — et SHA-256 de la liste complète), `resultat`,
   `empreinte_resultat` (SHA-256 du JSON canonique). `verify()` relit le fichier sous les mêmes racines, compare l'empreinte
   du fichier, celle des enregistrements et celle du résultat recalculé (une falsification du résultat enregistré est aussi détectée).
6. **Sorties** — `neutralize()` / `md_cell()` / `to_csv()` / `bar_svg()` ; `report()` écrit les fichiers avec `O_NOFOLLOW`.

Définitions statistiques : écart-type **échantillon** (n − 1, `statistics.stdev`) ; quartiles par `statistics.quantiles(n=4,
method="inclusive")` (= QUARTILE.INCLUS d'un tableur, = interpolation linéaire par défaut de NumPy) ; médiane exacte ;
sommes d'entiers exactes, de décimaux par `math.fsum` ; aberrantes : hors de [Q1 − 1,5 IQR ; Q3 + 1,5 IQR], calculées si
au moins 4 valeurs ; doublons : lignes identiques après suppression des espaces de bord ; colonne constante : une seule
valeur distincte sur au moins 2 lignes (les vides ne comptent pas). Une agrégation sans aucune valeur donne `null` (pas 0).

## 4. Réutilisation de l'existant

| Brique existante | Réutilisée ? | Comment / pourquoi |
|---|---|---|
| `fygo/docspace.py` | **oui** | Racines autorisées : `allowed_roots()` instancie `DocSpace` pour lire **la même règle et les mêmes défauts** (`[docspace] roots`), sans dupliquer la configuration ; même politique (liens refusés, racines). |
| `fygo/guardian.py` | **oui** | Exception `Denied` (refus de périmètre, homogène avec docspace et le chat) ; plafond `RLIMIT_AS` repris du mécanisme `Guardian._limits` (V0.8) dans `apply_memory_limit()`. |
| `Guardian.run_python` (bwrap) | non, volontairement | Il sert à exécuter du **code non fiable**. Ici aucun code fourni n'est exécuté : l'utilisateur ne fournit que des opérations déclaratives traitées par du code du dépôt. Passer par un bac à sable n'ajouterait que du coût ; il reste la voie pour une analyse libre (`fygo docspace --analyze`). |
| Convertisseur XLSX de docspace (openpyxl dans un venv, sous bwrap) | non | openpyxl absent de l'interpréteur système et `[ingest] converter_python` non garanti ; le lecteur stdlib lit les valeurs en cache sans dépendance ni sous-processus. Les deux coexistent ; à unifier plus tard (section 9). |
| `fygo/skills.py`, `fygo/pipeline.py` | non (pour l'instant) | Ils transforment du texte par un modèle ; l'analyse de données est déterministe. Une skill « résumer un rapport de données » pourra consommer `rapport.json` (section 9). |
| `chat/tools.py` (registre V0.8) | préparé | Le format `run(operation) → résultat JSON` est directement exposable comme outil `read_only` du registre (section 9). Non branché dans ce prototype. |
| `fygo/__main__.py` | **oui** | Sous-commande `data` ajoutée par `dataset.add_parser()` ; traitée **avant** la construction de `System()` (ni base, ni modèles, ni journal ouverts : configuration seule). Les autres commandes sont inchangées. |

## 5. Limites (connues, assumées)

- Défauts : 50 Mio par fichier, 200 000 enregistrements, 500 colonnes, 100 000 caractères par cellule, profondeur JSON 20,
  200 Mio décompressés pour un XLSX, 60 s, plafond mémoire 4 096 Mio (CLI). Réglables dans `[data]` (`max_octets`,
  `max_lignes`, `max_colonnes`, `max_cellule`, `max_profondeur`, `max_decompresse`, `delai_s`, `memoire_mo`).
- Tout tient en mémoire (≈ 200 Mo de RSS pour 200 000 lignes × 5 colonnes, mesuré) : pas de traitement en flux.
- Le délai est vérifié entre les étapes et toutes les 1 000 lignes : une seule opération très longue (décodage JSON d'un
  bloc) n'est pas interrompue en son milieu ; le plafond de taille borne ce cas.
- XLSX : pas de formule évaluée (valeur en cache seulement ; sans cache → vide, signalé) ; cellules fusionnées non
  propagées ; dates reconnues par les formats intégrés 14–22, 45–47 et les formats personnalisés contenant `d` ou `y` ;
  formats horaires seuls (`h:mm`) laissés en nombre ; `.xls`, `.xlsm`, `.xlsb` refusés ; tout le XML d'une feuille est
  chargé (pas de lecture en flux).
- Typage : seuls les vides (et espaces) sont des manquants — `NA`, `null`, `-` en texte ne le sont pas ; décimale à virgule
  acceptée seulement si le séparateur CSV est `;` ou la tabulation ; séparateurs de milliers non reconnus ; un entier à
  zéro de tête (`007`) ou de plus de 30 chiffres est du texte ; dates avec fuseau horaire = texte ; `AAAA-MM` = texte.
- Encodage : UTF-8 (avec ou sans BOM), UTF-16 avec BOM ; sinon CP1252 puis Latin-1 **supposés** (signalé dans la provenance).
- Pas de colonne calculée, de jointure, de tri personnalisé, de percentiles autres que les quartiles.
- Le JSON de sortie garde les valeurs **brutes** (nécessaire au recalcul) : il n'est pas destiné à être ouvert dans un
  tableur ; la neutralisation s'applique aux sorties tabulaires (CSV, Markdown).
- Une course (TOCTOU) entre le contrôle du chemin et l'ouverture reste possible sur un dossier intermédiaire ; `O_NOFOLLOW`
  protège le dernier composant. Acceptable pour des racines dont l'utilisateur est seul propriétaire.
- Le résultat n'est pas journalisé dans la base FYGO (pas de `System()`), choix de prototype : la provenance est dans le
  résultat lui-même.

## 6. Sécurité

| Risque | Mesure | Testé |
|---|---|---|
| Lecture hors périmètre | racines autorisées, `..` refusé, liens refusés, fichiers non réguliers refusés, `O_NOFOLLOW` | oui |
| Exécution de code | aucun `eval` / `exec` / `compile` / `__import__` (contrôlé par analyse AST dans les tests) ; filtres analysés par expressions régulières contre une liste fermée d'opérateurs | oui |
| Formules / macros de tableur | jamais évaluées ; `vbaProject.bin`, `.xlsm`, `.xlsb` refusés | oui |
| XML hostile (entités, « billion laughs ») | `<!DOCTYPE` / `<!ENTITY` refusés avant analyse | oui |
| Bombe ZIP | somme des tailles décompressées déclarées plafonnée avant toute lecture | oui |
| JSON hostile | profondeur plafonnée (y compris la `RecursionError` du décodeur), `NaN` / `Infinity` refusés, entiers géants refusés | oui |
| Épuisement mémoire / temps | limites de taille, lignes, colonnes, cellule ; délai ; `RLIMIT_AS` dans la CLI | oui (plafond mémoire en sous-processus) |
| Injection de formules à la réouverture | cellules texte commençant par `=` `+` `-` `@` tabulation retour chariot préfixées de `'` en CSV et Markdown ; nombres calculés intacts | oui |
| Injection HTML / Markdown / SVG | `html.escape`, `\|` échappé, caractères de contrôle retirés du SVG, SVG validé comme XML | oui |
| Écriture des rapports | dossier de sortie lien symbolique refusé ; fichiers écrits avec `O_NOFOLLOW` et des noms fixes (jamais dérivés des données) | oui (dossier) |
| Falsification d'un résultat | `verify` recalcule et compare les empreintes | oui |

## 7. Démonstration réelle (19/11, exécutée, sorties dans `demo/`)

Reproductible par `bash demo/executer.sh` (racine autorisée limitée à `demo/entrees` par `demo/fygo-demo.toml`).
Jeux de données **publics déjà présents sur la machine**, copiés avec contrôle d'empreinte (`demo/preparer.sh`, non versionnés) :

| Jeu | Origine | Licence | SHA-256 | Taille |
|---|---|---|---|---|
| `ubuntu.csv` | `/usr/share/distro-info/ubuntu.csv` (paquet distro-info-data 2026.10.12) | ISC | `4d885d8e…b560358` | 46 versions, 9 colonnes, 39 lignes courtes |
| `llamacpp-ops-CPU.csv` | `~/upstream/llama.cpp-b12418-src/docs/ops/CPU.csv` | MIT | `2974ec40…4af90008` | 20 408 lignes, 7 colonnes, 3,4 Mo |
| `objectifs.xlsx` | `evals/docspace_demo/` (jeu synthétique du dépôt) | — | `77fbd904…63b6d9d` | 2 feuilles |
| `genere-200k.csv` | `demo/generer-200k.py`, graine 42 (régénéré puis supprimé) | — | `b6c88071…d75f9e` | 200 000 lignes, 6,2 Mo |
| `injection.csv`, `ventes.csv` | écrits pour la démonstration / copie du jeu synthétique | — | — | cellules hostiles / 9 lignes |

Commandes exécutées et résultats (extraits) :

- `data report ubuntu.csv` → `demo/rapport-ubuntu/` : 6 colonnes de dates reconnues (`created` 2004-03-05 → 2026-10-16,
  `release` → 2027-04-22, `eol-legacy` → 2041-04-30), 39 lignes courtes signalées (colonnes `eol-*` absentes avant 6.06 LTS).
- `data profile ubuntu.csv --filtre "version contient LTS" --filtre "eol >= 2026-11-19"` → 3 versions : 22.04, 24.04, 26.04 LTS.
- `data groupby llamacpp-ops-CPU.csv --by supported --agg compte` → 0 : 3 008 ; 1 : 17 400.
- `data groupby … --by op_name --agg compte --filtre "supported = 0" --format csv` → 7 opérations non prises en charge
  (CONV_2D 1 114, OUT_PROD 1 184, MUL_MAT 359, SET_ROWS 168, CPY 105, GET_ROWS_BACK 54, SOFT_MAX_BACK 24).
- `data report llamacpp-ops-CPU.csv --by op_name --agg compte --agg somme:supported --agg moyenne:supported` → 114 groupes, 6 SVG.
- `data profile objectifs.xlsx` → lu **sans openpyxl** : `objectif_trimestre` entier, 3 500 → 5 000, somme 8 500.
- `data verify` sur 5 résultats intacts → **conforme** (code 0) ; sur `ventes-groupby-falsifie.json` (un chiffre modifié
  à la main : 500 → 501) → **écart détecté** (code 2).
- Refus constatés (code 1) : `/etc/hostname` (hors racine), lien symbolique vers `/etc/hostname`, chemin avec `..`.
- `injection.csv` : `=HYPERLINK(…)`, `@SUM(1+1)`, `+33`, `-cmd` ressortent préfixés de `'` en CSV et en Markdown.

**Vérification indépendante** (`demo/verification_independante.sh` → `verification_independante.txt`, awk et SQLite, sans
importer `fygo` ; `demo/comparer.py` → `comparaison.txt` extrait les mêmes chiffres des sorties de `fygo data`) :

| Chiffre | `fygo data` | Calcul indépendant | Accord |
|---|---|---|---|
| ops : lignes, somme(supported) | 20 408 ; 17 400 | awk 20 408 ; SQLite 17 400 | oui |
| ops : supported = 0 / 1 | 3 008 / 17 400 | awk 3 008 / 17 400 | oui |
| ops : 7 comptes de non prises en charge par op_name | voir ci-dessus | awk : identiques | oui |
| ops : moyenne(supported) | 0.8526068208545668 | SQLite 0.8526068208545668 | oui (identique) |
| ops : écart-type (n − 1) | 0.3545061184111098 | SQLite + formule Σx² : 0.35450611841110985 | oui (écart 5·10⁻¹⁷, arrondi de la formule naïve) |
| ops : groupes op_name, 3 premiers (compte, somme, moyenne) | 114 ; ABS 8/8/1.0, ACC 6/6/1.0, ADD 92/92/1.0 | SQLite : identiques | oui |
| ubuntu : min(created), max(release), max(eol-legacy) | 2004-03-05, 2027-04-22, 2041-04-30 | SQLite : identiques | oui |
| ubuntu : eol-server renseigné ; lignes courtes | 11 ; 39 | awk 11 ; 39 | oui |
| ubuntu : LTS encore maintenues au 19/11/2026 | 22.04, 24.04, 26.04 | SQLite : identiques | oui |
| 200 k : moyenne(valeur) et compte par groupe (5 groupes) | A 100.024 / 40 144 … E 100.039 / 39 878 | awk (LC_ALL=C) : identiques | oui |
| ventes : somme(unites) Nord / Sud | 500 / 340 | à la main : 120+40+130+60+150 ; 80+55+95+110 | oui |

Piège rencontré et corrigé dans le script : en locale française, awk lit `100.5` comme `100` (virgule décimale) ; le
premier essai donnait des moyennes fausses (≈ 99,5) — `LC_ALL=C` est désormais imposé. Les tests unitaires, eux, comparent
à des valeurs **calculées à la main** (série 2 4 4 4 5 5 7 9 : moyenne 5, médiane 4,5, Q1 4, Q3 5,5, écart-type √(32/7),
bornes IQR 1,75 / 7,75).

Mesures (CPU, une exécution, `/usr/bin/time`) : `profile` 20 408 lignes 0,18 s (≈ 60 Mo de RSS) ; `report` 20 408 lignes
0,33 s ; `profile` 200 000 lignes × 5 colonnes **1,25 s, 201 Mo de RSS** ; `groupby` 200 000 lignes 1,1 s, 134 Mo.
200 001 lignes → refus explicite (`plus de 200000 lignes de données`). Aucun GPU utilisé.

## 8. Statut des critères d'acceptation

| N° | Statut | Preuve |
|----|--------|--------|
| CA-01 | **testé** | `CsvTests` (virgule, `;` + décimale à virgule, tabulation, `\|`, BOM UTF-8, UTF-16, CP1252, lignes courtes/longues, en-têtes en double, champ multiligne) ; démonstration ubuntu.csv |
| CA-02 | **testé** | `JsonTests` (tableau, JSON Lines, imbrication aplatie, structures refusées, `NaN` refusé) |
| CA-03 | **testé** | `XlsxTests` (chaînes partagées, en ligne, booléens, erreurs, dates 1900/1904, formats personnalisés, 3 formules non évaluées dont une sans cache, feuille choisie, macros, DOCTYPE, mal formés) + `objectifs.xlsx` réel. **Non testé** : classeurs produits par Excel / LibreOffice récents de grande taille (aucun sur la machine) |
| CA-04 | **testé** | `LimitTests` (taille, lignes, colonnes CSV/JSON, cellule, délai, configuration, plafond mémoire en sous-processus : `MemoryError` à 300 Mo), `test_decompressed_size_limit`, `test_extreme_depth_no_crash` ; 200 001 lignes refusées en démonstration |
| CA-05 | **testé** | `TypingTests` (25 cas de cellules, 6 cas de colonnes) |
| CA-06 | **testé** | `ProfileTests` (valeurs calculées à la main, détail en commentaire) ; démonstration recoupée par SQLite |
| CA-07 | **testé** | doublons (enregistrements 3 et 10), aberrantes IQR, constantes, colonnes vides, lignes courtes |
| CA-08 | **testé** | `GroupFilterTests` (5 agrégats, regroupement à 2 colonnes, vides ignorés comptés, erreurs) ; démonstration recoupée par awk / SQLite |
| CA-09 | **testé** | 10 filtres avec résultats attendus, refus d'expressions arbitraires ; absence d'appel `eval`/`exec`/`compile`/`__import__` vérifiée par analyse AST |
| CA-10 | **testé** | `VerifyTests` (conforme, résultat falsifié, fichier modifié, racines respectées) ; démonstration (5 conformes, 1 falsifié détecté) |
| CA-11 | **testé** | `OutputTests.test_report`, `test_svg_escaped_and_valid` (SVG relus comme XML) ; 3 rapports réels dans `demo/`. **Non testé** : rendu visuel des SVG dans un navigateur (aucun outil de rendu dans le bac à sable) |
| CA-12 | **testé** | `PathTests` (hors racine, `..`, lien sortant, lien interne, dossier lié, FIFO, dossier, absent, lien au-dessus de la racine accepté) ; refus réels en démonstration |
| CA-13 | **testé** | `test_neutralize`, `test_report` ; `demo/injection-neutralisee.csv`, `demo/rapport-injection/rapport.md` |
| CA-14 | **testé** | `CliTests` (profile, groupby json/csv, report, verify 0/2, refus propres, commandes existantes listées) |
| CA-15 | **testé** | suite complète : 378 tests, OK (1 ignoré, préexistant) — 321 avant + 57 nouveaux |
| CA-16 | **testé** | section 7 |

## 9. Prochaines étapes (non faites)

1. **Outil du chat avec confirmation** (registre `chat/tools.py`) : `data_profile` et `data_groupby` en `read_only`
   (aucun effet) réservés au propriétaire comme `docspace_inventory`, racines = celles de docspace ; `data_report` en
   **proposition** (`proposes=True`) car il écrit des fichiers — exécuté seulement au « oui ». Le modèle reçoit le résultat
   avec son empreinte et doit citer fichier + SHA-256 ; un test vérifiera qu'un chiffre cité par le modèle figure bien dans
   le résultat.
2. **Page web en lecture seule** dans fygo-ui : liste des `rapport.json` d'un dossier autorisé, affichage du Markdown et
   des SVG (servis avec `Content-Type: image/svg+xml` et une CSP sans script), bouton « vérifier » qui appelle `verify`.
3. Journaliser chaque opération dans la base (`store.event("data_…")`, comme docspace) une fois branché dans `System`.
4. Unifier la lecture XLSX de docspace (openpyxl dans un venv) et ce lecteur stdlib, après comparaison sur des classeurs réels.
5. Lecture en flux (CSV) pour dépasser 200 000 lignes sans tout charger ; percentiles configurables ; colonnes calculées
   déclaratives (sans `eval`).
6. Une skill « commenter un rapport de données » qui ne lit que `rapport.json` et doit citer les empreintes.

---

# V0.9 — de prototype à fonctionnalité exploitable (branche `donnees2`)

Statut : **EXPÉRIMENTAL**, développement isolé (clone `~/experiments/fygo-donnees2`), aucun déploiement.

## 10. Critères d'acceptation V0.9 (écrits et commités AVANT le code)

Objectif 1 — `fygo data` exploitable :

| N° | Critère | Vérification prévue |
|----|---------|---------------------|
| CB-01 | `profile --format md` et `--format csv` produisent réellement du Markdown / CSV (défaut : le prototype sortait du JSON quel que soit `--format`) ; toutes les opérations acceptent `--format json\|md\|csv` | tests CLI |
| CB-02 | Valeurs manquantes **configurables** (`--manquants "NA,null,N/A,-"`, `[data] manquants`, défaut : vides + `NA` `N/A` `null` `-`, insensible à la casse) ; chaque marqueur reconnu est **compté par colonne et par marqueur** dans le profil ; `--manquants ""` = seuls les vides ; la liste fait partie de l'opération (recalcul identique par `verify`) | tests sur jeu synthétique à réponses connues |
| CB-03 | Statistiques descriptives par colonne numérique : compte, manquants, distincts, min, max, étendue, somme, moyenne, médiane, variance et écart-type (n − 1), Q1, Q3 | tests à valeurs analytiques + SQLite |
| CB-04 | Agrégations : plusieurs colonnes de regroupement, plusieurs fonctions ; ajout de `mediane`, `ecart_type`, `variance`, `distincts` ; agrégation **globale** sans `--by` | tests à valeurs analytiques + SQLite |
| CB-05 | Tri (`--tri COL` / `--tri COL:desc`, plusieurs clés, typé : nombres, dates, texte ; vides toujours en dernier) et `--top N` sur les résultats d'agrégation et sur les enregistrements (`data rows`, choix de colonnes `--colonne`) ; égalités départagées par l'ordre d'origine (stable, documenté) | tests à réponses connues |
| CB-06 | Tableau croisé simple (`data pivot --lignes COL --colonnes COL --agg f:COL`) avec totaux de ligne et de colonne **recalculés sur les membres** (pas sommés), plafond de colonnes explicite | tests à réponses connues + SQLite |
| CB-07 | Graphiques SVG sans dépendance : histogramme, barres, courbe temporelle (axe de dates), nuage de points ; **accessibles** : `role="img"`, `<title>` et `<desc>` reliés par `aria-labelledby`, axes titrés et gradués, texte hostile échappé ; SVG valide (analysé comme XML) ; mêmes données → mêmes octets | tests (XML, attributs, échappement, déterminisme) |
| CB-08 | Export des résultats en CSV / JSON / Markdown pour **toutes** les opérations (profil, agrégation, enregistrements, tableau croisé) ; cellules texte neutralisées contre l'injection de formules (`=` `+` `-` `@` tabulation retour chariot) en CSV et Markdown ; nombres calculés intacts | tests |
| CB-09 | Traçabilité : chaque résultat (y compris graphique) porte provenance (fichier, SHA-256, format, encodage), opération exacte (filtres, manquants, tri, top…), empreinte de l'opération et du résultat ; `data verify` recalcule toutes les nouvelles opérations et détecte une falsification | tests |
| CB-10 | **Jeux synthétiques à réponses connues**, générés de façon déterministe (graine fixe) par un générateur **indépendant du module** : manquants, doublons, aberrants, dates (ISO et JJ/MM/AAAA), décimales à virgule, encodages (UTF-8 BOM, CP1252, UTF-16), JSON, XLSX écrit en bibliothèque standard ; réponses attendues **calculées analytiquement** à partir de la construction (formules fermées), jamais en appelant `fygo.dataset` | tests qui comparent le module aux réponses connues |
| CB-11 | **Vérification indépendante** : les mêmes chiffres recalculés par SQLite (`sqlite3` en mémoire, chargé par le module `csv` seul) concordent avec le module (égalité exacte pour les entiers, 1e-9 relatif pour les décimaux) | tests |

Outil du chat :

| N° | Critère | Vérification prévue |
|----|---------|---------------------|
| CB-12 | Outils `data_profile` et `data_query` (agrégation, enregistrements, tableau croisé) au registre `chat/tools.py`, `read_only`, **propriétaire seul**, **désactivés par défaut** (réglage `[chat] outils_donnees = true` requis) : sans le réglage, la liste d'outils et la consigne du chat sont **inchangées** | tests (registre, outils proposés avec / sans réglage) |
| CB-13 | Lecture limitée aux **racines de l'espace documentaire** (`[docspace] roots`), refus hors racine / lien / `..` ; aucune exécution de code (paramètres déclaratifs seulement) ; sorties **bornées** (lignes et caractères) avec troncature **déclarée** ; limites de lecture réduites pour le chat ; empreinte SHA-256 du fichier et du résultat rendues au modèle | tests |

Objectif 2 — documents produits (phase 4.E) :

| N° | Critère | Vérification prévue |
|----|---------|---------------------|
| CB-14 | `python3 -m fygo report-doc build SPEC.json --out DOSSIER` : rapport structuré (titre, sections, paragraphes, tableaux, graphiques, sources) à partir de résultats FYGO (`fygo data`, mesures CSV/JSON, résultats de mission exportés en JSON) ; formats **ouverts** : Markdown + SVG, HTML **autonome** (SVG en ligne, aucun script, aucune ressource externe, CSP stricte), CSV et JSON des tableaux, ODT si faisable en bibliothèque standard | tests (contenu, absence de `<script>`, de `http`, ODT lisible comme ZIP + XML) |
| CB-15 | Manifeste : empreinte SHA-256 de chaque entrée et de chaque sortie, horodatage **déclaré** (`--date` ou `SOURCE_DATE_EPOCH`, sinon l'heure courante, consignée) ; **reproductibilité** : même entrée + même date déclarée → mêmes octets pour tous les fichiers ; `report-doc verify DOSSIER` contrôle entrées et sorties | tests (deux générations comparées octet par octet, falsification détectée) |
| CB-16 | Texte venu des données échappé dans toutes les sorties (HTML, Markdown, SVG, XML de l'ODT) et neutralisé en CSV | tests avec texte hostile |

Transversal :

| N° | Critère | Vérification prévue |
|----|---------|---------------------|
| CB-17 | Suite complète `python3 -m unittest discover -s tests -t .` verte ; commandes existantes inchangées ; aucun service, réseau, GPU, installation | exécution |
| CB-18 | Démonstration réelle dans `demo-v09/` (script reproductible, sorties conservées, chiffres recoupés par SQLite) | démonstration |
| CB-19 | Page web en lecture seule : **seulement si simple**, sinon conception documentée | décision documentée |

## 11. Usage V0.9

```bash
python3 -m fygo data profile FICHIER [--format json|md|csv] [--manquants "NA,null,-"] [--filtre ...]
python3 -m fygo data groupby FICHIER [--by COL]... --agg f:COL... [--tri COL[:desc]]... [--top N] [--format ...]   # sans --by : global
python3 -m fygo data rows    FICHIER [--colonne COL]... [--tri COL[:desc]]... [--top N] [--format ...]
python3 -m fygo data pivot   FICHIER --lignes COL --colonnes COL [--agg f:COL] [--format ...]
python3 -m fygo data chart   FICHIER --genre histogramme|barres|courbe|nuage --x COL [--y COL] [--agg f:COL] [--classes N] [--top N] [--out g.svg]
python3 -m fygo data report  FICHIER --out DOSSIER [--by COL --agg ...] [--manquants ...]
python3 -m fygo data verify  RESULTAT.json
python3 -m fygo report-doc build SPEC.json --out DOSSIER [--date AAAA-MM-JJTHH:MM:SS] [--formats md,html,odt]
python3 -m fygo report-doc verify DOSSIER [--rebuild]
```

- **Agrégats** : `somme`, `moyenne`, `compte` (`compte` seul = lignes), `min`, `max`, `mediane`, `ecart_type` et `variance`
  (échantillon, n − 1 ; `null` sous 2 valeurs), `distincts` (valeurs non vides distinctes, typées).
- **Manquants** : cellules vides + marqueurs (défaut `NA`, `N/A`, `null`, `-`, casse et espaces de bord ignorés ; `[data] manquants`
  ou `--manquants`). Profil : `manquants_detail` = {vides, marqueur : nombre} ; tout résultat : `manquants_marques` par colonne.
- **Tri** : typé par colonne (nombres, dates ISO ou JJ/MM/AAAA, sinon texte), vides toujours en dernier, stable (égalités dans
  l'ordre d'origine). Pour `groupby`, la clé est un nom de colonne du résultat, ex. `--tri "somme(unites):desc"`. `rows` peut trier
  sur une colonne non rendue. Les groupes et colonnes de tableau croisé sont rangés : nombres, dates (chronologique), texte, vides.
- **Tableau croisé** : cellule sans enregistrement = 0 pour `compte` / `distincts`, `null` sinon ; une cellule dont toutes les
  valeurs sont manquantes = `null` (comme SQL). Totaux recalculés sur les membres. Plafond `[data] max_colonnes_pivot` (50).
- **Graphiques** (`fygo/datachart.py`) : `role="img"`, `<title>`/`<desc>` reliés par `aria-labelledby` (la description cite la
  source, son SHA-256 et le nombre d'enregistrements), axes titrés et gradués (graduations 1-2-2,5-5), `<title>` par barre et par
  point (≤ 400 points sur une courbe, ≤ 1 000 sur un nuage), octets déterministes. `chart --out g.svg` écrit aussi `g.json`
  (série vérifiable). Plafond `[data] max_points` (20 000).
- **Rapport** (`data report`) : profil, agrégation facultative, jusqu'à 6 histogrammes, 4 barres, 1 courbe (première date ×
  premier nombre), 1 nuage (deux premiers nombres) ; chaque série est dans `rapport.json` → `graphiques_resultats` et revérifiée.
- **Traçabilité** : `empreinte_operation` (SHA-256 du JSON canonique de l'opération : filtres, manquants, tri, top…) en plus des
  empreintes du fichier, des enregistrements et du résultat ; `verify` détecte une opération ou un résultat modifiés.
- **Compatibilité** : les résultats `groupby` du prototype 0.1 restent vérifiables (manquants = vides seulement) ; les résultats
  `profil` 0.1 ne le sont plus à l'identique (nouveaux champs : étendue, variance, détail des manquants) → les régénérer.

### Outil du chat (expérimental, désactivé par défaut)

`data_profile` et `data_query` (`chat/tools.py`) : activés **seulement** si `[chat] outils_donnees = true` (booléen) **et** pour le
propriétaire. Racines = `[docspace] roots` (jamais `[data] roots`). Limites réduites : 20 Mio, 100 000 lignes, 20 s ; délai de
l'outil 60 s ; sortie ≤ 50 lignes et ≤ 9 000 caractères, troncature déclarée dans `troncature` (jamais de JSON coupé). Le modèle
reçoit fichier, SHA-256, opération lisible, empreinte du résultat et la consigne de citer la source. Paramètres déclaratifs
validés (listes de 10 textes au plus, `top` 1 à 1 000, opérations `groupby` / `lignes` / `pivot`) ; aucune exécution de code.
Sans le réglage : registre, liste d'outils et consigne système identiques à la V0.8 (testé).

### Documents produits (`fygo/docreport.py`, phase 4.E)

Spécification JSON : `titre`, `auteur`, `resume`, `sections[]` (`titre`, `texte`, `source` = `{"type": "data"|"mission"|"csv"|"json",
"fichier": chemin relatif}`). Entrées **sous le dossier de la spécification** seulement (ni `..`, ni absolu, ni lien). Sorties :
`rapport.md` + `graphique_NN.svg`, `rapport.html` (autonome : CSS et SVG en ligne, aucun `<script>`, aucun `src`/`href`, CSP
`default-src 'none'`), `rapport.odt` (ODF 1.2 écrit en bibliothèque standard : titres, paragraphes, tableaux typés `float`,
SVG intégrés dans `Pictures/`), `tableau_NN.csv` (complets, neutralisés ; le document tronque à 500 lignes en le disant),
`document.json` (modèle), `manifeste.json` (SHA-256 de la spécification, des entrées et des sorties, horodatage et son origine).
Horodatage : `--date`, sinon `SOURCE_DATE_EPOCH`, sinon l'horloge (alors `"reproductible": false`). `verify --rebuild` régénère
et compare octet pour octet. Historique de mission : sortie de `fygo mission --history N` enregistrée en JSON.

## 12. Démonstration V0.9 (20/11, exécutée, `demo-v09/`)

`bash demo-v09/executer.sh` (racine limitée à `demo-v09/entrees`, régénérée ; entrées non versionnées) :

- entrées : 6 fichiers synthétiques (`tests/data_synth.py`, même contenu logique : CSV UTF-8 BOM « , », CSV CP1252 « ; » à
  décimales à virgule et dates JJ/MM/AAAA, TSV UTF-16, JSON, JSON Lines, XLSX écrit en stdlib) + `ubuntu.csv`
  (`/usr/share/distro-info`, ISC) ; empreintes dans `sorties/entrees.sha256` ;
- **48 comparaisons, 0 écart** (`sorties/comparaison.txt`, `comparer.py` n'importe pas `fygo`) : pour les 6 formats, somme
  1 071, détail des manquants {vides 12, NA 12, null 6, - 6}, variance, somme des prix 1 368,75, 5 doublons, 2 aberrantes ;
  agrégation globale contre SQLite (compte, somme, moyenne, médiane 5, variance et écart-type par Σx², 4 villes) ; tableau
  croisé contre SQLite et réponses connues ; top 3 = enregistrements 51, 1, 2 ; compte par date ;
- **16 `verify` conformes** (code 0), falsification d'un chiffre détectée (code 2) ; refus hors racine et « .. » (code 1) ;
- outil du chat en appel direct (`sorties/outil-chat.json`) : groupby sur le XLSX (somme 314 + 306 + 303 + 148 = 1 071),
  `lignes` bornée à 50 sur 245 avec troncature déclarée, refus de `/etc/hostname`, aucun outil proposé sans le réglage ;
- `report-doc` : deux générations avec la même date → **identiques octet pour octet** ; `verify --rebuild` → conforme ;
  12 sorties, 6 entrées (`sorties/doc-a/`) ; `mesures.csv` de la démonstration est **produit par le script** (codes et durées réels) ;
- mesures (CPU, une exécution) : `report-doc build` 0,06 s, 31 Mo de RSS ; `data report` (245 lignes, 8 graphiques) 0,06 s, 31 Mo.

## 13. Page web en lecture seule (CB-19) : non réalisée, conception documentée

Non simple dans ce chantier : fygo-ui (`fygo/web.py`) est l'interface de production (authentification, JavaScript en ligne,
contrôle de santé) ; y ajouter une route exige de toucher un service en production, hors périmètre d'une mission isolée.
Conception retenue pour plus tard : route `GET /donnees` (propriétaire seul) qui liste les `rapport.json` et dossiers
`report-doc` sous les racines de docspace ; affichage de `rapport.html` produit par `report-doc` **tel quel** (déjà autonome,
sans script) servi avec `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src data:` et
`X-Content-Type-Options: nosniff` ; bouton « vérifier » = `POST` qui appelle `dataset.verify` / `docreport.verify` et affiche
le verdict. Aucun calcul à la demande depuis la page (le calcul reste en CLI ou dans l'outil du chat).

## 14. Statut des critères V0.9

| N° | Statut | Preuve |
|----|--------|--------|
| CB-01 | **testé** | `ExportCliTests.test_profile_md_and_csv_are_not_json` ; démonstration `profil-cp1252.md` |
| CB-02 | **testé** | `KnownAnswerTests.test_profile_every_format`, `test_missing_markers_configurable` (vides seuls, casse, recalcul) |
| CB-03 | **testé** | réponses connues (6 formats) + `SqliteCrossCheck.test_profile_numbers` |
| CB-04 | **testé** | `test_groupby_global_and_new_aggs`, `SqliteCrossCheck.test_groupby_and_pivot` |
| CB-05 | **testé** | `SortTests`, `test_groupby_region_sorted_top`, `test_rows_top`, `SqliteCrossCheck.test_top_rows` |
| CB-06 | **testé** | `test_pivot` (totaux = médiane recalculée), `test_pivot_column_limit`, SQLite |
| CB-07 | **testé** | `ChartTests` (XML, `role`, `aria-labelledby` → `title`/`desc`, échappement, contrôles retirés, déterminisme, axes). **Non testé** : rendu visuel dans un navigateur ou un lecteur d'écran réel (aucun outil de rendu sur la machine) |
| CB-08 | **testé** | `test_every_operation_exports_neutralized` (4 opérations × CSV/MD) |
| CB-09 | **testé** | `test_forged_operation_detected`, `test_report_has_verifiable_charts`, `test_chart_cli_writes_svg_and_verifiable_json` ; démonstration (16 conformes, 1 falsification) |
| CB-10 | **testé** | `tests/data_synth.py` (sans `fygo`, calcul analytique commenté, recoupé par dénombrement direct) ; 6 formats |
| CB-11 | **testé** | `SqliteCrossCheck` (3 tests) ; `demo-v09/comparer.py` (48 comparaisons, 0 écart) |
| CB-12 | **testé** | `tests/test_chat_data.py` : désactivé par défaut (liste d'outils, consigne, exécution refusée), activé pour le propriétaire seul, `test_registry_order_names_and_flags` mis à jour |
| CB-13 | **testé** | refus hors racine / fichier du dépôt / « .. » par la boucle du chat ; paramètres non déclaratifs refusés ; troncature déclarée ; ≤ 9 000 caractères. **Non testé** : avec un vrai modèle (aucun service lancé, mission isolée) |
| CB-14 | **testé** | `tests/test_docreport.py` (6 sources, HTML sans script ni ressource externe, ODT : `mimetype` premier non compressé, XML valides, cellules `float`). **Non testé** : ouverture de l'ODT dans LibreOffice (absent de la machine) |
| CB-15 | **testé** | `test_reproducible_byte_for_byte` (même date → identiques ; autre date → seuls md, html, odt, document.json, manifeste changent ; `SOURCE_DATE_EPOCH` ; horloge = non reproductible), `test_verify_and_tamper`, `--rebuild` |
| CB-16 | **testé** | texte hostile (`<script>`, guillemets, caractère de contrôle) dans titre, résumé, mission, CSV ; formules neutralisées |
| CB-17 | **testé** | suite complète : **456 tests, OK** (1 ignoré, préexistant) — 423 avant + 33 nouveaux ; aucun service, réseau, GPU, installation |
| CB-18 | **testé** | section 12 |
| CB-19 | **non réalisé (documenté)** | section 13 |

## 15. Limites V0.9 et suite

- Tout reste en mémoire (limites du prototype inchangées : 200 000 lignes, 50 Mio) ; pas de jointure, de colonne calculée, de
  percentile autre que médiane / quartiles.
- Tableau croisé : une colonne en lignes, une en colonnes, un seul agrégat.
- Courbe : agrégation par date exacte (pas de regroupement par mois / semaine) ; dates avec fuseau = texte.
- Le tri d'un `groupby` porte sur les clés en texte typées à la volée ; une colonne mêlant nombres et texte se trie en texte.
- ODT : pas de styles de tableau (bordures), images SVG non converties en PNG de repli (anciens lecteurs ODF).
- `report-doc` ne relance pas `fygo data verify` sur ses entrées : il en cite les empreintes ; vérification séparée.
- Outil du chat : non branché à `[guardian]` (il ne lit que sous les racines docspace, comme `docspace_inventory`) ; non
  journalisé au-delà de l'événement `tool` habituel du chat.
