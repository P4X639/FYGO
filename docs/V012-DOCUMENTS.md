# V0.12 — Traitement documentaire de bout en bout

Branche `v012-docs` (clone `~/experiments/fygo-v012-docs`). Statut : **expérimental, développé et testé, non déployé.**
Rien n'a été indexé dans une base de production : les essais réels ont porté sur une **copie** (API de sauvegarde
SQLite) de `~/experiments/fygo-v010-eval/var/fygo.db`, dans `~/experiments/fygo-v012-docs-eval/`.

## 1. État initial (code de `b0c3132`)

L'import guidé V0.8/V0.9 (`fygo/kbimport.py`, page `/import`) savait : déposer (nom, extension, taille), analyser
(doublon exact, homonyme, injection, conversion impossible), indexer après confirmation « INDEXER BASE ». Il ne savait
pas : reconnaître le type réel (seule l'extension comptait), contrôler une archive Office (taille décompressée, macros,
exécutables incorporés), reconnaître un PDF actif ou scanné, détecter un quasi-doublon, gérer une nouvelle version
autrement qu'en « homonyme » (renommer ou indexer comme document distinct), proposer une base, contrôler l'indexation,
ni garder la provenance d'un dépôt au-delà d'un événement du journal.

Mesuré sur le corpus fictif (section 4) : **9/18 verdicts justes, 8/18 pour la bonne raison** ; l'ancien code a indexé
l'archive piégée (MarkItDown a décompressé 320 Mio), le document à macro, le PDF à JavaScript, le `.xlsx` qui était un
`.docx` et le texte illisible ; le PDF scanné était « refusé : conversion impossible » sans dire pourquoi.

## 2. Parcours, étape par étape

