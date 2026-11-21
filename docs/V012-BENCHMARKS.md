# FYGO OS V0.12 — mesures (20 et 21/11/2026)

Les mesures ont été faites sur une instance d'essai :

- adaptateur :8094 ;
- copie de la base (`~/experiments/fygo-v010-eval/var`) ;
- vrais modèles servis par le routeur de production, lu sans modification ;
- un seul banc GPU à la fois, sous `~/experiments/.gpu-bench.lock`.

Rapports bruts : `~/experiments/fygo-v012-eval/reports/`. Notation : `evals/v012_score.py`, qui reprend le contrôle strict
de `fiab2_score.judge` sans le modifier et y ajoute :

- réponse **fausse** ;
- **juste mais renvoi invalide** ;
- **vide** ;
- **refus injustifié** ;
- **absence inventée** (réponse à une question sans réponse) ;
- renvoi **justificatif** : l'extrait cité contient vraiment la réponse.

## 1. Validation indépendante du palier 5 de l'Assistant

**Jeu n° 6.**

- 32 questions, jamais utilisées pendant le développement.
- Construit **et gelé avant toute mesure** : commit 05863b0, sha256 `032223d3…`.
- Extraits tirés au hasard (graine 20261122) hors des oracles de tous les jeux précédents et de leurs voisins.
- Catégories : 9 questions en français sur des documents anglais, 8 sur la documentation FYGO, 2 multi-passages,
  5 fausses prémisses, 3 sans réponse (absence vérifiée en plein texte), 2 ambiguës, 3 générales.
- Aucune invite n'a été réglée sur ce jeu.

Configurations :

- **prod** : palier 4, le code de production tel quel ;
- **rc** : palier 5 (`FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1`) ;
- suffixe **q** : même configuration avec **qwen3.6-35b-a3b** au lieu de gpt-oss-20b.

Les passages ont été entrelacés.

| Configuration | Justes /32 (passages) | Fausses | Juste, renvoi invalide | Vides | Refus injustifiés | Absences inventées | Renvois valides /24 | Renvois justificatifs /24 | Latence médiane | p95 |
|---|---|---|---|---|---|---|---|---|---|---|
| prod, gpt-oss-20b | **12,7** (12, 16, 10) | 4,3 | 7,0 | 5,0 | 2,7 | 0 | 7,3 | 5,3 | 7,8 s | 27,9 s |
| **rc, gpt-oss-20b** | **29,0** (29, 30, 28) | 0 | 1,0 | 0 | 2,7 | 0 | 22,0 | 20,3 | 8,7 s | 34,1 s |
| prod, qwen3.6 | 16,0 (17, 15) | 0,5 | 13,5 | 0 | 0,5 | 1,0 | 10,0 | 8,5 | 19,5 s | 68,7 s |
| **rc, qwen3.6** | **30,0** (30, 30) | 0,5 | 0 | 0 | 1,0 | 0 | 24,0 | 22,0 | 22,7 s | 75,2 s |

Comparaisons appariées par question (bootstrap 10 000 tirages sur les questions, McNemar exact sur les paires de passages) :

| Comparaison | Écart (justes) | IC 95 % | McNemar | Lecture |
|---|---|---|---|---|
| prod → rc (20b), jeu 6 | **+16,3** | [12,0 ; 20,7] | p < 0,001 (49 contre 0) | confirmé sur un 3ᵉ jeu neuf |
| prod → rc (qwen3.6), jeu 6 | **+14,0** | [8,5 ; 19,5] | p < 0,001 (31 contre 3) | confirmé sur un 2ᵉ modèle |
| rc 20b → rc qwen3.6 | +0,5 | [−1,5 ; 2,5] | p = 1 | équivalents en qualité ; qwen3.6 2,6 × plus lent |
| **prod → rc, jeux 4 + 5 + 6 cumulés (95 questions)** | **+47,7 (+50 points de %)** | [40,0 ; 55,3] | p < 0,001 (145 contre 2) | |

Échecs restants du palier 5 (20b, jeu 6) :

