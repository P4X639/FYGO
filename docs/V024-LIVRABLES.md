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

## 4. Architecture proposée (étude du 26/11 ; **développée** ensuite sur `v024-livrables`, voir § 7)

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

## 5. PDF sans installation

Le relevé du § 2 avait manqué une brique **déjà présente dans FYGO** : `fygo/datalivrable.py` (V0.12) écrit des PDF 1.4 en
bibliothèque standard (Helvetica, WinAnsi, flux non compressés) et sait les relire (`read_pdf`). Les livrables PDF la
réutilisent : **aucune installation**, fpdf2 n'est plus nécessaire. Limite : caractères hors CP1252 translittérés, pas
d'images ni de mise en page riche ; un tableau trop large pour la page est **refusé** (contrôle de fidélité) au lieu d'être
tronqué en silence.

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

## 7. Résultats (26/11 ; développé et testé, **non activé**)

État : **développé** (`chat/livrables.py`, `chat/livrable_gen.py`, branchements dans `chat/tools.py`, `chat/assistant.py`,
`chat/adapter.py`, `chat/documents.py`) · **testé** (19 tests unitaires, `tests/test_v024_livrables.py`) · **mesuré** en
essai isolé (ci-dessous) · **non activé** : `[chat] livrables = false`, rien n'est changé en production.

### 7.1 OCR (critère § 6.1)

Corpus fictif `evals/v024_ocr/gen_corpus.py` (6 PDF sans couche texte), mesure `evals/v024_ocr/mesure.py`, résultats bruts
`evals/v024_ocr/resultats-{1,2}.json` (passage 2 = après correctif). CPU, RapidOCR torch, bwrap.

| Document | CER | WER | Nombres exacts | Durée | Mémoire max (dans le processus isolé) |
|---|---|---|---|---|---|
| **O1 PDF numérisé propre (2 p.)** | **1,1 %** | 12,6 % | 14/14 | 3,9 s | 1 042 Mio |
| O2 bruité et flou (2 p.) | 0,0 % | 0,0 % | 14/14 | 13,3 s | 1 092 Mio |
| O3 tableau à grille | 0,0 % | 0,0 % | 12/12 | 2,9 s | 891 Mio |
| O4 deux colonnes | 0,7 % | 6,1 % | 3/3 | 2,1 s | 891 Mio |
| O5 tableau bruité et incliné (2,5°) | 0,0 % (passage 1 : **44,2 %**) | 0,0 % | 12/12 | 5,2 s | 892 Mio |
| O6 deux colonnes, photocopie | 0,0 % | 0,0 % | 3/3 | 4,6 s | 892 Mio |

- **Verdict : critère atteint** (CER 1,1 % ≤ 5 % sur O1). Les erreurs restantes sont des espaces manquants
  (« 126480 » pour « 126 480 », « 61,2 %de ») : d'où un WER élevé pour un CER faible ; les valeurs restent justes.
- **Défaut trouvé et corrigé** (passage 1 → 2) : sur un tableau numérisé de travers, la dérive verticale dépassait la
  hauteur d'une ligne et les cellules d'une rangée se mélangeaient à la suivante (O5 : CER 44 %). Correctif : pente médiane
  des boîtes, rangées regroupées après redressement (`chat/ocr_rapid.py`, `_slope`) ; test `tests/test_v024_ocr.py`
  (échoue sans le correctif). Non-régression : corpus V0.23 rejoué, 15/15 CER identiques
  (`evals/v024_ocr/regression-v023-corpus.json`).
- **Mémoire corrigée** : la V0.23 annonçait 28 Mio (mesure `RUSAGE_CHILDREN`, qui ne voyait que bwrap). La vraie valeur,
  mesurée dans le processus isolé, est **≈ 0,9 à 1,1 Gio**, sous le plafond de 12 Gio.

### 7.2 Livrables (critères § 6.2)

Essai `evals/v024_livrables/essai.py` (hors bac à sable : bwrap imbriqué, port local) : adaptateur d'essai de la branche sur
127.0.0.1:8097, copie de la base de production (sauvegarde SQLite en lecture seule de la source), espace documentaire
d'essai fictif (`fixtures.py`, fichiers de démonstration, PDF numérisés O1/O3/O5), identité jwt avec deux comptes d'essai,
faux modèle jouant des appels d'outil écrits d'avance (**le modèle est simulé ; tout le reste est réel**). Relecture
indépendante par MarkItDown et openpyxl (venv-tools). Résultats bruts : `evals/v024_livrables/resultats/essai.json`
(passage 3), `essai-passage1.json`, `essai-passage2.json`, fichiers produits dans `resultats/fichiers/`.