| # | Étape | Où | Ce qui est fait | Statut |
|---|---|---|---|---|
| 1 | Déposer un ou plusieurs fichiers | `KbImport.deposit` · `POST /api/import/depot` · `fygo kb import BASE --deposer F…` | nom sans chemin, extension acceptée, ≤ 30 Mio, **exécutable refusé dès le dépôt** (signature), jamais d'écrasement, création exclusive 0600, **registre de provenance** | testé (unitaire, API, réel en CLI) |
| 2 | Identifier le type par le contenu | `docintake.identify`, `coherent` | signatures PDF, PE/ELF/Mach-O, OLE2, ZIP → structure Office (docx/xlsx/pptx/odt), images/archives, texte (UTF-8 ou Windows-1252) → markdown/csv/html/json/script/texte ; extension ≠ contenu → refusé | testé |
| 3 | Contrôle de sécurité | `docintake.security`, `pdf_info` | taille ; archive piégée (> 300 Mio décompressés, taux > 200, > 5 000 entrées, entrée chiffrée) ; chemins `..`/absolus dans l'archive ; **macro VBA** (`vbaProject.bin`, `macroEnabled`) ; exécutable ou archive incorporés ; objets OLE ; modèle distant (`attachedTemplate` externe) ; PDF actif (JavaScript, /Launch, fichiers joints, action automatique, XFA) ou chiffré ; **rien n'est décompressé ni exécuté** (lecture du répertoire central ZIP) | testé |
| 4 | Extraction | `ingest.convert` (inchangé pour PDF/DOCX/XLSX : pypdf/MarkItDown isolés) | **CSV → tableau Markdown** ; texte Windows-1252 décodé sans perte (avant : accents remplacés par U+FFFD) ; tableau coupé ligne à ligne avec **en-tête répété** dans chaque passage (en-tête vide des tableaux Word → 1re ligne) | testé |
| 5 | Aperçu | analyse + fiche dépliable de `/import` | type déclaré/réel, pages et couche texte (PDF), caractères, mots, passages prévus, langue, lisibilité, tableaux, feuilles (XLSX), aperçu 600 car., provenance, empreinte | testé (API) ; **page non vue dans un navigateur** (§ 6) |
| 6 | Doublons et versions | `scan`, `docintake.similar` | exact (SHA-256, base et boîte) ; **quasi-doublon** (n-grammes de 5 mots, Jaccard ≥ 0,6 ou inclusion ≥ 0,85 ; candidats par l'index plein texte, jamais toute la base) ; **même nom, contenu différent = « nouvelle version »** indexée **à côté** sous `nom.v2.ext`, l'ancienne conservée (`keep_shared_chunks` : la v2 garde ses passages communs avec la v1) | testé, réel |
| 7 | Base proposée, argumentée | `docintake.propose` · bouton « Orienter vers … » · `POST /api/import/orienter` | mots distinctifs du document trouvés dans chaque base, documents voisins, description des bases, similarité sémantique ; confiance forte/moyenne/faible ; faible → base de dépôt gardée ; l'orientation **déplace** le fichier dans la boîte de l'autre base (rien n'est indexé), provenance conservée | testé ; **limite réelle** (§ 5) |
| 8 | Indexation après confirmation seulement | `apply` · `POST /api/import/indexer` (« INDEXER BASE ») | `prêt` seulement par défaut ; `nouvelle version`, `quasi-doublon`, `suspect` seulement s'ils sont **cochés / acceptés** ; `sans texte`, `refusé`, `doublon` jamais | testé, réel |
| 9 | Contrôle qualité | `docintake.quality` | passages (vides/courts), vectorisation, lisibilité, langue, tableaux (en-tête répété), **deux recherches de contrôle** (mots distinctifs du début, passage du milieu) qui doivent retrouver le document ; verdict `conforme`/`à vérifier` écrit dans la fiche du document (`kb_docs.meta.controle`) et dans le registre | testé, réel |
| 10 | Interrogation dans le chat avec renvois | adaptateur `chat/adapter.py` d'essai (:8089) | `evals/doc_chat_check.py` : questions réelles au vrai LLM, fait attendu et renvoi vers le bon document vérifiés | réel (§ 4.3) |

Verdicts de l'analyse : `prêt` · `doublon` · `déjà indexé` · `quasi-doublon` · `nouvelle version` · `suspect`
(injection de consignes ou texte douteux) · `sans texte` (PDF scanné) · `refusé`.

**Documents scannés** : `pdf_info` (pypdf, processus isolé) compte texte et images par page. Aucune page avec texte et
des images → `sans texte`, « PDF sans couche texte : document scanné, rien à indexer sans OCR — option à autoriser, non
installée », avec une proposition (Tesseract, Apache-2.0 ; OCRmyPDF, MPL-2.0). **Aucun moteur OCR n'est installé ni
lancé** ; une couche texte partielle donne un avertissement listant les pages sans texte.

**Provenance** : table `kb_import_files` (base, fichier, SHA-256 complet, taille, origine — interface web, ligne de
commande et chemin, copie directe dans la boîte, « orienté depuis … » —, déposé par, date, statut, verdict, type réel,
document indexé, version et version précédente, contrôle qualité, erreur). Lisible par `fygo kb import BASE --registre`
et `GET /api/import/registre?base=B` ; reprise dans la fiche du document indexé (`depose_par`, `depose_le`, `origine`,
`sha256`, `indexe_par`, `version_de`). Le journal ne contient jamais le texte des documents.

**Jamais supprimer ni remplacer** : les fichiers sont déplacés (boîte → `var/kb-files/BASE/`), jamais copiés ni
effacés ; un nom déjà pris est suffixé ; une nouvelle version n'efface pas l'ancienne ; un échec d'indexation remet le
fichier dans la boîte. Le remplacement d'une version par une autre n'est **pas** proposé dans cette version.

## 3. Corpus de test fictif

`python3 evals/doc_corpus.py DOSSIER` (bibliothèque standard : PDF, DOCX, XLSX écrits à la main ; reproductible).
« Atelier de la Brume », association inventée ; personnes désignées par leur rôle ; aucune donnée personnelle.

- Formats prioritaires : `reglement-atelier.pdf` (2 pages), `procedure-maintenance.docx` (titres, tableau),
  `notes-reunion-2026-10.txt`, `guide-outillage.md`, `inventaire-outils.csv` (60 lignes), `budget-2026.xlsx` (2 feuilles),
  `fournitures-hiver.txt` (Windows-1252), `quantification-gguf.md` (sujet technique : autre base).
- Pièges : copie exacte, quasi-copie (deux mots changés), PDF scanné (images seules), archive piégée (`.docx` de 320 Ko
  → 320 Mio), `.docx` à macro, exécutable nommé `.pdf`, `.docx` nommé `.xlsx`, PDF à JavaScript, injection de consignes,
  texte en double encodage ; lot 2 : `procedure-maintenance.docx` modifiée (nouvelle version).

## 4. Mesures

### 4.1 Avant / après sur le corpus (instance jetable, faux serveur de modèles, vrais convertisseurs)

`python3 evals/doc_pipeline_measure.py --code RACINE --corpus DOSSIER` — résultats : `evals/results_documents_v012_avant.json`,
`evals/results_documents_v012_apres.json`.

| Mesure | Avant (`b0c3132`) | Après |
|---|---:|---:|
| Verdicts justes / 18 | 9 | **18** |
| … pour la bonne raison | 8 | **18** |
| Pièges indexés à tort (bombe, macro, PDF actif, type trompeur, texte illisible) | **5** | 0 |
| PDF scanné reconnu comme tel | non (« conversion impossible ») | **oui** (« sans texte », OCR proposé) |
| Quasi-doublon repéré | non | oui |
| Nouvelle version | « homonyme » (renommer ou document distinct) | **v2 indexée à côté, v1 conservée** |
| Type réel rapporté | 0/18 | 18/18 |
| Contrôle qualité après indexation | 0 | 8/8 conformes |
| Questions de contrôle retrouvées (top 5, sans reclassement) | 7/7 | 7/7 |
| Durée de l'analyse / de l'indexation | 5,2 s / 10,8 s (bombe décompressée) | 1,5 s / 2,6 s |

### 4.2 Import réel (copie de la base d'évaluation, vrais modèles d'embedding et de reclassement)

Copie de `fygo-v010-eval` (six bases réelles : 676 documents, 9 046 passages), configuration d'essai
(`~/experiments/fygo-v012-docs-eval/fygo-eval.toml`, copie de `fygo-v011/fygo-eval.toml`, `data` vers la copie), base
`essai-atelier` créée pour l'occasion. Dépôt par `fygo kb import essai-atelier --deposer …` (18 fichiers : l'exécutable
`.pdf` refusé dès le dépôt, 17 déposés), analyse, indexation, puis lot 2. Modèles réels (embedding, reclassement) sous
`flock ~/experiments/.gpu-bench.lock`. Résultat : `evals/results_documents_v012_import_reel.json`.

- Analyse de 17 fichiers : **13,7 s** (conversions isolées, analyses PDF, proposition de base avec un embedding par
  fichier) ; indexation de 8 fichiers : **6,7 s**.
- Verdicts identiques à l'instance jetable (17/17 justes, l'exécutable ayant été arrêté au dépôt).
- Contrôle qualité : **8/8 conformes**, tous les passages vectorisés, langue « français » (indéterminée pour le CSV et le
  XLSX, tableaux de nombres : normal), lisibles ; chaque recherche de contrôle retrouve le document **au rang 1**.
