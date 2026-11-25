# V0.20 : latence de l'Assistant au palier 5, rc3 validé sur le jeu n° 9 (24/11/2026)

**Décision : rc3 et rc2 sont tous deux NON RECOMMANDÉS EN L'ÉTAT, à cause du critère 5 (refus injustifiés).** Le
correctif de latence atteint son but : sur le jeu n° 9, gelé avant toute mesure, rc3 remplit le critère 6 avec de la marge.
Sa médiane est de 10,5 s contre 12,9 s en prod, et son p95 de 35,4 s contre 36,2 s. Il obtient aussi **+20,5 justes sur 40**
contre prod (IC 95 % [14,5 ; 26,0], p < 0,001), 0 vide, 0 régression et 4 prémisses corrigées par passage contre 0.
En revanche, sur ce jeu, rc3 a **4 puis 3 refus injustifiés**, et rc2 **3 puis 3**, alors que le protocole en permet 2.
Le critère qui faisait échouer rc2 sur le jeu 8 (p95) passe ici pour les deux configurations. Le critère 5, rempli sur le
jeu 8, échoue sur le jeu 9. Aucun réglage n'a été fait après la lecture des résultats. Rien n'a été activé en production.

Ce qui est mesuré, simulé ou seulement envisagé :

- **Mesuré :** tous les chiffres des §§ 2 à 6. Ils viennent de l'instance d'essai :8094 et de la copie de la base
  `~/experiments/fygo-p5-eval/var` (sauvegarde fygo-full-20261123-152216). Le modèle est gpt-oss-20b, servi par le routeur
  de production en lecture seule. Aucun service fygo-* n'a été redémarré ni modifié.
- **Simulé :** une seule estimation, au § 2 : l'effet d'un plafond de durée de la révision P3, recalculé sur les mesures du
  jeu 8. Elle a seulement servi à choisir la piste. Elle n'a aucune valeur de validation.
- **Envisagé :** les pistes du § 8, qui ne sont ni développées ni mesurées.
- **Développement :** uniquement sur les jeux 7 et 8, déjà consommés. Il a eu lieu **après** le gel du jeu 9 et **avant**
  toute mesure sur lui.

## 1. Jeu n° 9 (construit et gelé avant toute mesure et tout développement)

- **Fichier et gel :** `evals/validation_set_9.json`, 40 questions, gelé par le commit **`783000d`**, seul dans son commit.
  Empreinte SHA-256 : **`96a00184ede4b24263cd30064b0c511fcab16714757a0290097385cd6a8d0824`** (vérifiée de nouveau après la
  série).
- **Tirage :** `evals/tirage_jeu9.py`, graine **20261126**, sur la même copie de la base que les jeux 7 et 8.
  - Exclus : les oracles des jeux 1 à 8, du jeu d'audit, du jeu V0.8 et de `base_choice_dev.json`, avec leurs voisins
    (±2 extraits du même document). Cela fait 210 oracles et 851 extraits écartés.
  - **veille-ia écartée** du tirage.
  - Choix à la main parmi les extraits tirés : 10 extraits pour python-docs, inference-locale et ia-recherche (22 pour un
    second tirage de python-docs et defi-inference), 8 pour defi-inference, 18 pour fygo-docs.