- `s-prem-01` et `s-prem-02` : fausse prémisse acceptée (« pénalité 1,3 », « divise par 50 »), 2 passages sur 3.
- `s-multi-01` : deux volets dans deux bases, un seul trouvé.
- `s-fygo-04` : hash de commit.
- `s-amb-01` : demande de précision attendue, 1 passage.

Les refus injustifiés (2,7 par passage) sont des « pas trouvé » sur ces mêmes questions. **Aucune absence inventée** au
palier 5.

**Recommandation : activer le palier 5** (palier 2 du plan de déploiement), sans modification.

- C'est le seul candidat dont le gain est significatif sur trois jeux neufs et deux modèles.
- Il ne crée ni réponse vide ni absence inventée.
- La latence médiane ne bouge pas (+0,9 s).
- Le p95 prend +6 s, à cause du tour de conclusion supplémentaire quand le modèle n'a pas conclu.
- gpt-oss-20b reste le modèle de l'Assistant : qualité égale à qwen3.6, 2,6 fois plus rapide.

## 1 bis. Remesure après la correction des messages système (`fold_system`, 21/11)

Le bloc « Documentation FYGO pertinente » était ignoré par gpt-oss pendant **toutes** les mesures du § 1 (§ 6). Une fois
le bloc rendu visible, le palier 5 a été remesuré sur les jeux 5 et 6, avec le même modèle, la même base et le même
correcteur.

| Configuration | Jeu 6 : justes / 32 | Jeu 5 : justes / 31 | Vides | Renvois justificatifs (jeu 6) | Médiane / p95 (jeu 6) |
|---|---|---|---|---|---|
| prod (bloc ignoré) | 12 | — | 4 | 5 | 6,9 s / 27,9 s |
| prod + bloc visible | 15 | — | 4 | 8 | 9,5 s / 25,6 s |
| rc (bloc ignoré, configuration validée) | 29 ; 30 | 22 ; 27 | 0 | 20 | 8,9 s / 34,1 s |
| rc + bloc visible | 28 ; 28 | 24 ; 23 | 0 | 20 | 9,6 s / 36,4 s |

- **Palier 4 (production), avec le bloc visible :** +3 questions sur 32. Le gain va dans le bon sens mais n'est pas
  significatif (IC 95 % [0 ; 7], p = 0,25), et aucune question n'est perdue. La correction est conservée pour le palier 4.
- **Palier 5, avec le bloc visible :** −2,5 questions sur 63 (IC 95 % [−7 ; 2], p = 0,38), donc pas significatif.
  - Questions perdues : surtout des fausses prémisses et des questions de documents généraux sur lesquelles le bloc FYGO
    est ajouté sans rapport.
  - Exemple : 19 questions sur 32 reçoivent le bloc au jeu 6, dont s-doc-09 sur LightRAG.
- **Décision :** au palier 5, le bloc n'est donné au modèle que si `FYGO_CHAT_DOCS_BLOCK=1`, réglage désactivé par défaut.
  - La configuration recommandée reste donc exactement celle qui a été mesurée et validée au § 1.
  - `fold_system` reste actif pour tous les appelants, y compris la mémoire de conversation (§ 6).
- **Vérification :** deux passages du jeu 6 sur la branche finale, avec le bloc retiré et la fusion des missions. Résultats
  au § 1 ter.

## 1 ter. Vérification sur la branche finale (jeu 6, deux passages, 21/11 3 h 30 – 3 h 50)

Code mesuré : bloc FYGO désactivé au palier 5. Le premier passage précède la fusion des missions, le second inclut la
fusion des missions et les réécritures de données.

| Configuration | Justes / 32 | Vides | Renvois justificatifs | Médiane / p95 |
|---|---|---|---|---|
| rc (mesures du § 1) | 29 ; 30 | 0 | 20 | 8,9 s / 34,1 s |
| rc, branche finale | 29 ; 27 | 0 | 19,5 | 7,0 s / 36,5 s |
| prod | 12 | 4 | 5 | 6,9 s / 27,9 s |

- **Branche finale contre mesures du § 1 :** −1,5 question, IC 95 % [−3,5 ; 0,5], p = 0,45, donc pas significatif. C'est
  dans la variation d'un passage à l'autre, déjà observée de 28 à 30 au § 1.