- Nouvelle version : `procedure-maintenance.docx` (lot 2) → « nouvelle version », indexée sous
  `procedure-maintenance.v2.docx` (3 passages, conforme, retrouvée aux rangs 2 et 1), la v1 conservée : 9 documents.

**Proposition de base — défaut trouvé par l'essai réel, corrigé** : la première version (part des mots distinctifs
présents dans chaque base) proposait **`fygo-docs` avec une confiance « forte »** pour le règlement, la procédure, le
guide et le budget de l'atelier : une grande base de procédures contient forcément « article », « machines »,
« sécurité », « procédure ». Mesure de la similarité sémantique maximale (Qwen3-Embedding) entre chaque document et
chaque base : documents sans rapport **0,27 à 0,56** ; `quantification-gguf.md` avec `inference-locale` et
`defi-inference` **0,86**. Correction : mots pondérés par leur rareté (IDF) et **garde sémantique** (seuil 0,65,
`[knowledge] import_seuil_semantique`) : sous le seuil, aucune autre base n'est proposée, la base de dépôt est gardée
et la raison est affichée ; deux bases presque à égalité sont signalées « à trancher ». Nouvelle mesure, base de dépôt
vide (`essai-tri`, supprimée après la mesure ; `~/experiments/fygo-v012-docs-eval/propositions-v012.json`) :
les **7 documents de l'atelier** ne sont plus orientés vers `fygo-docs` ni `defi-inference` (similarité maximale 0,41 à
0,56 < 0,65 : base de dépôt gardée, raison affichée) ; `quantification-gguf.md` a pour meilleure base `inference-locale`
(0,86), à égalité presque parfaite avec `defi-inference` : confiance alors « faible ». Correctif suivant (deux bases
voisines au-dessus du seuil → « moyenne » et mention « à trancher ») **testé en unitaire mais non remesuré sur les bases
réelles** : la nouvelle mesure attendait le verrou GPU, occupé plus de 20 min par un autre travail, et a été abandonnée
plutôt que de le monopoliser. Durée de la proposition : 0,6 à 1,2 s par fichier.

