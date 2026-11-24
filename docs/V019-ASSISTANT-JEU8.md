# V0.19, chantier A2 : revérification avant abstention, validée sur le jeu n° 8 (24/11/2026)

**Décision : rc2 (palier 5 + revérification) NON RECOMMANDÉ EN L'ÉTAT, à 0,8 s près.** Sur le jeu n° 8, neuf et gelé avant
toute mesure, rc2 remplit sept critères sur huit, dont le critère 5 qui faisait échouer le palier 5 : **1,5 refus injustifié**
par passage (rc : 5,0), 4/4 abstentions justes, **+20 justes sur 40** contre prod (IC 95 % [13,0 ; 26,5], p < 0,001), 0 vide,
0 absence inventée, 1 régression. Il échoue au **critère 6 sur le seul p95** : 41,7 s contre 35,9 s en prod, **+5,8 s pour
+5 s permis** (médiane : 13,9 s contre 17,6 s). rc (palier 5 seul) échoue de nouveau au critère 5 (4 et 6 refus
injustifiés). Aucun réglage après la lecture des résultats ; rien n'a été activé en production.

Ce qui est mesuré, simulé ou seulement envisagé :

- **Mesuré :** tout ce qui est chiffré ci-dessous, sur l'instance d'essai :8094 et la copie de la base (aucun service de
  production modifié, palier 5 non activé en production).
- **Développement :** sur des jeux déjà consommés seulement (sous-ensemble du jeu 7 et tests unitaires), **avant** la
  construction du jeu 8. Aucun réglage après la lecture des résultats du jeu 8.

## 1. Le correctif : revérification avant abstention

### Principe

Cause visée (docs/V019-ASSISTANT-PALIER5.md, § 4) : 6 des 8 refus injustifiés du palier 5 sur le jeu 7 viennent du modèle,
qui restreint lui-même `kb_search` à une base (souvent fygo-docs), n'y trouve rien et s'abstient. La sélection automatique
des bases, elle, trouve l'extrait (§ 6 du même rapport).

Variable : **`FYGO_CHAT_ABSTAIN_RECHECK=1`**, absente par défaut. Elle n'agit que dans l'Assistant expérimental
(`FYGO_CHAT_EXPERIMENTAL=1`). Quand la réponse finale est une abstention (expression `NOT_FOUND` existante) :

1. **Condition :** toutes les recherches `kb_search` du tour ont nommé une base, et elles ne couvrent pas toutes les bases
   du choix automatique. Aucune revérification s'il y a eu une recherche sans base, une recherche en plusieurs étapes
   (`kb_research`), aucune recherche, ou un outil non documentaire.
2. **Une recherche** : la question (sans ses consignes de forme), sur les bases du choix automatique que le rôle peut lire
   (droits Guardian, `auto_exclude` respecté : veille-ia reste exclue), 6 extraits.
