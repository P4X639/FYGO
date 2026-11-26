# V0.22 — documents dans le chat : parcours réel, améliorations, faisabilité XLSX / PPTX / OCR, sécurité des contenus

Branche `v022-docs` (~/experiments/fygo-v022-docs). **Rien n'est modifié en production.** Les améliorations ne seront
actives qu'après fusion, sur décision du propriétaire.

- **Mesuré** = exécution réelle : Open WebUI d'essai avec la même image que la production, adaptateur d'essai, vrai modèle.
- **Simulé** = précisé à chaque fois (faux moteur web local, documents fictifs).
- **Envisagé** = non développé.

<!-- RESULTATS -->

## Faisabilité XLSX, PPTX, OCR (mesuré le 26/11 sur la machine, sans rien installer)

| Format | Déjà installé | Essai réel | Licence | Ce qu'il faudrait |
|---|---|---|---|---|
| **XLSX** | MarkItDown 0.1.9, openpyxl 3.1.5 et pandas 3.1.1 dans `~/upstream/venv-tools` (le convertisseur de `fygo.ingest`) | Tableur de 2 feuilles converti en tableaux Markdown, une section `## Feuille` par feuille, en 0,6 s et 160 Mio. **Limite :** une formule sans valeur en cache donne « NaN » (fichier produit par un script et jamais ouvert dans un tableur) | MIT | Rien à installer. Implémenté **sur option** : `[chat] documents_office = true`, plus `xlsx` dans `RAG_ALLOWED_FILE_EXTENSIONS` d'Open WebUI |
| **PPTX** | python-pptx 1.0.2 (même environnement) | 2 diapositives avec notes de l'orateur : texte, titres et notes restitués ; numéro de diapositive conservé (« [Diapositive N] », renvoi « diapo N »). 0,6 s | MIT | Comme XLSX : option `documents_office` |
| **PDF numérisé (OCR)** | RapidOCR 3.10.0 avec ses modèles PP-OCRv6 (fichiers .onnx et .pth dans le paquet), torch 2.15 CPU, Docling 2.150.1 dans `~/upstream/venv-docling` | Page A4 numérisée à 200 ppp, 4 lignes de français : **texte restitué exactement, accents compris**, hors ligne. Chargement 0,3 s, 1,7 s pour la 1re page, 0,9 s pour les suivantes, 1,1 Gio de RAM. Le moteur ONNX **n'est pas installé** (`onnxruntime` absent) ; le moteur torch, présent, fonctionne | RapidOCR Apache-2.0 ; modèles PaddleOCR Apache-2.0 ; Docling MIT | Rien à installer pour un OCR CPU. Développement **envisagé** : chemin OCR sur option dans `/process` (PDF sans texte → rendu des pages par `pdftoppm`, déjà présent, puis RapidOCR torch, isolé par bwrap). Coût estimé : environ 1 s par page sur CPU, 1,1 Gio de RAM pendant la lecture, pas de GPU |
| **Docling** (PDF à tableaux) | Déjà branché : `fygo ingest --quality` | Non mesuré ici | MIT | Facultatif |

Aujourd'hui, un PDF numérisé reçoit un message explicite : « PDF sans texte : probablement un document numérisé… l'OCR
n'est pas activé ».