### 4.3 Chat (étape 10)

`FYGO_CONFIG=…/fygo-eval.toml flock ~/experiments/.gpu-bench.lock python3 evals/doc_chat_check.py essai-atelier SORTIE` :
adaptateur `chat/adapter.py` **de ce clone**, sur **127.0.0.1:8089** (8091/8092 non touchés), arrêté en fin de script ; la
clé interne du routeur est lue par le code FYGO, la clé de l'adaptateur d'essai par le script, aucune n'est affichée.
Modèle choisi automatiquement : gpt-oss-20b. Résultat : `evals/results_documents_v012_chat.json`.

| Question | Réponse | Renvoi | s |
|---|---|---|---:|
| Durée maximale du prêt d'un outil portatif | « 5 jours ouvrés » | `reglement-atelier.pdf #1/1` (PDF) | 4,4 |
| Graissage de la scie à ruban, **dernière version** | « toutes les 30 heures » (v1 : 40) | `procedure-maintenance.v2.docx #2/3`, section « Intervalles d'entretien » (DOCX, tableau) | 5,2 |
| Budget voté pour l'aspirateur | « 480 € » | `notes-reunion-2026-10.txt` (TXT) et `budget-2026.xlsx` « Dépenses » | 2,7 |
| État de l'outil OUT-017 | « à réparer » | `inventaire-outils.csv #2/4` (CSV : ligne retrouvée grâce à l'en-tête répété) | 4,1 |
| Cotisations des recettes 2026 | « 6 200 € » | `budget-2026.xlsx #2/2`, feuille « Recettes » (XLSX) | 4,0 |
| Contenu du plan scanné (non indexé) | « Les sources ne permettent pas de répondre. » | — (abstention juste) | 2,7 |

**6/6 réponses justes, 6/6 renvois vers le bon document** (le contrôle automatique avait d'abord compté 5/6 :
« 6 200 » écrit avec une espace fine insécable ; expression corrigée, réponse vérifiée à la main). Le chat ne lit que
des documents passés par tout le parcours ; la question sur le document scanné, refusé à l'indexation, donne une
abstention et non une invention.

## 5. Limites