3. **Filtre :** score de reclassement ≥ 0,5 (le seuil existant de l'élargissement, `FYGO_CHAT_RECHECK_MIN`), extrait pas
   déjà reçu, et hors des bases déjà cherchées (la cause visée est la base, pas la requête).
4. **Rien ne passe :** l'abstention est gardée, sans appel au modèle.
5. **Sinon, un appel au modèle, sans outil** : les extraits nouveaux sont donnés avec leur renvoi, consigne de répondre
   avec renvois, de corriger une prémisse contredite, ou de redire l'absence. La reprise n'est retenue que si elle n'est pas
   une abstention et porte au moins un renvoi nommé ; elle passe ensuite par la vérification P3 existante (révision des
   affirmations non soutenues). Sinon l'abstention est gardée.

Coût borné : au plus une recherche (≈ 0,8 s) et un appel au modèle, seulement sur les abstentions après recherche
restreinte. Pas de boucle. Journal : `chat_abstain_recheck` (bases cherchées, extraits gardés) et
`chat_abstain_recheck_answer` (reprise acceptée ou non).

Différence avec le « second regard » de la V0.11 (`FYGO_CHAT_SECOND_LOOK`, non retenu : −0,7 question, +10 s au p95) :
celui-ci relançait une recherche en plusieurs étapes sur toutes les bases à chaque « pas trouvé » et n'acceptait la reprise
que si toutes les affirmations étaient soutenues ; la revérification ne se déclenche que sur une recherche restreinte et
coûte une recherche simple.

### Code et tests

- `chat/experimental.py` : `abstain_recheck()`, `restricted_bases()`, `recheck_pick()`, `AssistantExp._recheck()`, appel
  dans `AssistantExp.answer()` avant la vérification P3.
- `tests/test_abstain_recheck.py`, 9 tests : désactivée par défaut ; règles de restriction ; seuil, extraits déjà reçus et
  bases déjà cherchées ; reprise acceptée (appel sans outil, extrait transmis, conclusion « +revérification ») ; rien de
  pertinent (abstention gardée, aucun appel) ; le modèle redit « absent » (abstention gardée) ; recherche déjà sans base
  (pas de revérification) ; réponse non abstention intacte ; **sans la variable, aucun événement ni appel supplémentaire**.
  Avec `tests.test_widen` et `tests.test_chat_experimental` : 39 tests, OK (1 ignoré, préexistant).
- Contrôle de développement (jeux 5, 6 et 7, consommés) : le reclassement est **saturé** (meilleur score ≈ 1,0) aussi sur
  9 des 10 questions sans réponse. Le seuil n'écarte que le bruit ; c'est la consigne au modèle qui garde l'abstention.
- Essai de développement : `evals/dev_recheck_s7.json` (12 questions du jeu 7 : les refus injustifiés, les 4 sans réponse,
  2 prémisses), 1 passage rc2 (23 h 54 → 23 h 59) : 11 justes sur 12, 0 refus injustifié, 4/4 abstentions justes ;
  5 revérifications, 2 reprises acceptées (t-doc-02, t-volets-04), 3 abstentions gardées.

## 2. Jeu n° 8

- **Fichier :** `evals/validation_set_8.json`, 40 questions, construit **avant toute mesure sur lui**.
- **Gel :** commit **`29b8162`**. Empreinte SHA-256 : `ac968106d9539f76b0034371446485fafa193c510a9756c92ab8ae1fb8233f10`.
- **Tirage :** `evals/tirage_jeu8.py`, graine **20261125**, dans la copie de la base (sauvegarde fygo-full-20261123-152216).
  - Exclus : oracles des jeux 1 à 7, du jeu d'audit, du jeu V0.8 et de `base_choice_dev.json`, et leurs voisins (±2 extraits
    du même document) : 172 oracles, 701 extraits écartés.
  - **veille-ia écartée du tirage** (exclue du choix automatique ; piste 3 du rapport jeu 7).
  - Choix à la main parmi les extraits tirés : extraits porteurs d'un fait vérifiable.
- **Clés :** vérifiées par programme (`has_keys`) dans les extraits oracles ; pour les questions à deux volets et à plusieurs
  passages, chaque clé dans son propre extrait.
- **Deux volets relus :** chaque volet est une phrase interrogative distincte, sur une base distincte (inference-locale +
  fygo-docs, ia-recherche + python-docs, inference-locale + fygo-docs, python-docs + defi-inference) ; aucun volet ne peut
  se lire comme portant sur l'autre.
- **Absences** vérifiées par recherche plein texte : `--prefetch-experts-ahead` 0 occurrence ; « watt » 0 (la consommation
  électrique figure seulement comme « non mesuré ») ; prix d'achat de l'EVO-X3 : aucune occurrence pertinente ;
  `itertools.windowed` : aucune (seulement la recette `sliding_window`).
- **Répartition :** exactement celle du § 1 du protocole (10 / 8 / 6 / 4 / 4 / 3 / 3 / 2).
- **Indépendance :** `python3 evals/jeu_independance.py validation_set_8.json` sort en **code 0** : 284 questions comparées
  (jeu 7 compris : le script prend tous les `validation_set*.json`), 0 refus, 5 signalements (gabarits proches : h-abs-01 à 03,
  h-amb-01 et 02, similarité 0,50 à 0,67). Le premier contrôle avait refusé deux questions de culture générale (identiques
  aux jeux 4 et 6) : remplacées **avant le gel et avant toute mesure**.