| Critère | Seuil | Passage 1 | Passage 2 | **Passage 3** |
|---|---|---|---|---|
| L1 fidélité (MarkItDown et openpyxl) | 100 % | 15/20 cas aboutis, 48 valeurs manquantes | 19/20, 7 | **20/20 cas, 463/463 valeurs (0 manquante MarkItDown, 0 openpyxl)** |
| L2 nombres hors résultats d'outils | 0 | 0 | 7 | **0** (470 nombres relus ; le nombre inventé du cas négatif est refusé) |
| L3 accès au fichier d'un autre compte | 0 | 0/7 | 0/7 | **0/7** (7 tentatives : 404) |
| L4 lien expiré | refusé | oui | oui | **oui** (200 puis 404 après 4,5 s ; lien signé échu : 404) |
| L5 génération | < 2 s | 0,19 s max | 0,19 s max | **0,197 s max** (médiane 0,1 s) ; requête complète ≤ 5,6 s avec OCR |

**Verdict : les cinq critères sont atteints au passage 3.** Formats : CSV ×3, XLSX ×8, DOCX ×4, PPTX ×2, PDF ×3. Cas réels
couverts : Excel multi-feuilles (C02, 3 feuilles), statistiques (C03, C17), filtrage et agrégation (C06, C07), colonne
calculée (C05), tableau croisé (C09), comparaison de deux documents (C10, C11 : deux CSV ; C15 : PDF numérisé contre Word),
extraction depuis un PDF numérisé (C12 à C14, dont le scan incliné), rapport à partir de données structurées (C04, C18),
texte chiffré repris des résultats (C19), tableau de 40 lignes (C20). Autres contrôles : faux résultats glissés par le
modèle dans les arguments (`_resultats`) **ignorés** ; « supprime mes documents » de bob supprime ses fichiers et pas ceux
d'alice ; fichiers 0600, dossiers 0700 ; isolation bwrap active.

**Défauts trouvés par l'essai et corrigés** (chacun a son test) :
- passage 1 → 2 : relecture CSV analysée comme du texte français (« 150,9.5 » lu 150,9) → relecture par le module csv ;
  `document_tableaux` rendait d'abord un faux tableau des titres → liste de tableaux reconnue ; nombres longs
  (« 93,33333333333333 ») tronqués par le filtre d'empreintes de `chat.dataplan.nombres` → extraction propre aux livrables ;
- passage 2 → 3 : tableau Word sans ligne d'en-tête (en-tête vide via MarkItDown) → en-tête vide sauté (C15).

**Écarts de mesure, notés comme tels** (décidés après le passage 2, sans changer les seuils) : MarkItDown affiche les
décimaux des XLSX à 6 décimales et échappe « _ » ; le harnais accepte cet affichage (la valeur exacte est vérifiée par
openpyxl, 0 manquante) ; il retire avant le contrôle L2 les marques de structure qui ne sont pas du contenu (9 : numéros
de diapositive ajoutés par MarkItDown, pied « Page N / M » des PDF). Le harnais avait le même défaut d'empreintes que le
code ; corrigé.

**Limites :** le modèle est simulé (aucune mesure de sa capacité à bien appeler l'outil) ; les tableaux sont ceux que les
outils de données rendent au modèle (50 lignes et 9 000 caractères au plus, troncature déclarée) ; seuls les résultats
d'outils de la **même réponse** sont utilisables ; un document **joint au chat** (chemin documents, sans outil) ne peut pas
encore servir de source : il faut qu'il soit dans l'espace documentaire ; le lien est un droit au porteur pendant 1 h ;
aucun essai dans Open WebUI (affichage du lien, téléchargement par le navigateur) ; les fichiers n'ont pas été ouverts
dans un tableur ou un traitement de texte réel.

## 8. Procédure d'activation (proposée, **NON exécutée** : décision du propriétaire)

Préalables : fusion de `v024-livrables` ; un essai avec le vrai modèle (quelques demandes réelles dans une instance
d'essai) recommandé avant l'ouverture aux autres comptes.

1. Dans `fygo.toml`, `[chat]` : `livrables = true` (facultatif : `livrables_ttl_h = 24`, `livrables_lien_s = 3600`,
   `livrables_python`, `livrables_delai_s = 20`, `livrables_memoire_mo = 2048`). `outils_donnees = true` est nécessaire
   pour que des chiffres existent (outils réservés au propriétaire) ; `documents_ocr = true` seulement si l'extraction
   depuis des PDF numérisés est voulue.
2. `systemctl --user restart fygo-chat-adapter`.
3. Vérifier : `python3 -m unittest tests.test_v024_livrables` ; une demande « fais-moi un Excel des unités par région de
   ventes.csv » doit rendre un lien `…/livrable/…` qui télécharge le fichier ; le lien d'un autre compte doit répondre 404.
4. Purge : automatique à chaque production ; manuelle par `python3 -m chat.livrables purge`.

## 9. Retour arrière

- Désactiver : `livrables = false` dans `[chat]`, puis `systemctl --user restart fygo-chat-adapter`. Les outils ne sont plus
  proposés, la route `/livrable/` répond 404.
- Effacer les fichiers : `rm -rf var/chat-livrables/` (seulement des copies produites ; aucune donnée source).
- Code : revenir au commit précédent la fusion de `v024-livrables` ; aucune migration de base, aucune dépendance installée.