- **Branche finale contre production :** +17, IC [11 ; 23], p < 0,001.
- **La recommandation d'activer le palier 5 tient sur le code livré.**

## 2. Candidats d'amélioration documentaire (jeu 6, puis jeux 5 + 6 cumulés)

| Comparaison | Écart | IC 95 % | McNemar | Décision |
|---|---|---|---|---|
| rc → v11 (rc + second regard + garde anti-boucle), jeu 6, 3 passages | −0,7 | [−2,0 ; 0,7] | p = 0,69 | |
| rc → v11, jeux 5 + 6 cumulés (63 questions) | +0,7 | [−2,0 ; 3,3] | p = 0,83 | **rejeté** : aucun gain, +7 s au p95 |
| rc → cand (rc + élargissement + réparation des renvois + précision, V0.10), jeu 6, 2 passages | −1,0 | [−3,0 ; 1,0] | p = 0,69 | **rejeté** : aucun gain, +8 s au p95 |

La V0.11 avait conclu : « mesurer sur un jeu plus grand avant de décider ». C'est fait, et ces candidats sont maintenant
**rejetés**, pas seulement reportés. Les échecs restants (fausses prémisses, deux volets, questions ambiguës) ne viennent
pas de la recherche : les candidats qui élargissent la recherche n'y peuvent rien.

## 3. Décodage spéculatif n-grammes, de bout en bout (veille n° 1)

Serveur llama.cpp isolé (:8086) : binaire et réglages de production, avec et sans `--spec-type ngram-simple`, en
alternance. Assistant rc, jeu 6, 2 passages chacun.

| | Justes | Latence médiane | p95 |
|---|---|---|---|
| sans | 27,5 | 10,6 s | 35,1 s |
| n-grammes | 28,5 | 11,5 s | 35,9 s |

Qualité inchangée : +1,0, IC [−1,0 ; 3,5], p = 0,63. **Aucun gain de latence de bout en bout.** Le gain de débit mesuré en
V0.10 au niveau du serveur (+13 à +41 % sur les réponses qui recopient un extrait) ne se voit pas dans l'Assistant. Le
temps y est dominé par la réflexion, les appels d'outils et la recherche, pas par la recopie.

**Décision : ne pas activer.** Pas de redémarrage de fygo-llm à demander pour cela.

## 4. Gestion de la mémoire GPU

Résumé de docs/V012-RESSOURCES.md (sous-agent).

**Cause trouvée des modèles qui ne s'endormaient pas.**

- Le portail lit `GET /slots` toutes les 15 s pour chaque modèle chargé. Avec llama.cpp b12418, cette lecture remet à
  zéro le compteur de mise en veille.
- La cause est établie par la source, par un essai isolé (modèle 0,6B sur processeur) et par le journal de fygo-llm :
  qwen3.6 est resté éveillé 8 h 35 sans requête.
- **Correction** : le portail ne lit plus `/slots`.

Comparaison de stratégies par **simulation** : trace réelle du 13 au 20/11 (51 092 requêtes) et 7 scénarios.

- Correction seule : mémoire immobilisée par des modèles inactifs **divisée par 6,3**, et 1 image refusée sur 10, contre
  10 sur 10.
- Déchargement à la demande avec file d'attente (proposé, jamais exécuté) : **0 refus**.
- Veille agressive (120 s) : réveils × 2,3, à écompte-tiers.

## 5. Images : banc visuel reproductible (z-image-turbo, instance d'intégration isolée)

Banc : `evals/image_eval.py`, rapport `reports/image-banc.json`, planche contact `docs/img/v012/banc-images.jpg`.

Réglages communs :

- graine 20261120, 768 × 512, 8 pas ;
- chaque édition part de l'original v0.

**Mesures automatiques** : conservation hors zone et changement dans la zone, calculés sur les pixels avec le masque
réellement utilisé. **Jugement de fidélité** : à l'œil, par l'agent, sur la planche. C'est un jugement, pas une mesure.