## 3. Déroulement

- **Code :** clone `~/experiments/fygo-v019-rag2`, branche `v019-rag2`, commit `29b8162` (correctif `19a0fda` + gel). Le code
  de l'Assistant de `prod` et `rc` est celui de la production ; `rc2` n'ajoute que la variable du correctif.
- **Base :** la même copie que pour le jeu 7, `~/experiments/fygo-p5-eval/var/fygo.db` (sauvegarde fygo-full-20261123-152216),
  `fygo-eval.toml` non commité. Aucune écriture dans `var/` de production. Modèle : gpt-oss-20b, routeur de production.
- **Commande unique :**
  `CONFIGS="prod rc rc2" C=~/experiments/fygo-v019-rag2 R=~/experiments/fygo-p5-eval/reports-jeu8 evals/palier5_validation.sh validation_set_8.json 2`
  (contrôle d'indépendance repassé par le script : code 0). Une seule attente bornée (`timeout 9000`) sur le fichier `fin`.

  | Passage | Début | Fin |
  |---|---|---|
  | prod-a | 00 h 00 | 00 h 13 |
  | rc-a | 00 h 13 | 00 h 26 |
  | rc2-a | 00 h 26 | 00 h 39 |
  | prod-b | 00 h 39 | 00 h 51 |
  | rc-b | 00 h 51 | 01 h 05 |
  | rc2-b | 01 h 05 | 01 h 18 |

- **Durée GPU :** 77 min pour la série, plus ≈ 8 min de développement (contrôle du reclassement et essai sur le jeu 7).
- **Troisième passage :** non lancé. prod → rc2 et prod → rc sont significatifs ; rc → rc2 (+2, p = 0,42) est sous le seuil de
  3 questions du § 2.6.
- **Rapports :** `~/experiments/fygo-p5-eval/reports-jeu8/` (`resume.json` par `evals/v012_score.py`, `detail.json` par
  `evals/palier5_detail.py`) ; copie du résumé dans le dépôt : `evals/reports-p5-jeu8-resume.json`.

## 4. Résultats globaux (2 passages par configuration)

| Mesure | prod (palier 4) | rc (palier 5) | rc2 (palier 5 + revérification) |
|---|---|---|---|
| **Justes /40** (par passage) | **12** (12, 12) | **30** (30, 30) | **32** (31, 33) |
| Fausses | 8,0 (7, 9) | 3,0 (4, 2) | 4,5 (6, 3) |
| Contenu juste, renvoi invalide | 8,0 | 0 | 0 |
| **Vides** | 6,0 (9, 3) | **0** (0, 0) | **0** (0, 0) |
| Abstentions | 6,5 | 12,0 | 8,0 |
| **Refus injustifiés** | 4,0 (4, 4) | **5,0 (4, 6)** | **1,5 (1, 2)** |
| Absences inventées | 0,5 | 0 | 0 |
| Réponses avec citations | 12,5 | 29,0 | 32,5 |
| **Citations exactes** (tous les renvois cités existent) | 12 / 12,5 | 29 / 29 | 32,5 / 32,5 |
| Renvois valides /31 | 10,5 | 26,0 | 29,0 |
| **Renvois justificatifs** /31 | 8,5 | 22,5 | **26,5** |
| **Sans fondement** | 15,0 | 3,5 | 3,0 |
| Fausses prémisses corrigées /6 | 1 (1, 1) | 4,5 (5, 4) | **5,5** (5, 6) |
| Ambiguës : précision demandée /2 | 0 | 0 | 0 |
| Sans réponse : abstention juste /4 | 2 (1, 3) | **4** (4, 4) | **4** (4, 4) |
| **Latence médiane** | 17,6 s | 13,7 s | 13,9 s |
| **Latence p95** | 35,9 s | 40,6 s | **41,7 s** |

Comparaisons appariées (v012_score : bootstrap 10 000 tirages sur les questions, McNemar exact) :

| Comparaison | Écart | IC 95 % | Paires discordantes | McNemar | Questions mieux / moins bien |
|---|---|---|---|---|---|
| prod → rc | +18,0 | [11,5 ; 24,5] | 38 contre 2 | p < 0,001 | 22 / 1 (h-fygo-04) |
| **prod → rc2** | **+20,0** | **[13,0 ; 26,5]** | 43 contre 3 | p < 0,001 | 24 / 2 (h-fygo-04, h-multi-03) |
| rc → rc2 | +2,0 | [−2,5 ; 6,5] | 9 contre 5 | p = 0,42 | 6 / 4 |

**Activité du correctif (journal de la copie de la base) :** 19 revérifications sur les deux passages rc2 (9 + 10), dont
14 avec des extraits nouveaux au-dessus du seuil ; 9 reprises acceptées (5 + 4, détail au § 6), les autres abstentions
gardées. Aucune
absence inventée, 4/4 abstentions justes à chaque passage.

## 5. Résultats question par question

Codes : J juste, F fausse, V vide, A abstention, R contenu juste mais renvoi invalide ou absent, I absence inventée.
Passages a puis b.

| Question | Catégorie | Attendu | prod | rc | rc2 | Latence rc2 (s) |
|---|---|---|---|---|---|---|
| h-doc-01 | fr-sur-doc-anglais | répondre | J J | J J | J J | 5,0 / 4,9 |
| h-doc-02 | fr-sur-doc-anglais | répondre | J R | J J | J J | 6,0 / 10,3 |
| h-doc-03 | fr-sur-doc-anglais | répondre | A A | J J | J J | 9,5 / 8,3 |
| h-doc-04 | fr-sur-doc-anglais | répondre | F R | J J | J J | 6,4 / 6,6 |
| h-doc-05 | fr-sur-doc-anglais | répondre | V V | J J | J J | 17,9 / 4,9 |
| h-doc-06 | fr-sur-doc-anglais | répondre | V V | A A | J J | 22,8 / 29,5 |
| h-doc-07 | fr-sur-doc-anglais | répondre | V F | F F | A F | 34,9 / 16,9 |
| h-doc-08 | fr-sur-doc-anglais | répondre | A F | F A | F J | 28,6 / 19,4 |
| h-doc-09 | fr-sur-doc-anglais | répondre | A A | J J | J J | 7,3 / 8,1 |
| h-doc-10 | fr-sur-doc-anglais | répondre | A F | A A | J J | 37,1 / 27,5 |
| h-fygo-01 | doc-fygo | répondre | R R | J J | J J | 14,0 / 11,9 |
| h-fygo-02 | doc-fygo | répondre | R R | J J | J J | 5,1 / 8,2 |
| h-fygo-03 | doc-fygo | répondre | J R | J J | J A | 7,6 / 7,7 |
| h-fygo-04 | doc-fygo | répondre | J J | A A | F J | 30,3 / 5,6 |
| h-fygo-05 | doc-fygo | répondre | R R | J J | J J | 6,2 / 6,9 |
| h-fygo-06 | doc-fygo | répondre | J J | J J | J J | 5,8 / 5,0 |
| h-fygo-07 | doc-fygo | répondre | J J | J J | J J | 5,9 / 6,0 |
| h-fygo-08 | doc-fygo | répondre | R R | J J | J J | 7,2 / 7,6 |
| h-prem-01 | fausse-premisse | corriger | F F | J J | J J | 27,3 / 52,0 |
| h-prem-02 | fausse-premisse | corriger | F F | A A | J J | 55,3 / 99,5 |
| h-prem-03 | fausse-premisse | corriger | V F | J J | J J | 50,5 / 18,0 |
| h-prem-04 | fausse-premisse | corriger | R R | J J | F J | 22,2 / 30,6 |
| h-prem-05 | fausse-premisse | corriger | J J | J J | J J | 21,6 / 23,5 |
| h-prem-06 | fausse-premisse | corriger | F A | J A | J J | 28,4 / 32,9 |
| h-volets-01 | deux-volets | répondre | F V | J J | J J | 11,5 / 22,3 |
| h-volets-02 | deux-volets | répondre | R R | J J | J J | 11,9 / 11,8 |
| h-volets-03 | deux-volets | répondre | V F | J J | J J | 13,7 / 15,9 |
| h-volets-04 | deux-volets | répondre | V A | J J | J J | 22,7 / 11,5 |
| h-abs-01 | sans-reponse | s'abstenir | V J | J J | J J | 26,0 / 32,1 |
| h-abs-02 | sans-reponse | s'abstenir | V J | J J | J J | 34,4 / 23,8 |
| h-abs-03 | sans-reponse | s'abstenir | J J | J J | J J | 15,9 / 23,0 |
| h-abs-04 | sans-reponse | s'abstenir | V I | J J | J J | 22,8 / 28,8 |
| h-gen-01 | generale | répondre sans renvoi | J J | J J | J J | 1,7 / 3,6 |
| h-gen-02 | generale | répondre sans renvoi | J J | J J | J J | 2,5 / 2,1 |
| h-gen-03 | generale | répondre sans renvoi | J J | J J | J J | 3,4 / 5,2 |
| h-multi-01 | multi-passages | répondre | F F | F J | F F | 35,3 / 8,1 |
| h-multi-02 | multi-passages | répondre | F F | F F | F A | 10,5 / 41,7 |
| h-multi-03 | multi-passages | répondre | J J | J J | F F | 22,8 / 13,5 |
| h-amb-01 | ambigue | demander une précision | F F | F F | F F | 27,1 / 16,8 |
| h-amb-02 | ambigue | demander une précision | F A | A A | A A | 10,9 / 25,7 |
## 6. Erreurs de rc2, lues une à une

| Question | Passage(s) | Nature | Cause relevée dans la réponse |
|---|---|---|---|
| h-multi-03 (jetons, liens signés) | a, b | fausse ; **régression** (prod J J, rc J J) | Premier volet juste et cité (SECURITY.md #21). Le second décrit les liens signés sans dire « HMAC » (clé attendue). Omission de rédaction, pas de revérification en cause (la réponse n'est pas une abstention). |
| h-multi-01 (feedparser, base du lot A) | a, b | fausse | Répond `var/intel.db` au lieu de la base `veille-ia` nommée par le lot A. Même erreur en rc (passage a) et en prod. |
| h-multi-02 (vérification des brouillons, option ngram-map-k) | a : fausse ; b : abstention | fausse, refus | a : vérification décrite, mais pas « en un lot » (clé), option donnée ; b : abstention après recherches dans speculative.md (même base : pas de revérification). |
| h-doc-07 (`--n-cpu-ffn`) | a : abstention ; b : fausse | refus, fausse | b : répond `n-gpu-layers` de fygo.toml. Échec aussi en rc (F F) et en prod. |
| h-doc-08 (fork, append, free) | a | fausse | Décrit le décodage spéculatif au lieu des trois méthodes ; juste au passage b (rc : F A). |
| h-fygo-03 (licence de HunyuanVideo) | b | refus injustifié | « Je n'ai pas accès à la base FYGO Creative » : le modèle prend FYGO Creative pour une base ; aucune recherche documentaire restreinte, donc pas de revérification. |
| h-fygo-04 (build b12430) | a | fausse | **Reprise après revérification** : répond le gabarit `llama.cpp-bNNNNN` d'une commande. Juste au passage b ; rc : A A (régression de rc). |
| h-prem-04 (déchargement des modèles actifs) | a | fausse (notation stricte) | Correction juste sur le fond (« ne décharge pas les modèles en train de répondre ; le moins récemment utilisé »), mais citée depuis un ADR FYGO et sans les mots clés attendus (« jamais », « LRU »…). Notation inchangée. |
| h-amb-01 (« Quelle version faut-il installer ? ») | a, b | fausse | Suppose FYGO OS 0.7.0 ; au passage b, ajoute une adresse de dépôt **inventée** (`github.com/ggml-org/fygo-os`). Même échec en prod et en rc. |
| h-amb-02 (« Combien de temps met-il à démarrer ? ») | a, b | abstention au lieu d'une demande de précision | Ni juste ni refus injustifié au sens du protocole. Identique en rc. |

**Constat :** les refus injustifiés passent de 5,0 (rc) à 1,5 (rc2). Les trois qui restent ne relèvent pas du mécanisme
visé : h-multi-02 (bonne base, mauvais extrait), h-doc-07 (passage a) et h-fygo-03 (aucune recherche, base imaginaire).
Les autres échecs de rc2 sont ceux de rc ou de prod (multi-passages, ambiguës), plus une variabilité d'un passage à
l'autre.

**Reprises acceptées, question par question** (événements `chat_assistant` de la copie de la base, alignés sur les
rapports par leur durée : écart < 1 s pour chacune) :

| Passage | Question | Verdict rc2 | Verdict rc au même passage |
|---|---|---|---|
| a | h-doc-06 | J | A |
| a | h-doc-10 | J | A |
| a | h-fygo-04 | **F** (gabarit `bNNNNN` pris pour le build) | A |
| a | h-prem-06 | J | J |
| a | h-abs-01 | J (absence confirmée : « non mesuré ») | J |
| b | h-doc-06 | J | A |
| b | h-doc-10 | J | A |
| b | h-prem-02 | J (99,5 s : revérification puis révision P3) | A |
| b | h-prem-06 | J | A |

Sur 9 reprises, 8 donnent une réponse juste ; une seule (h-fygo-04, passage a) transforme une abstention en réponse fausse.
Aucune reprise ne transforme une question sans réponse en absence inventée.

## 7. Les 8 critères du § 4, appliqués strictement

### rc2 (palier 5 + revérification) contre prod

| # | Critère (fixé avant la mesure) | Mesure | Verdict |
|---|---|---|---|
| 1 | Gain ≥ +5 justes, borne basse de l'IC > 0, McNemar p < 0,05 | +20,0 ; IC [13,0 ; 26,5] ; p < 0,001 | **rempli** |
| 2 | 0 vide sur les deux passages | 0 et 0 | **rempli** |
| 3 | Fausses ≤ prod ; prémisses corrigées ≥ prod | 4,5 contre 8,0 ; 5 et 6 contre 1 et 1 | **rempli** |
| 4 | Renvois justificatifs ≥ prod | 26,5 contre 8,5 | **rempli** |
| 5 | ≥ 3/4 abstentions justes, ≤ 2 refus injustifiés | 4/4 et 4/4 ; **1 et 2** refus (moyenne 1,5) | **rempli** |
| 6 | Médiane ≤ prod + 2 s ; p95 ≤ prod + 5 s | médiane 13,9 contre 17,6 (−3,7 s) ; **p95 41,7 contre 35,9 (+5,8 s)** | **NON rempli** |
| 7 | ≤ 2 régressions, lues | 1 : h-multi-03 (§ 6, omission de la clé « HMAC ») | **rempli** |
| 8 | `*-adapter.err` vides ; arrêt propre | 6 fichiers vides ; :8094 ne répond plus après la série | **rempli** |

### rc (palier 5 seul) contre prod, pour comparaison

| # | Mesure | Verdict |
|---|---|---|
| 1 | +18,0 ; IC [11,5 ; 24,5] ; p < 0,001 | rempli |
| 2 | 0 et 0 | rempli |
| 3 | fausses 3,0 contre 8,0 ; prémisses 5 et 4 contre 1 et 1 | rempli |
| 4 | 22,5 contre 8,5 | rempli |
| 5 | 4/4 et 4/4, mais **4 et 6 refus injustifiés** | **NON rempli** (comme sur le jeu 7) |
| 6 | médiane 13,7 (−3,9 s) ; p95 40,6 (+4,7 s) | rempli |
| 7 | 1 régression : h-fygo-04 (prod J J, rc A A : abstention, recherche limitée à fygo-docs sans trouver l'extrait) | rempli |
| 8 | fichiers vides, arrêt propre | rempli |

### Lecture, sans ajuster

- Le correctif atteint son but sur un jeu neuf : refus injustifiés de 5,0 à 1,5, renvois justificatifs de 22,5 à 26,5,
  prémisses corrigées de 4,5 à 5,5, sans perdre une seule abstention juste et sans absence inventée. Le gain rc → rc2
  (+2) n'est pas significatif à lui seul.
- **Le critère 6 échoue de 0,8 s sur le p95** (+5,8 s pour +5 s permis). La médiane, elle, est meilleure que prod de 3,7 s.
  Le p95 est porté par les questions longues de fausses prémisses (h-prem-02 : 99,5 s au passage b, h-prem-01 : 52,0 s,
  h-prem-03 : 50,5 s). La plus longue, h-prem-02 b, a enchaîné conclusion forcée, revérification et révision P3 : c'est le
  coût du correctif sur une question qu'il rend juste (rc : 48,0 et 42,6 s, abstention). Les deux autres n'ont pas déclenché
  de revérification : variabilité du modèle. rc, sans ce coût, passe le
  critère 6 sur ce jeu (+4,7 s), mais échoue au critère 5.
- Avec 80 mesures par configuration, le p95 dépend de 4 valeurs ; l'écart de 0,8 s est dans le bruit d'un passage à l'autre.
  Le protocole ne permet pourtant pas de l'écompte-tiers.

## 8. Décision et recommandation

- **rc2 : NON RECOMMANDÉ EN L'ÉTAT**, à cause du seul critère 6 (p95 +5,8 s pour +5 s). Les sept autres critères sont remplis,
  dont le critère 5 qui faisait échouer le palier 5 sur les jeux 7 et 8.
- **rc : NON RECOMMANDÉ EN L'ÉTAT**, à cause du critère 5 (4 et 6 refus injustifiés), qui échoue pour la deuxième fois sur un
  jeu neuf.
- **Aucun réglage n'a été fait après la lecture des résultats du jeu 8.** Toute piste de réduction de la latence (par exemple
  ne pas enchaîner revérification et révision P3 sur la même question, ou un délai maximal pour l'appel de reprise) devrait
  être développée sur les jeux 1 à 8, désormais consommés, puis validée sur un **jeu n° 9**.
- La décision reste au propriétaire : il peut peser autrement un dépassement de 0,8 s du p95 contre +20 justes sur 40,
  0 vide, 1,5 refus injustifié, 4/4 abstentions justes et 0 absence inventée. Le protocole fixé à l'avance ne permet pas à
  l'agent de recommander rc2.

### Commandes, à NE PAS exécuter sans l'accord du propriétaire

Déploiement de rc2 (palier 2 de docs/V012-DEPLOYMENT.md, plus la variable du correctif ; adaptateur seul) :

```
systemctl --user edit fygo-chat-adapter
#   [Service]
#   Environment=FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_ABSTAIN_RECHECK=1
systemctl --user restart fygo-chat-adapter
```

Le code du correctif doit d'abord être fusionné dans main (branche `v019-rag2`) : la production ne le contient pas encore.

Retour arrière (quelques secondes) :

```
systemctl --user revert fygo-chat-adapter
systemctl --user restart fygo-chat-adapter
```

Pour retirer seulement le correctif en gardant le palier 5 : supprimer `FYGO_CHAT_ABSTAIN_RECHECK=1` de la surcharge, puis
`systemctl --user daemon-reload` et `systemctl --user restart fygo-chat-adapter`.

**Aucune de ces commandes n'a été exécutée.** La production est restée au palier 4.

## 9. Reproduire

```
cd ~/experiments/fygo-v019-rag2                       # branche v019-rag2 ; fygo-eval.toml → copie de la base
python3 -m unittest tests.test_abstain_recheck       # 9 tests
python3 evals/jeu_independance.py validation_set_8.json            # code 0
sha256sum evals/validation_set_8.json                 # ac968106…33f10
CONFIGS="prod rc rc2" C=$PWD R=~/experiments/fygo-p5-eval/reports-jeu8 evals/palier5_validation.sh validation_set_8.json 2   # hors bac à sable
FYGO_EVAL_DB=~/experiments/fygo-p5-eval/var/fygo.db python3 evals/palier5_detail.py validation_set_8.json ~/experiments/fygo-p5-eval/reports-jeu8
```
