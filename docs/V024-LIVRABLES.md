# V0.24 — Chantier B : produire des fichiers téléchargeables depuis le chat (étude et essai de faisabilité)

## 1. Quatre usages d'un document, à ne pas confondre

| Usage | Ce qui se passe | Durée de vie | État au 26/11 |
|---|---|---|---|
| **Analyse ponctuelle** | Le document joint au chat est extrait par l'adaptateur (`PUT /process`), utilisé pour la conversation, puis supprimé quand on demande « supprime mes documents » | conversation | **actif** (8 formats, OCR en essai) |
| **Indexation persistante** | « Ajoute ce document à la base projet » : boîte de dépôt, puis validation dans `/import` du portail, puis indexation dans une base RAG | permanente | **actif** (validation humaine) |
| **Exploitation par une mission** | Les documents joints et les données collées sont transmis à la mission ; un contrôle « entrées » vérifie les chiffres | mission | **actif** (correctif M04, V0.22) |
| **Création ou modification d'un document** | FYGO produit un fichier (rapport, tableau) que l'utilisateur télécharge | à définir | **absent** : objet de cette étude |

## 2. Bibliothèques disponibles, sans aucune installation

Relevé du 26/11.

| Format | Bibliothèque | Version | Emplacement | Licence |
|---|---|---|---|---|
| CSV | `csv` (bibliothèque standard) | — | partout | PSF |
| XLSX | openpyxl ; xlsxwriter | 3.1.5 ; 3.3.1 | venv-docling, venv-tools | MIT ; BSD |
| DOCX | python-docx | 1.2.0 | venv-docling | MIT |
| PPTX | python-pptx | 1.0.2 | venv-docling, venv-tools | MIT |
| PDF | **aucune** : ni reportlab, ni fpdf2, ni weasyprint, ni pandoc, ni LibreOffice | — | — | — |

Pour le PDF, il faudrait installer **fpdf2** (LGPL-3.0, Python pur, environ 0,3 Mo) ou **reportlab** (BSD). Cette
installation est **soumise à l'accord** du propriétaire. Une autre option, sans installation, consiste à générer le DOCX et
à laisser l'utilisateur l'exporter en PDF. Écrire un générateur PDF maison est écarté : ce serait réinventer l'existant.

## 3. Essai réel de faisabilité

Le 26/11, dans `~/experiments/v024-livrables/` :
- **Données :** un tableau fictif de 5 lignes et 4 colonnes, avec des décimales, des pourcentages, un accent (« Île-de-France »),
  un signe moins typographique et une valeur « n.d. ».
- **Génération :** CSV, XLSX (2 feuilles, dont un total calculé par le programme), DOCX (titre, paragraphe, tableau) et PPTX
  (une diapositive avec un tableau).
- **Relecture :** chaque fichier est relu par **MarkItDown**, l'extracteur que le chat utilise déjà. On vérifie ensuite que
  les **15 valeurs** du tableau sont présentes.

