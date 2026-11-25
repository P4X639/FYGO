# V0.20 — Assistant au palier 5 : diagnostic des refus, rc4, validation sur le jeu n° 10 (25/11/2026)

**Décision (protocole docs/V013-PALIER5-PROTOCOLE.md, appliqué strictement) : rc4 n'est pas recommandé en l'état.** Il
remplit 7 critères sur 8. Le critère 5 (refus injustifiés), bloquant depuis le jeu 9, est désormais rempli. Le
critère 6 échoue : le p95 vaut 44,7 s contre 31,7 s en prod, alors que la limite est prod + 5 s. L'objectif du
propriétaire, p95 ≤ 30 s, n'est pas atteint non plus.

- rc3 échoue sur les critères 5 et 6.
- Aucun réglage n'a été fait après la lecture des résultats du jeu 10. Ce jeu est désormais consommé.
- Rien n'a été activé en production : l'Assistant reste au palier 4.

**Méthode.**

- **Mesuré :** tous les chiffres viennent de l'instance d'essai :8094, de la copie de la base
  `~/experiments/fygo-p5-eval/var` (sauvegarde du 23/11) et de gpt-oss-20b servi par le routeur de production en lecture,
  avec `ubatch = 2048` actif.
- **Simulé :** rien.
- **Envisagé :** les pistes du § 6.

## 1. Diagnostic des refus injustifiés (jeux 7 à 9, consommés ; sans GPU)

Outil : `evals/diag_refus.py`. Pour chaque refus injustifié, il lit les extraits réellement reçus par le modèle (liens
`/extrait/ID` de la réponse complète) et les bases cherchées. L'option `--serveur` refait une recherche serveur sans base
sur la question brute.

| Cause | Définition | Refus des jeux 7 à 9 (rc, rc2, rc3 ; 8 rapports) |
|---|---|---|
| **Connaissance absente** | La question n'a pas de réponse dans les bases | 0 refus. Ces questions donnent 28 abstentions justes et 4 absences inventées |
| **Échec de récupération, BASE** | Toutes les recherches portent sur des bases sans l'oracle, souvent fygo-docs, reformulées jusqu'à 4 fois | **14** |
| **Échec de récupération, RANG** | La bonne base est cherchée, mais l'extrait oracle ne remonte jamais | 0 sur les jeux 7 à 9, 4 sur le jeu 10 (j-doc-07) |
| **Abstention excessive, EXCÈS** | L'extrait oracle a été reçu (ou un volet sur deux), et le modèle s'abstient quand même | **10** |
| **Outil non documentaire** | Aucune recherche documentaire | 0. Les cas i-fygo-02 / t-fygo-02 sont des « EXCÈS » après l'outil de dossiers |

- Une recherche serveur sur la question entière, sans base, remonte l'oracle dans **18 cas sur 24**. Les échecs restants
  demandent soit une recherche par volet (i-volets-04), soit une autre formulation (i-doc-07, t-doc-05).
- **Le même défaut fait la queue de latence.** Les questions du p95 de rc3 (jeu 9) suivent toutes le même chemin : quatre
  recherches dans la même mauvaise base, puis une conclusion forcée (`evals/latence_queues.py`). Aucun appel isolé n'est
  long.

## 2. rc4 = rc3 + deux mécanismes, désactivés par défaut

Code : `chat/experimental.py`. Tests : `tests/test_v020_rc4.py` (9 tests).

1. **`FYGO_CHAT_BASE_HINT=1`, indice de base.**
   - Déclenchement : la deuxième recherche du modèle dans une même base.
   - Action : FYGO cherche aussi la question dans les autres bases du choix automatique. Il joint au résultat de l'outil
     les extraits dont le reclassement est ≥ 0,5. Au plus 3 extraits, une fois par question.
2. **`FYGO_CHAT_RECHECK_V2=1`, revérification v2.** Elle remplace la revérification A2 (`FYGO_CHAT_ABSTAIN_RECHECK`).
   - Déclenchement : toute abstention. La détection est élargie aux formes « aucune trace », « je ne peux pas accéder… »,
     relevées sur le jeu de développement ; `NOT_FOUND`, qui pilote P3 et P4, est inchangé.
   - Recherche : une par volet de la question (phrases interrogatives), extraits déjà reçus compris.
   - Appel au modèle : effort « low », 2 048 jetons au plus.
   - Acceptation : la reprise n'est gardée que si **toutes** ses affirmations sont soutenues par l'extrait cité
     (`claims.verify`). Sinon, l'abstention d'origine reste.
3. Configuration rc4 : `FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1
   FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1`.

**Développement** : `evals/dev_rc4.json`, 24 questions des jeux 7 à 9 (refus, témoins sans réponse, témoins justes), un
passage chacun.

| Mesure | rc3 | rc4 |
|---|---|---|
| Justes | 16 | 14 |
| Refus injustifiés | 4 | 5 |
| Absences inventées | 0 | 2 |
| Médiane | 24,2 s | 19,4 s |
| p95 | 53,5 s | 61,5 s |