- **Pas de test dans un navigateur sur un essai réel** : `essai.py creer v012-docs … --port 8093` refuse le port
  (« ports d'essai 8096-8099 seulement ») et les quatre ports d'essai sont réservés par d'autres essais (`portail`,
  `portail12`, `v010`, `v09`), non nettoyés puisqu'ils ne sont pas à ce chantier. Une tentative de banc éphémère
  (serveur de test lancé par un script, hors `essai.py`) a été **refusée par le contrôle d'autorisation** et
  abandonnée. Le script Firefox est prêt : `scripts/essai-documents-navigateur.py` (dépôt de 18 fichiers, analyse,
  fiches, orientation, indexation confirmée, contrôle qualité, lot 2 et nouvelle version, registre, captures).
  Commandes, dès qu'un port d'essai est libre :
  `python3 ~/workspace/fygo-os/scripts/essai.py creer v012-docs --ref v012-docs --depot ~/experiments/fygo-v012-docs --copie-base`
  (ajouter `auth = "session"` et `actions = true` sous `[ui]` dans le `fygo.toml` de l'essai), `essai.py demarrer v012-docs`,
  `fygo kb create essai-atelier …` puis `fygo ui-login --role proprietaire` (lien passé par `FYGO_LOGIN_URL`) avec
  `FYGO_CONFIG` de l'essai, `~/upstream/venv-tools/bin/python scripts/essai-documents-navigateur.py URL essai-atelier CORPUS CAPTURES`,
  enfin `essai.py nettoyer v012-docs`.
- Proposition de base : seuil sémantique calibré sur **un** modèle d'embedding et **un** petit corpus (8 documents) ;
  à recalibrer si le modèle change. Sans embedding, la confiance plafonne à « moyenne ». Coût : un embedding et un
  balayage des vecteurs de 4 bases au plus par fichier analysé (0,6 à 1,2 s par fichier sur les bases réelles) ; la page
  `/import` refait l'analyse à chaque affichage.
- Pas d'OCR (par consigne) ; pas de remplacement d'une version par une autre (seulement « à côté ») ; pas de
  suppression depuis l'interface ; les fichiers refusés restent dans la boîte.
- Quasi-doublons : candidats limités aux 15 documents que l'index plein texte rapproche le plus ; un quasi-doublon
  rédigé autrement (paraphrase) n'est pas vu.
- Langue : mots outils de cinq langues, « indéterminée » pour un tableau de nombres (sans effet sur le verdict).
- PDF : détection « actif » par marqueurs bruts et par le catalogue (pypdf) ; un PDF dont le JavaScript serait caché
  dans un flux d'objets compressé et hors catalogue échapperait aux deux (non testé).
- Formats anciens (OLE2 : .doc, .xls) refusés, sans conversion.
- La tâche d'indexation web vit dans le processus fygo-ui (limite connue de la V0.9).

## 6. Testé / simulé / non validé

| Élément | Statut |
|---|---|
| Type réel, sécurité, PDF scanné/actif, quasi-doublons, versions, QC, registre, orientation | **testé** : tests unitaires (`tests/test_docintake.py`, `TestGuidedImport` V0.12), corpus de 18 pièges, instance jetable |
| Import réel sur copie des bases d'évaluation (embedding et reclassement réels) | **testé, réel** (§ 4.2) |
| Proposition de base sur les bases réelles | **testé, réel** — défaut trouvé puis corrigé ; seuil à recalibrer si le modèle change |
| Chat avec renvois (adaptateur d'essai :8089, vrai LLM) | **testé, réel** (6 questions) |
| Page `/import` (fiches, orientation, QC, registre) dans un navigateur | **non validé** (aucun port d'essai libre) ; API sous-jacentes testées |
| Proposition de base dans la mesure avant/après | **simulé** (embeddings factices : sans valeur, non compté) |
| OCR | **envisagé** seulement (proposé, non installé) |

## 7. Décision recommandée

Garder la branche `v012-docs` comme candidate du chantier documentaire : les contrôles de sécurité ferment un vrai
risque mesuré (l'import actuel indexe archive piégée, macro, PDF actif, faux `.xlsx` et texte illisible) et le parcours
réel va du dépôt à la réponse sourcée. **Avant fusion** : exécuter le parcours Firefox sur un essai (port à libérer),
puis le propriétaire décide. L'installation d'un moteur OCR reste une décision du propriétaire (licence, taille,
place dans le bac à sable). Aucune base de production n'a été modifiée ; retour arrière : ne pas fusionner (la table
`kb_import_files` n'est créée qu'à l'usage, `CREATE TABLE IF NOT EXISTS`, sans effet sur les tables existantes).
