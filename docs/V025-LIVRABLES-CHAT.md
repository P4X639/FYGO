# V0.25 — Fichiers téléchargeables depuis le chat (en production le 27/11, accord du propriétaire)

## 1. Ce que fait la fonction

Dans Open WebUI, une demande comme « Crée un fichier Excel de… », « Rédige un rapport Word sur… », « Convertis en CSV… »,
« Fais un rapport PDF… » ou « Prépare une présentation PowerPoint… » produit un **lien de téléchargement** dans la
réponse. Le fichier peut s'appuyer sur la demande elle-même, sur une **pièce jointe** ou sur une **base RAG** nommée dans
la demande (« à partir de la base inference-locale »). Les **outils de données restent désactivés** : la fonction ne
dépend plus d'eux.

## 2. Architecture (`chat/livrables_chat.py`)

| Étape | Qui | Détail |
|---|---|---|
| Reconnaissance | FYGO (règles) | verbe de création + format désigné comme cible (« un Excel », « en PDF ») ; « résume ce PDF » ou « comment créer un Excel en Python » ne déclenchent rien |
| Sources | FYGO | demande et messages de la conversation, réponse précédente, pièces jointes (texte du chemin documents, contrôles de taille et de type, marquage des consignes suspectes), extraits de la base nommée (droits de l'utilisateur) |
| Contenu | modèle (routage habituel, `fygo-auto` → gpt-oss-20b) | JSON seul : titres, textes, puces, tableaux recopiés, calculs **déclarés** (« Montant = Quantité * Prix unitaire », colonnes à totaliser) |
| Validation | FYGO | grammaire fermée des calculs (arbre syntaxique vérifié : colonnes, nombres des sources, + − × ÷, parenthèses ; jamais d'eval) ; valeurs calculées par FYGO ; **chaque nombre écrit par le modèle doit figurer dans les sources** ; une relance du modèle au plus |
| Fabrication | FYGO, déterministe | CSV et PDF par le code de FYGO ; XLSX, DOCX, PPTX par `chat/livrable_gen.py` (openpyxl, python-docx, python-pptx déjà installés) sous bwrap, sans réseau, délai et mémoire plafonnés |
| Relecture | FYGO | fichier relu par la bibliothèque du format ; nombres et valeurs recontrôlés ; formules Excel attendues présentes |
| Remise | FYGO | `var/chat-livrables/<compte>/` (dossier 0700, fichier 0600), lien signé HMAC d'une heure, suppression après 24 h ou sur « supprime mes documents » |

**Excel :** les calculs deviennent de vraies formules (`=(B2*C2)`, `=SUM(D2:D5)`) **compilées par FYGO** à partir du
calcul déclaré ; aucune formule écrite par le modèle n'atteint le fichier (les cellules commençant par « = » sont
neutralisées, puis seules les formules de FYGO sont posées). Ailleurs (DOCX, PPTX, PDF, CSV), la valeur calculée est écrite.

**Règle des nombres :** stricte dans les tableaux (refus) ; stricte aussi dans le texte quand le fichier s'appuie sur une
pièce jointe ou une base ; en rédaction libre (aucune source chiffrée), un nombre venu des connaissances du modèle est
**signalé « non vérifié »** dans la réponse. Le fichier porte une section « Sources » quand il s'appuie sur des documents.

## 3. Validation réelle (protocole `docs/PROTOCOLE-EXPERIMENTAL.md`)

Chemin : Open WebUI d'essai → adaptateur d'essai (copie de la base) → gpt-oss-20b → lien → téléchargement → relecture
indépendante (MarkItDown ; openpyxl, python-docx, python-pptx ; lecteur PDF de FYGO). Critères fixés avant la mesure
(K1 lien et téléchargement, lien falsifié 404 ; K2 ouverture et relecture ; K3 valeurs exactes, formules Excel évaluées
indépendamment, nombres d'un document RAG présents dans la base ; K4 ni macro, ni binaire, ni lien externe, ni action PDF,
ni formule étrangère, ni cellule CSV active ; K5 structure demandée). Modèle relu dans les évènements : **35 réponses sur
35 servies par gpt-oss-20b**. Résultats bruts : `evals/v025_livrables/`.

| Passage | Code | Réussis | Médiane | Max | Cause des échecs → correctif |
|---|---|---|---|---|---|
| 1 | 3e4672f | 6/7 | 13,6 s | 30,5 s | C3 : `printerSettings1.bin` du gabarit PPTX (critère K4) → partie retirée |
| 2 | 7011540 | 6/7 | 10,5 s | 32,4 s | C6 : colonnes de l'exemple du schéma recopiées, montants « 48 200 euros » en texte, total absent → schéma neutre, montants lus, relance si total manquant |
| 3a | 70d9ddf | 6/7 | 9,0 s | 80,1 s | C7 : **refus** (« 1 », « 3 » absents des extraits) — aucun fichier faux remis |
| 3b | 70d9ddf | 7/7 | 10,8 s | 30,6 s | — |
| **4 (code final)** | **cbb7550** | **7/7** | 11,4 s | 137,2 s | — |

**Résultats par format (passages 3a et 3b sur 70d9ddf, passage 4 sur le code final cbb7550) :**

| Format | Cas | Réussis | Contrôles |
|---|---|---|---|
| Word (DOCX) | C1 rapport structuré, C7 synthèse RAG | 5/6 (1 refus de sécurité) | 4 titres et plus ; nombres du document RAG tous présents dans la base |
| Excel (XLSX) | C2 commande avec formules, C6 depuis pièce jointe | 6/6 | formules évaluées : 1 164 ; 1 123,2 ; 232,5 ; 178,8 ; total 2 698,5 ; total pièce jointe 71 290 |
| PowerPoint (PPTX) | C3 | 3/3 | 4 diapositives et plus, aucun binaire |
| CSV | C4 | 3/3 | lignes exactes, aucune cellule active |
| PDF | C5 | 3/3 | 6 valeurs exactes, recommandation présente, aucune action PDF |

**En production (après activation)** : 3 demandes réelles d'Excel. La première a révélé un défaut (ligne « Total »
ajoutée par le modèle, recevant une formule nulle, en plus de celle de FYGO ; total juste) → corrigé (cbb7550) ;
les deux suivantes sont conformes. Téléchargement 200, lien falsifié 404 ; « Comment créer un fichier Excel en Python ? »
reste une réponse ordinaire.