- L'écart n'est pas significatif (McNemar p = 0,73).
- Lecture :
  - l'indice de base corrige des cas « BASE » (t-doc-02 : 9 s au lieu de 22 s) ;
  - i-abs-04 confond WebGPU et Vulkan, la même erreur que rc2 et rc3 sur le jeu 9 ;
  - i-abs-03 est une réponse négative correcte, que la notation ne compte pas comme une abstention ;
  - 3 abstentions n'étaient pas détectées, d'où la détection élargie (commit 4ea4d86).
- Une seule itération a suivi, puis rc4 a été figé.

## 3. Jeu n° 10 (construit et gelé avant tout développement rc4)

- **Fichier et gel :** `evals/validation_set_10.json`, 40 questions, gelé dans un commit seul (a2f957a). SHA-256
  `1ec0baa7faed7bd62edf32387e89f2176131d6c23033988f3dbeff9ab9f18516`.
- **Tirage :** `evals/tirage_jeu10.py`, graine 20261127, sur la même copie de la base.
  - Exclus : les oracles des jeux 1 à 9, du jeu d'audit, du jeu V0.8 et de base_choice_dev, avec leurs voisins (±2). Cela
    fait 248 oracles et 988 extraits écartés.
  - veille-ia est écartée.
- **Construction :** `evals/construction_jeu10.py`. Les clés sont vérifiées par programme dans les oracles (0 échec), et
  chaque volet dans son propre extrait.
- **Absences :** vérifiées en plein texte, 0 occurrence pour `flash-decode-ratio`, `reversewords`, `ADR-140` et
  `--tensor-dedup`.
- **Indépendance :** code 0, contre 364 questions.
  - Au premier contrôle, 3 questions étaient refusées car identiques à des jeux antérieurs (2 générales, 1 ambiguë).
  - Elles ont été remplacées **avant** tout gel effectif et toute mesure.
  - Un premier commit fait trop tôt a été réécrit.
- **Répartition :** 10 / 8 / 6 / 4 / 4 / 3 / 3 / 2, comme au jeu 9.

## 4. Résultats (2 passages alternés par configuration, 21 h 07 → 22 h 18)

Commande : `CONFIGS="prod rc3 rc4" … evals/palier5_validation.sh validation_set_10.json 2`, sous verrou GPU. Les 6 fichiers
`*-adapter.err` sont vides et :8094 est arrêté.

**Incident de mesure :** la suite de tests de l'agent a tourné de 21 h 24 à 21 h 31 (CPU, priorité réduite). Elle a
**chevauché le passage rc3-a** seulement. La latence de rc3-a est donc légèrement défavorisée ; aucun passage rc4 n'est
concerné.

| Mesure | prod (palier 4) | rc3 | **rc4** |
|---|---|---|---|
| **Justes /40** (par passage) | 12,5 (13, 12) | 34,5 (35, 34) | **35 (36, 34)** |
| Fausses | 3,0 | 1,5 | 2,5 |
| Contenu juste, renvoi invalide | 11,5 | 0 | 1,5 |
| **Vides** | 9,5 | **0** | **0** |
| **Refus injustifiés** (par passage) | 2,5 (2, 3) | 3,5 (4, 3) | **1,5 (2, 1)** |
| **Absences inventées** | 0 | 0 | **0** |
| Sans réponse : abstention juste /4 | 3 et 3 | 4 et 4 | 4 et 4 |
| Fausses prémisses corrigées /6 | 2 et 0 | 4 et 5 | 5 et 4 |
| Citations exactes / réponses citées | 6,5 / 7,5 | 28,5 / 28,5 | 28 / 28,5 |
| **Renvois justificatifs** | 5,5 | 25 | **26** |
| Sans fondement | 14,5 | 2,5 | 3,5 |
| **Latence médiane** | 14,2 s | 12,0 s | 13,2 s |
| **Latence p95** | 31,7 s | 37,2 s | **44,7 s** |

Comparaisons appariées (bootstrap, McNemar exact) :

| Comparaison | Écart | IC 95 % | McNemar | Régressions (prod J J, configuration non juste) |
|---|---|---|---|---|
| prod → rc3 | +22,0 | [16,5 ; 27,5] | p < 0,001 (45 contre 1) | 0 |
| **prod → rc4** | **+22,5** | **[17,0 ; 28,0]** | **p < 0,001 (45 contre 0)** | **0** |
| rc3 → rc4 | +0,5 | [−2,5 ; 4,0] | p = 1,0 | — |

Causes des refus restants (`diag_refus.py`) :

- rc4 en a 3. Deux sont **RANG** (j-doc-07 aux deux passages : la question porte sur FlashAttention, l'oracle n'est
  jamais remonté). Une est **EXCÈS** (j-prem-01).
- rc3 en a 7, dont 4 sur des questions à deux volets (j-volets-01 et j-volets-02 aux deux passages), précisément ce que
  vise la revérification par volet de rc4.

## 5. Les 8 critères, appliqués strictement