| Format | Génération | Taille | Valeurs retrouvées à la relecture |
|---|---|---|---|
| CSV | 0,1 ms | 159 o | **15/15** |
| XLSX | 126 ms (import d'openpyxl compris) | 5,6 Ko | **15/15** |
| DOCX | 28 ms | 37 Ko | **15/15** |
| PPTX | 44 ms | 28,6 Ko | **15/15** |

**Conclusion :** la production des 4 formats est **faisable** avec l'existant, avec une fidélité totale sur ce cas.

**Limites :** un seul tableau, sans graphique ni mise en forme avancée. Les fichiers n'ont pas été ouverts dans un tableur ou
un traitement de texte réel : la relecture s'est faite par MarkItDown.

## 4. Architecture proposée (envisagée, non développée)

1. **Outil d'Assistant `produire_fichier(format, titre, sections)`.** Les **chiffres** proviennent exclusivement d'un
   résultat d'outil déterministe : le moteur de données (`chat/dataplan.py`) ou un extrait cité. Le modèle choisit la
   structure et rédige le texte, mais **ne saisit aucun nombre**. Le garde « chiffres inventés » vérifie que chaque nombre
   du fichier figure dans les résultats d'outils de la conversation.
2. **Exécution isolée :** un sous-processus `venv-docling` sous bwrap, sans réseau, avec un délai et une mémoire plafonnés.
   C'est le même modèle que l'OCR et MarkItDown.
3. **Stockage cloisonné :** `var/chat-livrables/<sub>/<uuid>.<ext>`, où `<sub>` vient de l'identité vérifiée (chantier E),
   ou désigne le propriétaire en mode `off`. Droits 600, **suppression après 24 h**, et suppression immédiate par
   « supprime mes documents ».
4. **Téléchargement :** un lien signé (HMAC, expiration de 1 h) servi par l'adaptateur et lié au `sub`. Il est
   affiché en Markdown dans Open WebUI. Aucun fichier ne quitte la machine.
5. **Désactivé par défaut :** `[chat] livrables = false`. Retour arrière par une ligne de configuration et un redémarrage de
   l'adaptateur.

**Critères proposés pour une activation**, à fixer avant la mesure :
- fidélité 100 % des valeurs sur 20 cas, relus par MarkItDown **et** par openpyxl ;
- 0 chiffre absent des résultats d'outils ;
- 0 accès au fichier d'un autre `sub` ;
- lien expiré refusé ;
- génération < 2 s.

## 5. Prochaine action

Il reste à développer les points 1 à 5 sur une branche `v024-livrables`, avec des tests, puis à rejouer les 20 cas. La PDF
dépend de l'accord sur fpdf2.

## 6. Critères fixés AVANT toute mesure (26/11, branche `v024-livrables`)

Ce paragraphe est commité seul, avant l'écriture du code de mesure et avant tout essai. Il ne sera pas modifié après coup :
un écart sera noté comme tel dans les résultats.

### 6.1 OCR (corpus fictif `evals/v024_ocr/`, difficulté croissante)

Corpus fabriqué à partir de textes connus, rendus en image puis assemblés en **PDF sans couche texte** (numérisation
simulée) : O1 PDF numérisé propre (2 pages) ; O2 même PDF bruité et flou ; O3 tableau à grille ; O4 deux colonnes ;
O5 tableau bruité et incliné ; O6 deux colonnes en aspect photocopie.

- **Critère de verdict (unique) : CER ≤ 5 % sur O1** (PDF numérisé propre), après normalisation des espaces.
- Mesures relevées pour chaque niveau, sans seuil de verdict : CER, WER, nombres exacts (part des nombres de la vérité
  terrain retrouvés à l'identique), durée, mémoire maximale du processus OCR (mesurée **dans** le processus isolé :
  la mesure de la V0.23 par `RUSAGE_CHILDREN` ne voyait que bwrap, 28 Mio, et n'est pas retenue).

### 6.2 Livrables téléchargeables (20 cas, adaptateur d'essai, copie de base)

| # | Critère | Seuil |
|---|---|---|
| L1 | Fidélité des valeurs : chaque valeur attendue (issue des résultats d'outils) se retrouve dans le fichier, relu par **MarkItDown** (`~/upstream/venv-tools`) **et**, pour les XLSX, par **openpyxl** (valeur de cellule) | **100 %** des valeurs, sur les 20 cas |
| L2 | Aucun nombre du fichier absent des résultats d'outils de la conversation | **0** nombre hors résultats |
| L3 | Accès au fichier d'un autre `sub` (lien d'autrui, compte, nom ou signature modifiés) | **0** accès |
| L4 | Lien expiré | **refusé** (404) dans 100 % des essais |
| L5 | Durée de génération (sous-processus isolé compris, hors modèle) | **< 2 s** pour chacun des 20 cas |

Cas réels demandés et couverts par les 20 : Excel multi-feuilles, statistiques, filtrage et agrégation, comparaison de
deux documents, extraction depuis un PDF numérisé (OCR), rapport à partir de données structurées. Les 20 cas passent par
l'outil `produire_fichier` appelé dans l'adaptateur d'essai (le modèle est remplacé par des appels d'outil scriptés pour
que la mesure ne dépende pas du modèle ; un essai avec le modèle réel est facultatif et séparé). Un seul échec sur un
critère = critère non atteint ; pas d'activation proposée tant qu'un critère n'est pas atteint.