## 4. Limites restantes

- Le lien est un **droit au porteur** pendant 1 h (quiconque l'a peut télécharger) ; il pointe vers 127.0.0.1:8091 :
  utilisable depuis la machine seulement.
- Formules Excel sans valeur en cache (openpyxl) : Excel et LibreOffice calculent à l'ouverture ; un aperçu qui ne
  calcule pas affiche des cellules vides. Aucun tableur réel n'a été ouvert pendant l'essai (aucun installé).
- Affichage et clic du lien dans l'interface Open WebUI **non vérifiés dans un navigateur** (réponse et téléchargement
  vérifiés par l'API).
- Rédaction RAG stricte : un petit entier absent des extraits provoque un refus (1 cas sur 3) ; latence d'une synthèse
  RAG jusqu'à 137 s (relance comprise).
- Rédaction libre : les nombres venus du modèle ne sont pas vérifiables ; ils sont signalés, non bloqués.
- Mise en page sobre (gabarits par défaut) ; pas d'image, pas de graphique.
- Une pièce jointe n'est lue que sur ses 12 000 premiers caractères pour la rédaction.

## 5. Exploitation et retour arrière

- Retirer un format : l'enlever de `livrables_formats` dans `[chat]`, puis `systemctl --user restart fygo-chat-adapter`
  (la demande reçoit alors « format non activé »).
- Tout désactiver : `livrables = false`, puis le même redémarrage (la route `/livrable/` répond 404). Copie de la
  configuration d'avant : `~/backups/fygo.toml-avant-livrables-20261127`.
- Code : `git reset --hard prod-avant-v025`, puis `systemctl --user restart fygo-ui fygo-chat-adapter`. Aucune
  migration, aucune installation. Fichiers produits : `var/chat-livrables/` (copies seulement), `rm -rf` possible.
- Suivi : évènements `chat_livrable` (issue, format, modèle, essais, secondes, nombres non vérifiés).