| # | Critère | rc4 contre prod | rc3 contre prod |
|---|---|---|---|
| 1 | Gain ≥ +5, borne basse de l'IC > 0, p < 0,05 | rempli (+22,5) | rempli (+22,0) |
| 2 | 0 vide | rempli | rempli |
| 3 | Fausses ≤ prod ; prémisses ≥ prod | rempli (2,5 contre 3 ; 5 et 4 contre 2 et 0) | rempli |
| 4 | Renvois justificatifs ≥ prod | rempli (26 contre 5,5) | rempli |
| 5 | ≥ 3/4 abstentions justes, ≤ 2 refus injustifiés par passage | **rempli** (4/4 ; 2 et 1) | **NON** (4 et 3) |
| 6 | Médiane ≤ prod + 2 s ; p95 ≤ prod + 5 s | **NON** : médiane remplie (13,2 contre 14,2), p95 44,7 contre 31,7 (+13 s) | **NON** (p95 +5,5 s ; passage a perturbé) |
| 7 | ≤ 2 régressions | rempli (0) | rempli (0) |
| 8 | Fichiers d'erreur vides, arrêt propre | rempli | rempli |

**Queue de rc4.** Les plus longues questions sont j-prem-03 (52 s), j-fygo-01 (50 s), j-volets-02 (45 et 48 s), j-prem-01
(45 s) et j-prem-05 (39 s). La revérification v2 ajoute un appel au modèle (8 à 12 s) après une conclusion forcée qui a
déjà épuisé les quatre tours. Le gain de justesse est payé en latence sur les questions difficiles.

## 6. Pistes (envisagées, non développées)

1. **Budget de bout en bout.** Si la question a déjà consommé plus de 25 s, la revérification v2 est sautée et
   l'abstention reste. Effet attendu : le p95 revient vers celui de rc3, au prix d'une partie du gain du critère 5. À
   valider sur un jeu n° 11.
2. **Indice de base dès la première recherche vide.** Aujourd'hui, il attend la deuxième recherche dans la même base.
   L'avancer couperait la boucle de reformulations, qui fait l'essentiel de la queue.
3. **Décodage n-grammes** (§ 7) : il réduit la génération, pas le nombre de tours.
4. **Garder le modèle chargé** : il supprime le réveil de 4 s sur la première question (fygo.garder_chaud, minuteur
   proposé, non installé).

## 7. Décodage spéculatif n-grammes (J2), mesuré sur rc4

**Montage.**

- Routeur d'essai sur :8085 : même binaire b12418 Vulkan, même préréglage (`ubatch = 2048`), plus
  `spec-type = ngram-simple` pour gpt-oss-20b seulement (`~/experiments/ngram-v020/preset-ngram.ini`).
- Configuration d'évaluation : `FYGO_CONFIG_EVAL` pointe vers ce routeur. Un passage rc4 sur le jeu 10, de 22 h 18 à
  22 h 29.
- Le routeur d'essai est arrêté ensuite. La production n'a pas été touchée.

**Résultats.**

| Mesure | rc4, routeur de production | rc4 + n-grammes |
|---|---|---|
| Justes /40 | 35 (36, 34) | 36 |
| Refus injustifiés | 1,5 | 2 |
| Vides / absences inventées | 0 / 0 | 0 / 0 |
| Médiane / p95 | 13,2 / 44,7 s | 13,2 / 39,9 s |
| Débit de génération médian (journal llama-server, par requête) | 69,1 t/s (603 requêtes) | 71,6 t/s (146 requêtes) |
| Jetons d'ébauche acceptés | — | 3 506 / 18 318 (19 %) |

- Différence de justesse rc4 → rc4 + n-grammes : 0, IC [−3 ; 3], McNemar p = 1,0.
- **Verdict : critère J2 non rempli.** Le débit gagne +3,6 % pour +10 % exigés. Le p95 un peu plus bas (un passage contre
  deux) n'est pas interprétable.
- Le gain de +13 à +41 % mesuré en V0.10 portait sur des réponses qui recopient des extraits. Dans l'Assistant, le
  raisonnement de gpt-oss domine la génération et l'ébauche est rarement acceptée.
- **Non recommandé.** Le temps de l'Assistant est dans le nombre de tours, pas dans la génération.

**Températures** (échantillons toutes les 2 s, jeu 10 et n-grammes, 3 100 points) : GPU 89 °C au plus, CPU 93,5 °C au
plus, 131 W au plus. Pas d'étranglement soutenu observé (cf. docs/V020-THERMIQUE.md).

## 8. Reproduire

```
cd ~/experiments/fygo-v020                     # branche v020 ; fygo-eval.toml → copie de la base (non commité)
sha256sum evals/validation_set_10.json         # 1ec0baa7…f18516
python3 evals/jeu_independance.py validation_set_10.json        # code 0
FYGO_EVAL_DB=~/experiments/fygo-p5-eval/var/fygo.db python3 evals/diag_refus.py validation_set_9.json:…/rc3-a.json
CONFIGS="prod rc3 rc4" C=$PWD R=~/experiments/fygo-p5-eval/reports-jeu10 evals/palier5_validation.sh validation_set_10.json 2
```

Rapports bruts : `~/experiments/fygo-p5-eval/reports-jeu10/`, `ngram-jeu10/` et `dev-rc4/`. Copies du résumé et du détail :
`evals/reports-p5-jeu10-*.json`.