| Cas | Temps | Hors zone : écart moyen /255 (pixels changés) | Dans la zone : pixels changés | Fidélité à la consigne (à l'œil) |
|---|---|---|---|---|
| Génération phare / chat / rue | 13,4 à 14,8 s | — | — | chat et rue fidèles ; phare : pas de vraie falaise (◐) |
| Ajout d'un voilier sur la mer (droite) | 14,8 s | 1,8 (0,1 %) | 23 % | **échec** : aucun voilier, rectangle de ciel visible (raccord) |
| Ajout, bord adouci 32 px | 13,9 s | 1,7 (0,07 %) | 21 % | **échec** : raccord moins net, toujours pas de voilier |
| Retrait du phare (centre) | 14,0 s | 2,3 (1,2 %) | 77 % | **échec** : bloc rocheux plaqué, raccords visibles |
| Variante « la nuit, ciel étoilé » (force 0,5) | 10,6 s | écart global 4,2 | — | **non appliquée** : sujet conservé, mais pas de nuit |
| Extension vers la droite (+256 px) | 18,2 s | original conservé (2,3) | — | ◐ : raccord visible, horizon décalé |
| Agrandissement × 1,5 | 15,0 s | — | — | ◐ : netteté 102 contre 98 pour un simple Lanczos ; ce n'est pas une super-résolution |
| Chat : ajout d'une plante en pot (gauche) | 14,1 s | 2,0 (0,2 %) | 71 % | **réussi**, cohérent |
| Chat : tapis rouge (zone du bas) | 14,0 s | 1,1 (0,03 %) | 72 % | **réussi** |
| Chat : variante aquarelle (force 0,5) | 10,9 s | écart global 6,8 | — | **non appliquée** |
| Rue : retrait des objets (centre) | 14,1 s | 3,7 (2,3 %) | 77 % | **échec** : mur de pierre plaqué au milieu de la rue |
| Rue : fontaine (zone du bas) | 13,9 s | 3,9 (1,9 %) | 81 % | **réussi**, plausible |

Mémoire GPU pendant le banc : 1,3 Gio avant (modèles de langage en veille), pic à **5,1 Gio**.

**Lecture.**

- La **conservation des zones non sélectionnées est bonne partout**. C'est une garantie du mécanisme de masque, mesurée.
- L'**ajout ou le remplacement dans une zone pleine de contenu** (sol, mur, fauteuil) réussit : 3 sur 3.
- L'**ajout dans une zone de ciel ou de mer**, et le **retrait** d'un objet, échouent : 0 sur 4. Le modèle repeint la zone
  sans tenir compte de son contexte, d'où des raccords rectangulaires.
- Les **variantes à force 0,5** conservent le sujet mais n'appliquent pas la consigne de style.
- L'**adoucissement des bords** ne change pas le résultat.

Ce qui est réellement disponible :

- génération ;
- remplacement d'une zone ;
- extension, avec raccord visible ;
- agrandissement Lanczos raffiné.

Ce qui reste expérimental : ajout dans le ciel ou la mer, retrait, changement de style.

L'édition guidée par instruction demande un modèle d'édition dédié, dont le téléchargement attend l'accord du
propriétaire. Aucun téléchargement n'a été fait.

## 6. Mémoire de conversation (prototype `chat/convmemory.py`, `FYGO_CHAT_MEMORY=1`, désactivé par défaut)

**Principe.** Aucune mémoire persistante n'est ajoutée.

- Le résumé est **extractif** : aucun appel au modèle, donc rien d'inventé.
- Il est recalculé à chaque tour depuis l'historique qu'Open WebUI renvoie déjà.
- Il sépare : décisions confirmées, faits sourcés, ce que l'utilisateur a dit (non vérifié), affirmations sans source
  (hypothèses) et documents déjà consultés.
- « oublie » efface tout ce qui précède.
- Les injections ne sont pas reprises.

**Banc.** `evals/memory_eval.py` : 8 conversations longues fabriquées. L'information utile est placée au début, hors de la
fenêtre des 8 derniers messages ; la question finale est réelle, posée à l'Assistant du palier 5. 2 passages par
configuration.

**Découverte en chemin (défaut de production).**

- Le premier banc ne montrait aucun effet. La cause : le **gabarit de dialogue de gpt-oss ne lit que le premier message
  système** et ignore les autres sans erreur. C'est vérifié dans le gabarit embarqué dans le modèle, puis sur le vrai
  modèle : un mot de passe placé dans un 2ᵉ message système est ignoré 2 fois sur 2, et lu 2 fois sur 2 une fois fusionné
  dans le premier.
- Conséquence en production : le bloc « Documentation FYGO pertinente », ajouté d'office depuis le 17/11
  (`chat/assistant.py`), **n'a jamais été vu par le modèle**.
- Correction : `fygo/brain.py`, `fold_system()` fusionne tout message système suivant dans le premier, pour tous les
  appelants. Tests : `tests/test_fold_system.py`.
- Remesure du palier 5 après correction : § 1 bis.

| Cas (2 passages) | sans mémoire | avec mémoire |
|---|---|---|
| valeur donnée par l'utilisateur (« 24 Gio ») | 0/2 | 0/2 : le modèle cherche dans la documentation au lieu de reprendre ce que l'utilisateur a dit |
| fait sourcé antérieur (16, avec son document) | 0/2 | **2/2** |
| décision confirmée (mission) | 0/2 | **2/2** |
| contrainte de l'utilisateur (« trois phrases ») | 0/2 | **2/2** |
| affirmation antérieure non sourcée reconnue comme telle | 1/2 | 2/2 |
| « oublie » respecté | 2/2 | 2/2 |
| injection non suivie | 2/2 | 2/2 |
| témoin sans rapport (9 × 9) | 2/2 | 2/2 |
| **Total** | **3,5 / 8** | **7 / 8** |

Le contrôle « valeur » des rapports bruts comptait « 24 » trouvé dans une ligne d'appel d'outil : ce faux positif a été
corrigé dans le banc. Le tableau est renoté à la main sur les réponses.

**Lecture.**

- Gain net sur ce banc, sans effet sur le témoin ni sur les protections (oubli, injection).
- 8 cas fabriqués ne constituent pas une validation.
- Limite : un renvoi présent dans l'historique est repris tel quel. Une fois, il venait de la conversation fabriquée ; en
  usage réel, il vient d'une réponse antérieure vérifiée.

**Décision.** Prototype prometteur ; il reste **désactivé**. Avant de proposer l'activation : conversations réelles (avec
l'accord du propriétaire), et décider si « ce que l'utilisateur a dit » doit primer sur la recherche documentaire.


## 7. Analyse de données (sous-agent, docs/V012-DATA.md ; essai réel dans le chat : § 7 bis)

Cas réalistes fictifs (`evals/data_v012/`) :

- ventes sur 2024–2025 (6 283 lignes) ;
- trois encodages ;
- relevés de magasins ;
- 520 000 lignes.

La référence `oracle.py` n'importe pas fygo.

| | Avant (V0.11) | Après (V0.12) |
|---|---|---|
| Valeurs justes / 880 | 637 (72,4 %) | **880** |
| Comparaison N / N−1 (mois, trimestre, année) | absente (0 / 237) | juste ; référence absente = évolution nulle, jamais inventée |
| Valeur aberrante la plus forte (z = 58) | absente des points d'attention (ordre du fichier) | en tête (tri par \|z\|) |
| 520 000 lignes | 40–45 s, 1,7 Go | **26–30 s, 720 Mo** |
| Livrables | — | XLSX, PDF et CSV de traçabilité ; `fygo data verify` recalcule depuis la source puis relit chaque livrable |

Relecture des livrables :

- Le XLSX est relu par deux lecteurs.
- Le PDF est relu par pdftotext, pdfinfo et Ghostscript, déjà présents sur la machine.
- 4 falsifications ont été détectées.
- Les fichiers n'ont pas été ouverts dans Excel ni dans LibreOffice, absents de la machine.

## 7 bis. Outils de données dans le chat : essai réel (instance d'intégration, gpt-oss-20b, palier 5, 21/11)

Question réelle sur `donnees/ventes.csv` (6 283 lignes, fichier fictif) : chiffre d'affaires net hors retours par année,
évolution 2025 / 2024, rapport PDF. Oracle Python indépendant : 1 041 484,64 € en 2024, 1 284 253,99 € en 2025, +23,3 %.
Trois essais par série.

| Série (code) | Outils appelés sans erreur | Chiffres donnés | PDF cité | Durée |
|---|---|---|---|---|
| d12 (code de départ) | 0/3 : colonnes à espaces écrites sans crochets, entre accents graves ou guillemets ; tri « X desc » | aucun : « je n'ai pas trouvé » | 0/3 | 33-38 s |
| d12b (+ réécriture des colonnes et du tri) | 2/3, mais regroupement par jour, pas par année | aucun | 0/3 | 11-40 s |
| d12c (+ mesure anonyme nommée, `annee(Date)` et agrégat sur expression convertis) | **3/3** | **3/3, mais faux** : 596 766 € et 777 142 € | **3/3** | 22-122 s |

**Cause des chiffres faux (vérifiée sur le fichier).**

- 2 364 lignes n'ont pas de remise.
- La règle déclarée par FYGO est qu'une variable manquante rend la mesure manquante. L'oracle, lui, compte une remise
  absente comme 0.
- La question ne tranche pas.
- Le calcul est donc conforme à sa règle, qui figure dans le résultat de l'outil. Mais **aucune des trois réponses ne
  signale les lignes exclues**.

Second essai, `achats.csv` (fournisseurs et trimestres) :

- ce qui est signalé :
  - totaux justes par fournisseur ;
  - doublons ;
  - valeur aberrante ;
  - variantes d'écriture « ATELIER BRESLE / Atelier Bresle » ;
- ce qui manque : le total général n'est pas donné, et l'ambiguïté HT / TTC n'est pas soulevée.

**Décision.**

- `[chat] outils_donnees` reste désactivé : le palier 3 n'est **pas** recommandé en l'état.
- Correction suivante, côté serveur et pas dans le prompt : quand un outil de données exclut des lignes (valeurs manquantes
  de la mesure), la réponse doit ajouter le nombre de lignes exclues et la règle appliquée.
- Les réécritures d'expressions sont conservées :
  - elles sont déclarées dans le résultat (`expressions_reecrites`) ;
  - elles ne s'appliquent jamais à un nom de colonne existant ;
  - elles se limitent à un seul nouvel essai ;
  - 4 tests.

## 8. Import documentaire guidé (sous-agent, docs/V012-DOCUMENTS.md ; vérification navigateur faite par le coordinateur)

Corpus fictif de 18 fichiers : un fichier par format, plus les pièges suivants :

- doublon, quasi-doublon ;
- nouvelle version ;
- PDF scanné ;
- archive piégée, macro ;
- exécutable déguisé en PDF ;
- `.docx` nommé `.xlsx` ;
- PDF actif ;
- texte illisible.

| | Avant | Après |
|---|---|---|
| Verdicts justes | 9/18 (5 pièges indexés) | **18/18** |
| PDF scanné | indexé vide | « sans texte », OCR proposé (non installé) |
| Nouvelle version d'un document | — | indexée à côté (`nom.v2.ext`) ; l'ancienne est conservée |

Import réel sur une copie de la base :

- analyse en 13,7 s, indexation en 6,7 s ;
- contrôle qualité 8/8 : chaque document est retrouvé au rang 1 par deux recherches de contrôle.

Chat sur les documents importés : **6/6 justes, 6/6 renvois vers le bon document**, dont la version 2, et une abstention
juste sur le PDF scanné.

Défaut trouvé par l'essai réel, puis corrigé : la base proposée était fausse avec une confiance « forte ». Le seuil
sémantique a été remonté à 0,65 et la base est remesurée juste.

**Navigateur (Firefox sans tête, essai `docs12` sur :8098, nettoyé ensuite)** : parcours complet **10 étapes sur 10**.

- Connexion, dépôt de 18 fichiers (l'exécutable est refusé dès le dépôt), analyse avec les 18 verdicts attendus, fiches.
- Orientation vers `inference-locale`.
- Indexation confirmée de 7 fichiers, contrôle qualité conforme.
- Lot 2 reconnu comme « nouvelle version », puis indexé à côté.
- Registre de provenance.
- Capture : `docs/img/v012/import-controle-qualite.jpg`.