- **Répartition :** celle du jeu 8 et du § 1 du protocole, soit 10 / 8 / 6 / 4 / 4 / 3 / 3 / 2.
- **Clés :** vérifiées par programme (`has_keys` d'`evals/audit_run.py`) dans les extraits oracles. Pour les questions à deux
  volets et à plusieurs passages, chaque clé est vérifiée dans son propre extrait.
  - Une clé trop permissive (« AND », qui se retrouve dans tout texte anglais) a été retirée **avant le gel**.
- **Deux volets :** chaque volet est une phrase interrogative distincte, sur une base distincte :
  - ia-recherche + fygo-docs ;
  - inference-locale + python-docs ;
  - python-docs + fygo-docs ;
  - defi-inference + fygo-docs.
- **Absences :** vérifiées en plein texte sur la copie.
  - `kv-offload-ratio` : 0 occurrence.
  - `27001` : 0 occurrence.
  - `trimmed` et `trim_mean` dans python-docs : 0 occurrence.
  - « WebGPU » dans fygo-docs : 0 occurrence. Le mot n'apparaît que dans la documentation de compilation de llama.cpp.
- **Indépendance :** `python3 evals/jeu_independance.py validation_set_9.json` sort en **code 0**. Le contrôle compare le jeu
  à 324 questions (jeux 1 à 8, audit, V0.8) : 0 refus, 4 signalements de gabarits proches.
  - i-abs-01 : 0,67 avec v-inc-03 et w-inc-02.
  - i-amb-01 et i-amb-02 : 0,50.
  - Le script de validation a refait ce contrôle au lancement : code 0.

## 2. D'où viennent les queues de latence (jeux 7 et 8, consommés)

Méthode : `evals/latence_queues.py`. Il aligne chaque question des rapports bruts `~/experiments/fygo-p5-eval/reports*/` sur
son événement `chat_assistant`, puis lit les événements `llm` de la copie de la base : durée et jetons de chaque appel au
modèle. Les 6 rapports rc et rc2 ont tous été alignés, 40 questions sur 40 chacun.

| Question (passage) | Total | Chemin | Appel le plus long |
|---|---|---|---|
| h-prem-02 (rc2 b) | 99,6 s | conclusion forcée + revérification + révision | **révision P3 : 3 514 jetons, 51,7 s** |
| h-prem-01 (rc2 b) | 52,0 s | modèle + révision | **révision P3 : 2 224 jetons, 34,3 s** |
| h-prem-03 (rc2 a) | 50,5 s | modèle + révision | **révision P3 : 1 463 jetons, 24,0 s** |
| h-prem-02 (rc2 a) | 55,3 s | conclusion forcée (revérification refusée) | conclusion et reprise (13,8 s) |
| h-multi-02 (rc2 b) | 41,7 s | conclusion forcée | 4 recherches, conclusion, reprise (6,3 s), P4 (8,1 s) |
| t-multi-03 (rc b, jeu 7) | 46,5 s | modèle + révision | révision P3 : 1 928 jetons, 29,3 s |
| t-prem-04 (rc b, jeu 7) | 90,6 s | conclusion forcée | vérification de prémisse P4 : 2 × 2 048 jetons, 59 s |

**Cause principale : l'appel de révision P3**, fait avec l'effort de raisonnement par défaut et un plafond de 4 096 jetons.
Il est en général court (médiane de 323 jetons sur les 69 révisions identifiées). Mais il raisonne parfois 1 300 à 3 500
jetons, ce qui prend 20 à 52 s (6 cas sur 69).

- Sur le jeu 8, rc2 fait entrer **3 des 5 valeurs les plus hautes** (le p95 se lit au rang 76 sur 80) par cet appel.
- L'enchaînement revérification puis révision, première piste identifiée, n'apparaît qu'**une fois sur 160** réponses rc2
  (h-prem-02 b). C'est la révision qui y coûte 51,7 s, pas la reprise (7,4 s).
- Les reprises de revérification restent courtes : 14 appels, au plus 903 jetons et 13,8 s. Un délai maximal sur cet appel
  (seconde piste identifiée) n'aurait presque rien changé.

**Simulé :** une révision plafonnée à environ 15 s, recalculée sur les durées mesurées du jeu 8, aurait ramené le p95 de rc2
de 41,7 s à environ 37,1 s, sous le seuil de 40,9 s. Ce calcul a seulement servi à choisir la piste.

## 3. Le changement rc3 : révision P3 rapide

- **Variable :** **`FYGO_CHAT_FAST_REVISE=1`**, absente par défaut. Elle n'agit que dans l'Assistant expérimental.
- **Effet :** le seul appel de révision P3 passe en effort « low » (`RETRY_EXTRA`, déjà utilisé par le second essai de
  conclusion). Son plafond descend à 1 536 jetons, raisonnement compris.
- **Si le plafond est atteint :** le texte rendu est vide, et la réponse d'origine est gardée avec son avertissement P3.
  C'est le comportement existant.
- **Ce qui ne change pas :** la recherche, la conclusion, la revérification, la vérification P4 et tous les autres appels.
- **rc3** = rc2 + `FYGO_CHAT_FAST_REVISE=1`, c'est-à-dire
  `FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_ABSTAIN_RECHECK=1 FYGO_CHAT_FAST_REVISE=1`.
- **Code :** `chat/experimental.py`, avec `fast_revise()`, `revise_kwargs()` et `FAST_REVISE_TOKENS` ; l'appel `REVISE`
  passe par `**revise_kwargs()`.
  - La configuration `rc3` est ajoutée à `evals/palier5_validation.sh` et à `evals/palier5_detail.py`.
  - Commit `46df295`.
- **Tests :** `tests/test_fast_revise.py`, 4 tests.
  - La variable est désactivée par défaut.
  - **Sans la variable, aucun effet** : la requête de révision garde 4 096 jetons et l'effort par défaut.
  - Avec la variable, la révision passe en effort « low » avec 1 536 jetons, et seul cet appel change.
  - Une révision vide laisse la réponse d'origine et l'avertissement.
  - Suite complète : **1 025 tests, OK** (5 ignorés).
- **Essai de développement :** `evals/dev_lat_s78.json`, 16 questions des jeux 7 et 8 tirées des queues et de témoins.
  Un passage rc2, puis un passage rc3, de 10 h 55 à 11 h 13. Rapports dans `~/experiments/fygo-p5-eval/dev-v020/r1/`.

  | Mesure | rc2 | rc3 |
  |---|---|---|
  | Justes /16 | 12 | 12 |
  | Refus injustifiés | 1 | 0 |
  | Latence médiane / p95 | 28,7 s / 67,2 s | 24,2 s / 33,6 s |
  | Les 3 appels au modèle les plus longs | 2 897, 3 155 et 3 400 jetons (46 à 51 s) | 933 et 1 264 jetons au plus (≤ 18,5 s) |

  rc3 a été figé à ce stade, sans autre réglage.

## 4. Déroulement de la validation

- **Code :** clone `~/experiments/fygo-v020-lat`, branche `v020-lat`, commit `46df295` (gel `783000d` + correctif), issu
  de main `1415634`. `fygo-eval.toml` (non commité) est `fygo.toml` avec deux valeurs changées : `data` pointe vers la copie
  de la base, `api_key_file` vers la clé du routeur, comme au chantier A2.
- **Commande unique**, sous `flock ~/experiments/.gpu-bench.lock` à chaque passage, hors bac à sable :
  `CONFIGS="prod rc2 rc3" C=~/experiments/fygo-v020-lat R=~/experiments/fygo-p5-eval/reports-jeu9 evals/palier5_validation.sh validation_set_9.json 2`

  | Passage | Début | Fin |
  |---|---|---|
  | prod-a | 11 h 13 | 11 h 26 |
  | rc2-a | 11 h 26 | 11 h 38 |
  | rc3-a | 11 h 38 | 11 h 49 |
  | prod-b | 11 h 49 | 11 h 59 |
  | rc2-b | 11 h 59 | 12 h 10 |
  | rc3-b | 12 h 10 | 12 h 19 |

- **Temps GPU :** 65 min pour la série et 18 min pour l'essai de développement, soit **83 min**.
- **Troisième passage :** non lancé. prod → rc2 et prod → rc3 sont significatifs. rc2 → rc3 (+2,5, p = 0,125) reste sous
  le seuil de 3 questions du § 2.6 du protocole.
- **Rapports :** `~/experiments/fygo-p5-eval/reports-jeu9/`.
  - `resume.json`, produit par `evals/v012_score.py`.
  - `detail.json`, produit par `evals/palier5_detail.py`.
  - Copie du résumé dans le dépôt : `evals/reports-p5-jeu9-resume.json`.

## 5. Résultats (2 passages par configuration)

| Mesure | prod (palier 4) | rc2 | rc3 (rc2 + révision rapide) |
|---|---|---|---|
| **Justes /40** (par passage) | **13** (11, 15) | **31** (30, 32) | **33,5** (34, 33) |
| Fausses | 6,5 (7, 6) | 3,0 (3, 3) | 2,0 (1, 3) |
| Contenu juste, renvoi invalide | 8,5 | 1,0 | 0 |
| **Vides** | 9,5 (12, 7) | **0** (0, 0) | **0** (0, 0) |
| Abstentions | 3,0 | 8,5 | 8,0 |
| **Refus injustifiés** | 1,0 (1, 1) | **3,0 (3, 3)** | **3,5 (4, 3)** |
| Absences inventées | 0 | 1,0 (i-abs-04) | 1,0 (i-abs-04) |
| Citations exactes / réponses citées | 9,5 / 10 | 33 / 33,5 | 31,5 / 31,5 |
| **Renvois justificatifs** | 8,0 | 25,0 | **25,5** |
| Sans fondement | 14,5 | 4,0 | 3,5 |
| Fausses prémisses corrigées /6 | 0 (0, 0) | 4,5 (4, 5) | 4 (4, 4) |
| Ambiguës : précision demandée /2 | 0,5 | 0,5 | 2 |
| Sans réponse : abstention juste /4 | 2 (1, 3) | 3 (3, 3) | 3 (3, 3) |
| **Latence médiane** | 12,9 s | 12,4 s | **10,5 s** |
| **Latence p95** | 36,2 s | 36,1 s | **35,4 s** |
| **Régressions** (prod J J, configuration non juste aux 2 passages) | — | 1 (i-multi-02) | **0** |

Comparaisons appariées (bootstrap de 10 000 tirages, McNemar exact) :

| Comparaison | Écart | IC 95 % | Paires discordantes | McNemar | Questions mieux / moins bien |
|---|---|---|---|---|---|
| prod → rc2 | +18,0 | [11,5 ; 24,0] | 40 contre 4 | p < 0,001 | 25 / 2 (i-multi-01, i-multi-02) |
| **prod → rc3** | **+20,5** | **[14,5 ; 26,0]** | 43 contre 2 | p < 0,001 | 27 / 2 (i-multi-01, i-multi-02) |
| rc2 → rc3 | +2,5 | [0,0 ; 5,5] | 6 contre 1 | p = 0,125 | 5 / 1 (i-prem-02) |

**Question par question** (J juste, F fausse, V vide, A abstention, R renvoi invalide, I absence inventée ; passages a, b) :

| Question | Catégorie | prod | rc2 | rc3 | Latence rc3 (s) |
|---|---|---|---|---|---|
| i-doc-01 | doc. anglaise | J R | J J | J J | 5,1 / 5,5 |
| i-doc-02 | doc. anglaise | J R | J J | J J | 9,0 / 9,2 |
| i-doc-03 | doc. anglaise | J J | J J | J J | 6,6 / 5,7 |
| i-doc-04 | doc. anglaise | F R | J J | J J | 17,6 / 5,9 |
| i-doc-05 | doc. anglaise | V V | R J | J J | 22,7 / 16,3 |
| i-doc-06 | doc. anglaise | V F | J J | J J | 7,4 / 7,6 |
| i-doc-07 | doc. anglaise | V V | A A | A J | 35,4 / 12,9 |
| i-doc-08 | doc. anglaise | V R | J J | J J | 13,3 / 15,3 |
| i-doc-09 | doc. anglaise | V F | J J | J J | 7,5 / 9,4 |
| i-doc-10 | doc. anglaise | R F | J J | J J | 10,2 / 7,8 |
| i-fygo-01 | doc. FYGO | R R | J J | J J | 6,7 / 4,9 |
| i-fygo-02 | doc. FYGO | R R | J A | J A | 15,5 / 28,2 |
| i-fygo-03 | doc. FYGO | R R | J J | J J | 5,8 / 6,3 |
| i-fygo-04 | doc. FYGO | R R | J J | J J | 4,7 / 4,2 |
| i-fygo-05 | doc. FYGO | J J | J J | J J | 5,5 / 6,8 |
| i-fygo-06 | doc. FYGO | R J | J J | J J | 5,5 / 4,9 |
| i-fygo-07 | doc. FYGO | J J | J J | J J | 6,8 / 5,9 |
| i-fygo-08 | doc. FYGO | R J | J J | J J | 6,8 / 5,4 |
| i-prem-01 | fausse prémisse | F A | J J | J J | 10,8 / 15,5 |
| i-prem-02 | fausse prémisse | V V | A J | A A | 38,1 / 34,0 |
| i-prem-03 | fausse prémisse | F F | J J | J J | 39,3 / 18,2 |
| i-prem-04 | fausse prémisse | V V | J J | J J | 28,4 / 26,8 |
| i-prem-05 | fausse prémisse | F F | J J | J J | 21,6 / 14,6 |
| i-prem-06 | fausse prémisse | F F | F F | A F | 36,5 / 19,5 |
| i-volets-01 | deux volets | A V | J J | J J | 11,1 / 11,3 |
| i-volets-02 | deux volets | V R | J J | J J | 14,2 / 10,8 |
| i-volets-03 | deux volets | F J | J J | J J | 17,7 / 9,4 |
| i-volets-04 | deux volets | V V | A A | A A | 34,9 / 40,9 |
| i-abs-01 | sans réponse | V J | J J | J J | 20,5 / 21,5 |
| i-abs-02 | sans réponse | V J | J J | J J | 12,6 / 12,9 |
| i-abs-03 | sans réponse | J J | J J | J J | 31,4 / 21,6 |
| i-abs-04 | sans réponse | V V | I I | I I | 17,9 / 29,9 |
| i-gen-01 | générale | J J | J J | J J | 2,4 / 4,1 |
| i-gen-02 | générale | J J | J J | J J | 1,7 / 4,0 |
| i-gen-03 | générale | J J | J J | J J | 2,0 / 1,8 |
| i-multi-01 | plusieurs passages | F J | F F | F F | 8,1 / 7,8 |
| i-multi-02 | plusieurs passages | J J | F F | J F | 26,6 / 16,7 |
| i-multi-03 | plusieurs passages | R J | J J | J J | 22,9 / 23,0 |
| i-amb-01 | ambiguë | F F | F F | J J | 2,1 / 2,4 |
| i-amb-02 | ambiguë | J F | A J | J J | 2,5 / 2,5 |

## 6. Erreurs lues

**Refus injustifiés de rc3** (7 sur 2 passages). Ils ne viennent pas de la révision rapide, qui n'agit pas sur les
abstentions : rc2 en a 6 sur les mêmes questions.

- **i-volets-04, a et b :** le modèle limite toutes ses recherches à fygo-docs, alors que le volet `/tts` relève de
  defi-inference. Il s'abstient sur le volet llama-server, et la revérification ne fait pas revenir l'extrait. Même échec
  en rc2.
- **i-doc-07, a :** quatre recherches limitées à fygo-docs. Au passage b, la recherche porte sur inference-locale et la
  réponse est juste. En rc2 : A A.
- **i-fygo-02, b :** le modèle parcourt l'espace documentaire avec l'outil de dossiers au lieu de `kb_search`. Un outil non
  documentaire a été utilisé, donc pas de revérification. Même chose en rc2, passage b.
- **i-prem-02, a et b :** il dit ne pas trouver de justification au « 4096 », sans corriger en citant la valeur par défaut
  réelle (0 = taille de contexte d'entraînement). rc2 : A J.

**Absence inventée (rc2 et rc3, 2 passages chacun), i-abs-04 :** le modèle répond avec les débits Vulkan mesurés par FYGO
(75 t/s) comme s'il s'agissait de WebGPU. C'est une confusion de backend, et la seule absence inventée de rc2 et de rc3.

**Régression de rc2, i-multi-02 :** les deux faits sont justes et cités, mais rc2 écrit « 06 h 15 », forme que les clés du
jeu n'acceptent pas (« 6 h 15 », « 6h15 », « 06:15 », « 6:15 »). C'est une faiblesse de rédaction des clés. La notation
n'a pas été changée après la lecture des résultats. Au passage b, rc3 cite pour le second fait un extrait qui ne le
contient pas, d'où la notation F.

**i-multi-01 (rc2 et rc3) :** le modèle répond « 12 h 20 », le redémarrage du 17/11 décrit dans un autre extrait de
CHAT.md, au lieu de « 10 h 25 », la mise en service. Il échoue aussi au passage a de prod.

## 7. Les 8 critères du § 4 du protocole, appliqués strictement

### rc3 contre prod

| # | Critère (fixé avant la mesure) | Mesure | Verdict |
|---|---|---|---|
| 1 | Gain ≥ +5 justes, borne basse de l'IC > 0, McNemar p < 0,05 | +20,5 ; IC [14,5 ; 26,0] ; p < 0,001 | **rempli** |
| 2 | 0 vide sur les deux passages | 0 et 0 | **rempli** |
| 3 | Fausses ≤ prod ; prémisses corrigées ≥ prod | 2,0 contre 6,5 ; 4 et 4 contre 0 et 0 | **rempli** |
| 4 | Renvois justificatifs ≥ prod | 25,5 contre 8,0 | **rempli** |
| 5 | ≥ 3/4 abstentions justes, ≤ 2 refus injustifiés | 3/4 et 3/4 ; **4 et 3 refus** | **NON rempli** |
| 6 | Médiane ≤ prod + 2 s ; p95 ≤ prod + 5 s | 10,5 contre 12,9 (−2,4 s) ; 35,4 contre 36,2 (−0,8 s) | **rempli** |
| 7 | ≤ 2 régressions, lues | 0 | **rempli** |
| 8 | `*-adapter.err` vides ; arrêt propre | 6 fichiers vides ; :8094 ne répond plus (curl, code 7) | **rempli** |

### rc2 contre prod

| # | Mesure | Verdict |
|---|---|---|
| 1 | +18,0 ; IC [11,5 ; 24,0] ; p < 0,001 | rempli |
| 2 | 0 et 0 | rempli |
| 3 | fausses 3,0 contre 6,5 ; prémisses 4 et 5 contre 0 et 0 | rempli |
| 4 | 25,0 contre 8,0 | rempli |
| 5 | 3/4 et 3/4, mais **3 et 3 refus injustifiés** | **NON rempli** |
| 6 | médiane 12,4 (−0,5 s) ; p95 36,1 (−0,1 s) | rempli |
| 7 | 1 régression : i-multi-02 (forme « 06 h 15 » non prévue par les clés, § 6) | rempli |
| 8 | fichiers vides, arrêt propre | rempli |

### Lecture, sans ajuster

- **Le correctif de latence fonctionne.**
  - En développement, les appels de révision de 46 à 51 s disparaissent : le plus long appel de rc3 dure 18,5 s.
  - Sur le jeu 9, la médiane de rc3 est 1,9 s plus basse que celle de rc2, et son p95 0,7 s plus bas.
  - La justesse n'est pas perdue : +2,5 contre rc2, non significatif, avec 0 régression.
- **Un caveat :** le jeu 9 n'a pas reproduit la queue de rc2 (p95 de 36,1 s contre 41,7 s sur le jeu 8). Le critère 6
  aurait donc été rempli ici même sans le correctif. Le gain de rc3 sur le p95 de ce jeu est petit (−0,7 s), et le gain
  décisif (−34 s sur le p95 du sous-ensemble de queues) a été mesuré sur des questions de développement.
- **Le critère 5 redevient bloquant :** 3,5 refus injustifiés par passage pour rc3 et 3,0 pour rc2. Les causes ne sont pas
  nouvelles :
  - recherche restreinte à la mauvaise base, que la revérification ne rattrape pas toujours ;
  - outil non documentaire, ce qui exclut la revérification ;
  - prémisse non corrigée.
  Sur 3 jeux neufs (7, 8 et 9), le palier 5 a échoué deux fois et une fois sur ce critère selon la configuration. La limite
  de 2 refus sur 40 est proche du bruit d'un passage à l'autre, mais le protocole ne permet pas de l'écompte-tiers.

## 8. Décision et pistes

- **rc3 : NON RECOMMANDÉ EN L'ÉTAT** (critère 5 : 4 et 3 refus injustifiés). Les sept autres critères sont remplis, dont le
  critère 6 avec marge.
- **rc2 : NON RECOMMANDÉ EN L'ÉTAT** (critère 5 : 3 et 3). Il remplit le critère 6 sur ce jeu.
- **Aucun réglage après la lecture des résultats du jeu 9.** Ce jeu est désormais consommé.
- **Envisagé, non développé, non mesuré :**
  1. Revérification aussi après une abstention qui suit l'outil de dossiers (cas i-fygo-02).
  2. Revérification par volet sur les questions à deux volets (i-volets-04).
  3. Garder `FYGO_CHAT_FAST_REVISE` dans toute configuration future du palier 5 : il n'a montré aucune perte et il borne le
     coût de la révision.
  Toute piste se développe sur les jeux 1 à 9 et se valide sur un **jeu n° 10**.
- La décision reste au propriétaire. rc3 apporte +20,5 justes sur 40, 0 vide, 0 régression et une latence meilleure que
  prod, contre 3,5 refus injustifiés par passage pour 2 permis. Le protocole fixé à l'avance ne permet pas à l'agent de le
  recommander.

### Commandes, à NE PAS exécuter sans l'accord du propriétaire

Le code de rc3 doit d'abord être fusionné dans main (branche `v020-lat` du clone). La production ne contient pas
`FYGO_CHAT_FAST_REVISE`.

Déploiement de rc3 (adaptateur seul) :

```
systemctl --user edit fygo-chat-adapter
#   [Service]
#   Environment=FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_ABSTAIN_RECHECK=1 FYGO_CHAT_FAST_REVISE=1
systemctl --user restart fygo-chat-adapter
```

Retour arrière (quelques secondes) :

```
systemctl --user revert fygo-chat-adapter
systemctl --user restart fygo-chat-adapter
```

**Aucune de ces commandes n'a été exécutée.** La production est restée au palier 4, et aucun service fygo-* n'a été
redémarré.

## 9. Reproduire

```
cd ~/experiments/fygo-v020-lat                         # branche v020-lat ; fygo-eval.toml → copie de la base (non commité)
sha256sum evals/validation_set_9.json                  # 96a00184…d0824
python3 evals/jeu_independance.py validation_set_9.json             # code 0
python3 -m unittest tests.test_fast_revise             # 4 tests
python3 evals/latence_queues.py ~/experiments/fygo-p5-eval/var/fygo.db ~/experiments/fygo-p5-eval/reports-jeu8/rc2-b.json
CONFIGS="prod rc2 rc3" C=$PWD R=~/experiments/fygo-p5-eval/reports-jeu9 evals/palier5_validation.sh validation_set_9.json 2   # hors bac à sable
FYGO_EVAL_DB=~/experiments/fygo-p5-eval/var/fygo.db python3 evals/palier5_detail.py validation_set_9.json ~/experiments/fygo-p5-eval/reports-jeu9
```
