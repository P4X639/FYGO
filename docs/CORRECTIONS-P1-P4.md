# Corrections P1–P4 de l'audit RAG / FYGO Assistant — rapport comparatif avant / après (18/11/2026)

**Statut : EXPÉRIMENTAL, hors production.** Le code est dans `chat/experimental.py` et `chat/claims.py`. Il n'est
actif qu'avec `FYGO_CHAT_EXPERIMENTAL=1` (instance d'essai sur 127.0.0.1:8094, arrêtée en fin de mission). La production
V0.7 (adaptateur :8091, `chat/assistant.py`, consigne RAG) n'a pas été modifiée ni redémarrée. Rien n'est déployé.
Décision de mise en production : au propriétaire (HANDOVER.md, « En attente du propriétaire »), ADR-068.

## 0. Résumé

| | Assistant avant | Assistant après | RAG avant | RAG après |
|---|---|---|---|---|
| **Validation indépendante (35 q, verdicts relus)** — bonnes réponses | 13 (37,1 %) | **23 (65,7 %)**, p = 0,006 | 27 (77,1 %) | 29 (82,9 %), p = 0,63 |
| hallucinations | 6 | 2 (p = 0,13) | 0 | **1** (fausse correction de prémisse) |
| non conclues | 10 | **0** (p = 0,002) | — | — |
| abstentions justifiées / injustifiées | 0 / 0 | 6 / 2 | 9 / 4 | 9 / 4 |
| latence médiane / p95 | 10,4 / 36,2 s | 12,4 / 26,0 s | 4,7 / 10,2 s | 7,2 / 16,0 s |
| **Audit (44 q, verdicts relus)** — bonnes réponses | 14 (31,8 %) | **28 (63,6 %)**, p = 0,003 | 31 (70,5 %) | 34 (77,3 %), p = 0,38 |
| **v1 (40 q, automatique)** — renvoi porteur | 9 | **20** (p = 0,007) | 37 | 39 (p = 0,63) |
| **v2 (120 q, automatique)** — renvoi porteur | 6 | **41** (+35/−0, p < 0,0001) | 76 | 78 (p = 0,75) |
| **Sans réponse (48 q, RAG)** — réponses inventées ou hors sujet | — | — | 5 | 4 (+1/−2, p = 1) |
| **Scénarios agentiques (10)** | 10/10 | 10/10 | — | — |

En bref :
- **Assistant.** Gain important et statistiquement significatif sur le jeu indépendant, l'audit, v1 et v2. Il ne reste
  plus de réponse sans conclusion, les appels d'outils sont divisés par deux et la bonne base est bien plus souvent
  interrogée. Les hallucinations baissent (6 → 2), sans que ce soit significatif.
- **RAG.** Le gain mesuré n'est significatif sur aucun jeu. Les fausses prémisses sont mieux traitées (2 → 4 sur 5 en
  validation, 1 → 5 sur 5 en audit). En contrepartie : une hallucination nouvelle (fausse correction de prémisse),
  +2,5 s de latence médiane et la perte de l'affichage progressif.
- **Défauts à corriger avant toute mise en production** (section 4) :
  - la vérification s'applique à des réponses d'outils qui ne sont pas des documents, ce qui coûte jusqu'à +29 s ;
  - les sigles courts sont reconnus comme sous-chaînes ;
  - des renvois mal formés restent non reconnus ;
  - l'étape de prémisse peut inventer une contradiction.

## 1. Protocole

- **Jeux.**
  - Audit : 44 questions, `evals/audit_set.json`. Trois questions (abs-01, exp-08, prem-04) ont servi d'essais pendant
    le développement : ce jeu n'est donc pas parfaitement indépendant.
  - **Validation : 35 questions, `evals/validation_set.json`**, figées avant tout développement (commit b1028cb),
    jamais consultées pour régler quoi que ce soit.
  - v1 (40) et v2 (120).
  - Questions sans réponse : 48, `evals/rag_negatives.json`, base imposée.
  - Scénarios agentiques : 10, `chat/validate_assistant.py`.
- **Conditions** :
  - `assistant` (production :8091) et `assistant_exp` (:8094) ;
  - `rag` (production) et `rag_exp` ;
  - `oracle` (validation seulement : les extraits de référence fournis directement).
- **Ordre d'exécution.**
  - Validation, v1 et v2 : les deux versions sont exécutées question par question, alternées dans le même passage.
  - Audit : la production avait été mesurée plus tôt dans la journée (audit du 18/11) ; seules les deux conditions
    expérimentales ont été rejouées. Les latences de l'audit viennent donc de deux sessions différentes.
- **Critères inchangés.**
  - Grille de verdicts de `evals/audit_report.py` (bonne réponse = correcte, clarification, correction, abstention
    justifiée).
  - Critères automatiques de `evals/audit_run.py` : clés, renvois valides, renvoi porteur, abstention.
  - Aucun critère n'a été modifié. Seuls les scripts de synthèse ont été adaptés : plusieurs fichiers de verdicts, et
    reconnaissance des conditions `_exp`.
- **Verdicts relus à la main** (même grille) :
  - audit expérimental : `evals/audit_verdicts_exp.json` ;
  - validation, 5 conditions : `evals/validation_verdicts.json`.
  - v1 et v2 sont mesurés automatiquement seulement.
- **Test statistique** : McNemar exact sur les paires discordantes (`evals/p14_paired.py`, `evals/p14_compare.py`).
  « Significatif » signifie p < 0,05.
- **Données brutes** : `var/reports/p14-*-2026-11-18.json` (non versionnées).

## 2. Par correction

### P1 — Garantir une réponse finale exploitable, sans inventer ni masquer une erreur

- **Causes racines (audit, section 5).**
  - La boucle de l'Assistant n'a pas de conclusion forcée : après 6 tours, la réponse est vide (« n'a pas conclu »).
  - `kb_search` ne signale jamais qu'un terme est absent.
  - Les requêtes identiques sont relancées (23 doublons exacts sur 121 recherches dans l'audit).
- **Correction** (`AssistantExp.answer` / `execute`) :
  - 4 tours d'outils au plus ;
  - puis jusqu'à 2 demandes de conclusion **sans outil** ;
  - puis un filet déterministe, « Je n'ai pas trouvé cette information… Recherches effectuées : … », qui n'invente rien
    et liste ce qui a été cherché ;
  - une requête déjà faite n'est jamais relancée (« DÉJÀ CHERCHÉ ») ;
  - un signal de recherche calculé par FYGO, distinct des documents : « T » absent de X ; présent dans Y (n extraits) ;
  - une erreur technique reste affichée comme erreur.
- **Tests de régression** (`tests/test_chat_experimental.py::TestP1Conclusion`) :
  - jamais sans réponse et rien d'inventé ;
  - conclusion forcée sans outil ;
  - erreur technique non masquée ;
  - signal présent ou absent selon le cas.

| Mesure | Avant | Après |
|---|---|---|
| Non conclues : validation / audit | 10 / 10 | **0 / 0** (p = 0,002 dans les deux cas) |
| Non conclues : v1 / v2 | 11 / 40 | **0 / 0** (p = 0,001 / p < 0,0001) |
| Réponses ayant atteint 6 tours : v1 / v2 | 12 / 45 | 0 / 0 |
| Appels d'outils moyen (max) : validation | 2,89 (6) | 1,49 (4) |
| Appels d'outils moyen (max) : audit | 2,75 (6) | 1,68 (4) |
| Appels d'outils moyen (max) : v1 | 2,95 (6) | 1,73 (4) |
| Appels d'outils moyen (max) : v2 | 3,03 (6) | 1,92 (4) |
| Doublons exacts de requêtes : audit / validation / v1 / v2 | 23 / 14 / 17 / 66 | 0 / 0 / 0 / 0 |
| Questions sans réponse ou à terme inconnu (validation, 7) : bonne abstention | 0 | **6** |

- **Recours aux mécanismes** (événements expérimentaux de la session, 119 réponses de l'Assistant) :
  - conclusion forcée : 19 fois ;
  - filet déterministe : 2 fois.
- **Échecs persistants.**
  - Abstentions alors que l'information existe :
    - validation : 2 (v-fren-05 `libmtmd`, v-prem-01) ;
    - audit : 3 (exp-05 « 900 s », inc-06 « RRF », prem-03).
  - Le filet évite le vide, mais une recherche ratée finit en « pas trouvé ». La réponse est honnête, pas forcément
    utile.

### P2 — Mieux choisir et explorer les bases, sans chercher partout

- **Cause racine.**
  - La consigne ne nomme que `fygo-docs`, et la description de `kb_search` ne liste pas les bases.
  - Résultat : 95 % des recherches allaient dans fygo-docs.
- **Correction.**
  - La description de `kb_search` liste les bases autorisées et leur sujet (lu dans la table `kb`) : « Choisis la base
    du sujet ».
  - Le signal de recherche indique dans quelle autre base un terme absent est présent.
  - Aucune recherche systématique dans toutes les bases : 2 recherches sans base sur 52 en validation.
- **Tests** (`TestP2Bases`) :
  - toutes les bases autorisées sont décrites ;
  - le signal désigne la base qui contient le terme.

| Bonne base atteinte (base de l'extrait de référence, ou recherche sans base) | Avant | Après |
|---|---|---|
| Validation (25 questions avec référence) | 15 | **22** |
| Audit (30) | 20 | **26** |
| v1 (40) | 14 | **30** |
| v2 (120) | 34 | **63** |
| Part des recherches dans fygo-docs : audit | 95 % | 70 % |
| Part des recherches dans fygo-docs : validation | 89 % | 65 % |

- **Échec persistant.**
  - Sur v2, à peine plus de la moitié des questions (63/120) atteignent leur base.
  - Le modèle reste attiré par fygo-docs, documentation consultée d'office.

### P3 — Vérifier que chaque affirmation est établie par l'extrait qu'elle cite

- **Cause racine.**
  - Rien ne vérifiait qu'un renvoi établit l'affirmation : une référence présente dans les résultats suffisait.
  - Formes de renvoi non reconnues : `【】`, trait d'union insécable.
- **Correction** (`chat/claims.py`) :
  - découpage de la réponse en affirmations ;
  - chaque affirmation est rapprochée **du seul texte des extraits qu'elle cite** :
    - ancres dures : nombres, commandes, identifiants, sigles ;
    - score du modèle de reclassement, seuil 0,50 étalonné sur v1 seulement ;
  - une révision demandée au modèle, acceptée seulement si elle n'aggrave rien ;
  - ce qui reste non établi est signalé (« ⚠ Vérification des renvois ») ;
  - les renvois mal formés sont normalisés.
- **Tests** (`TestP3Claims`) :
  - « référence simplement présente insuffisante » ;
  - nombres, commandes, renvoi de fin de paragraphe ;
  - renvoi bibliographique [89] invalide ;
  - normalisation des renvois.

| Mesure | Avant | Après |
|---|---|---|
| Assistant, validation : réponses avec renvoi / tous valides / porteur | 11 / 11 / 10 | 23 / 15 / 15 |
| Assistant, audit : réponses avec renvoi / tous valides / porteur | 16 / 14 / 11 | 27 / 19 / 17 |
| Assistant : renvoi porteur, v1 | 9 | 20 (p = 0,007) |
| Assistant : renvoi porteur, v2 | 6 | 41 (p < 0,0001) |
| Assistant : juste sans preuve, validation / audit | 6 / 15 | 7 / 10 |
| RAG : renvoi porteur, validation / audit | 18 / 22 | 20 / 25 |
| RAG : renvoi porteur, v1 / v2 | 37 / 76 | 39 / 78 (non significatif) |

- **Fréquence des révisions** : 41 % des réponses de l'Assistant et 15 % des réponses du RAG.
- **Avertissement encore affiché** : 36 % des réponses vérifiées de l'Assistant.
- **Étalonnage** (v1, 47 positifs, 40 négatifs) : au seuil 0,50, 100 % des positifs passent, mais aussi 35 % des
  négatifs. Le reclassement juge mal le soutien ; les ancres font l'essentiel du travail.
- **Échecs persistants** (détaillés en section 4) :
  - sigles courts reconnus comme sous-chaînes (exp-08) ;
  - vérification de présence et non de sens (multi-04) ;
  - renvois encore non reconnus, ce qui laisse 8 réponses sur 23 avec un renvoi invalide en validation ;
  - vérification appliquée aux outils qui ne sont pas des documents.

### P4 — Détecter les prémisses contredites et l'expliquer avec des preuves

- **Cause racine.**
  - La consigne était binaire, « répondre ou s'abstenir » : même avec l'extrait correcteur fourni, le modèle s'abstient
    ou accepte la prémisse.
  - L'oracle échoue aussi : la limite vient de la consigne, pas de la recherche.
- **Correction.**
  - Une règle de prémisse dans les consignes de l'Assistant et du RAG.
  - Une étape `premise_check` **déclenchée seulement en cas d'abstention**. Elle demande au modèle « CONTREDITE : … »
    ou « AUCUNE ».
  - Sa sortie n'est acceptée que si **toutes** ses affirmations passent la vérification P3. Elle est préfixée « La
    question repose sur une prémisse que la documentation contredit : ».
- **Tests** (`TestP4Premise`) :
  - correction vérifiée, ou rejetée sans extrait ;
  - renvois nommés.

| Prémisses fausses : bonnes réponses | Avant | Après |
|---|---|---|
| Validation (5), Assistant | 1 | **3** |
| Validation (5), RAG | 2 | **4** |
| Validation (5), oracle (production) | 2 | — |
| Audit (5), Assistant | 3 | 2 |
| Audit (5), RAG | 1 | **5** |

- **Détail.**
  - RAG, audit : prem-01, -03, -04 et -05 sont corrigées (sourcées). prem-04 était une hallucination en production.
  - RAG, validation : v-prem-03 et v-prem-05 sont corrigées.
  - L'étape de prémisse a produit le texte final 4 fois sur 167 réponses du RAG.
- **Échecs persistants et régressions.**
  - **Fausse correction (v-exp-06, RAG)** : la question portait sur une prémisse vraie (le serveur MCP `time`, licence
    MIT). L'étape a affirmé que « le serveur MCP ne fournit pas l'heure ». Les ancres « MCP » et « time » figuraient
    dans l'extrait, donc la vérification l'a laissée passer. C'est la seule hallucination du RAG expérimental en
    validation.
  - **Assistant, prem-02 (audit)** : il écrit d'abord « l'ADR-024 a limité la suite à 10 tâches parce que… », puis
    « élargie à 23 ». La prémisse est acceptée avant d'être corrigée, alors que la production corrigeait.
  - **Assistant** : l'étape de prémisse n'a jamais produit la réponse finale. Sur prem-03 et v-prem-01, il s'abstient
    (« aucune mention de 1 bit / de BeautifulSoup ») sans donner la bonne valeur.
  - **Contradiction réelle (prem-06)** : non résolue par les deux versions. Rien ne dit que la configuration actuelle
    vaut 4.

## 3. Questions complexes, agentiques, latences

### Catégories (validation, bonnes réponses)

| Catégorie | Assistant avant → après | RAG avant → après |
|---|---|---|
| Explicite (7) | 5 → 7 | 6 → 6 |
| Multi-passages (3) | 2 → 2 | 2 → 2 |
| Ambiguë (3) | **3 → 2** | 2 → 2 |
| Sans réponse (4) | 0 → 3 | 4 → 4 |
| Terme inconnu (5) | 1 → 4 | 5 → 5 |
| Français sur document anglais (8) | 1 → 2 | 6 → 6 |
| Prémisse fausse (5) | 1 → 3 | 2 → 4 |

Aucune régression sur les questions multi-passages. Deux régressions isolées :
- Assistant, v-amb-03 : il donne une seule lecture au lieu de demander une précision.
- RAG, multi-passages : v-multi-03 devient une abstention complète, alors que la production donnait la moitié de la
  réponse.

### Scénarios agentiques (`chat/validate_assistant.py`)

- 10/10 avant comme après : catalogue, skill, pipeline, MCP, RAG, test de skill, journal, routage, refus d'écriture,
  proposition de mission.
- Aucune fuite, aucune écriture, aucune mission lancée.

| Latence | Avant | Après |
|---|---|---|
| Médiane | 4,9 s | 8,1 s |
| Total des 10 scénarios | 52 s | 130 s |
| Pipeline | 8,1 s | **36,3 s** |
| Journal | 7,3 s | **32,6 s** |

**Cause des deux hausses** : la réponse vient d'un outil qui n'est pas documentaire (journal, sortie de pipeline). Ses
affirmations sont donc « non citées », ce qui déclenche une révision, ensuite refusée.

### Latences (médiane / p95, en secondes)

| Jeu | Assistant avant | Assistant après | RAG avant | RAG après |
|---|---|---|---|---|
| Validation | 10,4 / 36,2 | 12,4 / 26,0 | 4,7 / 10,2 | 7,2 / 16,0 |
| Audit (sessions distinctes) | 9,4 / 29,2 | 10,5 / 31,9 | 5,0 / 11,0 | 6,8 / 19,0 |
| v1 | 11,6 / 32,5 | 15,9 / 34,6 | 5,4 / 8,6 | 6,9 / 20,2 |
| v2 | 12,0 / 33,4 | 15,0 / 44,9 | 5,1 / 11,7 | 6,9 / 16,7 |
| Sans réponse (RAG) | — | — | 3,1 / 10,0 | 6,3 / 11,3 |

- Le RAG expérimental met la réponse en tampon pour la vérifier avant envoi : **le premier fragment arrive à la fin**.
  En production, le texte s'affiche au fil de l'eau.
- La médiane de l'Assistant monte de 1 à 4 s. Son p95 baisse en validation (plus de boucles de 6 tours) mais monte sur
  v2 (révisions).

## 4. Échecs persistants (à traiter avant toute mise en production)

1. **Vérification appliquée aux outils non documentaires.** Journal, pipeline, catalogue, plan : révision inutile
   (+25 à +29 s) et avertissements à tort. *Correction proposée* : ne vérifier que les affirmations d'une réponse
   fondée sur `kb_search` ou sur la documentation fournie d'office.
2. **Sigles courts trouvés comme sous-chaînes** (« TS » dans « results », exp-08). Un renvoi sans rapport est passé.
   *Correction proposée* : recherche en mots entiers pour les ancres de moins de 4 caractères.
3. **Renvois non reconnus.** Exemples : espace en tête `[ inference‑locale · …]`, nom de document avec trait d'union
   insécable (`distilling‑knowledge.pdf`), base absente (`[LICENSES.md #2/7]`). 8 réponses justes sur 23 de l'Assistant
   (validation) n'ont pas de lien vérifiable. *Correction proposée* : étendre `fix_cites`.
4. **Présence n'est pas sens.**
   - multi-04 : « FYGO a retenu 4 » est faux (la valeur retenue était 3). Le 4 est bien dans fygo.toml aujourd'hui, donc
     l'ancre est trouvée.
   - Une affirmation mal attribuée ou hors sujet mais recopiée d'un extrait passe : réponses aux questions sans réponse,
     neg-v2-fygo-docs-16.
   - C'est une limite de fond : le reclassement local discrimine mal (35 % de faux positifs).
5. **Fausse correction de prémisse** (v-exp-06). *Garde proposée* : n'accepter une contradiction que si l'extrait
   contient une négation ou une valeur différente de celle de la question.
6. **Récupération (P5, non traitée).** 8090 (multi-02), 900 s (exp-05), `libmtmd` (v-fren-05), trafilatura depuis
   « BeautifulSoup » (v-prem-01) : l'extrait porteur n'est pas trouvé. Aucune des corrections P1–P4 n'y change rien.
7. **Abstentions nouvelles du RAG** avec les clés dans le contexte : v-fren-01, et 5 → 6 sur v2.
8. **Questions ambiguës.** Le RAG donne toujours une seule lecture. L'Assistant expérimental en a perdu une sur trois.
9. **Hallucination d'extrapolation inchangée** (v-abs-01, « un seul utilisateur actif dans le monde ») dans les deux
   versions de l'Assistant.

## 5. Compromis

- **Latence.**
  - RAG : +1,5 à +2,5 s en médiane, p95 jusqu'à +11 s.
  - Assistant : +1 à +4 s en médiane.
  - Agentique : ×2,5 en total (défaut n° 1).
- **Affichage progressif perdu pour le RAG** (vérification avant envoi). L'alternative serait d'afficher puis de
  vérifier, avec un avertissement en fin de réponse : la réponse non vérifiée serait alors visible.
- **Calcul GPU en plus** : un reclassement par affirmation citée, jusqu'à une génération de révision, et l'étape de
  prémisse en cas d'abstention.
- **Avertissements fréquents** (36 % des réponses de l'Assistant), dont une partie à tort (défauts n° 1 et 3) : risque
  d'habituer l'utilisateur à les ignorer.
- **Les effets de P1, P2, P3 et P4 n'ont pas été mesurés séparément** : les gains sont ceux de l'ensemble.

## 6. Recommandation (soumise au propriétaire)

1. **Ne pas mettre en production en l'état.**
2. **Assistant : P1 + P2 sont les candidates les plus solides.** Gain significatif sur tous les jeux, peu de coût,
   aucune régression agentique hors latence. Il faudra toutefois les mesurer séparément de P3/P4.
3. **P3 et P4** : corriger d'abord les défauts 1, 2, 3 et 5. Puis mesurer à nouveau sur un **nouveau jeu indépendant** :
   celui de 35 questions est désormais consulté et ne peut plus servir de validation propre.
4. **RAG** : aucun gain significatif. Les prémisses sont mieux traitées, mais au prix d'une hallucination nouvelle, de
   la latence et de la perte de l'affichage progressif. Garder la production tant qu'une version corrigée n'a pas
   prouvé un gain.

## 7. Reproduire

```bash
FYGO_CHAT_EXPERIMENTAL=1 FYGO_CHAT_ADAPTER_PORT=8094 python3 -m chat.adapter &      # instance d'essai, boucle locale
python3 evals/audit_run.py evals/validation_set.json assistant assistant_exp rag rag_exp oracle > var/reports/p14-validation.json
python3 evals/p14_paired.py --runs var/reports/p14-validation.json --verdicts evals/validation_verdicts.json
python3 evals/audit_report.py var/reports/p14-validation.json evals/validation_verdicts.json
python3 evals/p14_compare.py var/reports/p14-v1.json var/reports/p14-v2.json
FYGO_CHAT_URL=http://127.0.0.1:8094/v1/chat/completions python3 -m chat.validate_assistant
python3 -m unittest tests.test_chat_experimental
```

## 8. Nuit du 18 au 19/11 — défauts corrigés, P1 et P2 mesurés séparément, jeu indépendant n° 2

### Défauts corrigés (bf1d0b8, hors production)

1. P3 (vérification des citations) appliquée à des réponses d'outils non documentaires → limitée aux réponses documentaires.
2. Sigles courts reconnus en sous-chaîne (« MCP » dans « MCPServer ») → mots entiers pour ≤ 4 lettres.
3. Renvois mal formés (【】, espaces, traits insécables, base manquante) → reconnus et rétablis.
4. Fausse contradiction de prémisse (v-exp-06) → la correction exige une citation mot pour mot de l'extrait, un recouvrement
   avec la question et une confirmation indépendante (second appel). v-exp-06 : plus de fausse correction.
5. Corrections activables séparément (`FYGO_CHAT_EXP_FIXES=p1,p2,p3,p4`) pour les mesurer une à une.

### Protocole

- Jeu **indépendant n° 2** (`evals/validation_set_2.json`, 35 questions, graine 20261120), figé **avant** les corrections,
  jamais utilisé pour développer. Les jeux 1 et audit deviennent des jeux de développement.
- 7 conditions, mêmes questions, même modèle (gpt-oss-20b), instances d'essai : production (:8091), P1 (:8095), P2 (:8096),
  P1+P2 (:8097), complet P1–P4 (:8094) ; RAG production / complet.
- 245 réponses relues à la main, grille inchangée (`evals/validation2_verdicts.json`, notes par question) ; extraits cités
  vérifiés dans la base pour les cas litigieux. McNemar exact apparié contre la production.

### Résultats (relus à la main)

| Condition | Bonnes | Δ / prod (+ / −) | p | Non conclues | Juste sans preuve | Hallucinations | Médiane / p95 (s) |
|---|---|---|---|---|---|---|---|
| Assistant production | 9 | — | — | 11 | 11 | 3 | 9,8 / 29,4 |
| P1 seul | 11 | +7 / −5 | 0,77 | **0** (p = 0,001) | 17 | 2 | 8,6 / 20,8 |
| P2 seul | 15 | +8 / −2 | 0,11 | 4 (p = 0,016) | 11 | 3 | 7,8 / 18,6 |
| P1 + P2 | 14 | +8 / −3 | 0,23 | 0 (p = 0,001) | 15 | 4 | 7,4 / 23,0 |
| **Complet P1–P4** | **22** | **+15 / −2** | **0,002** | 0 (p = 0,001) | 7 | 3 | 15,4 / 28,8 |
| RAG production | 26 | — | — | 0 | 3 | 1 | 5,9 / 9,1 |
| RAG complet (P3, P4) | 27 | +4 / −3 | 1,0 | 0 | 0 | 2 | 7,2 / 19,5 |

Lecture :
- **P1 seul** supprime les non-conclusions mais les transforme surtout en réponses justes **sans renvoi** (11 → 17) :
  pas de gain de bonnes réponses. **P2 seul** et **P1 + P2** : gains non significatifs. Le gain significatif n'apparaît
  qu'avec **P3 / P4** (vérification-révision et prémisse) en plus : la recommandation précédente (« P1 + P2 d'abord »)
  **n'est pas confirmée** par cette mesure. P1 + P2 + P3 sans P4 n'a pas été mesuré séparément.
- Le gain de l'Assistant complet est confirmé sur un jeu jamais vu (jeu 1 : 13 → 23, p = 0,006 ; jeu 2 : 9 → 22, p = 0,002).
- **Hallucinations non réduites** : 3 → 3 (Assistant complet), 1 → 2 (RAG). Prémisses fausses : l'Assistant complet en
  corrige 2 sur 5 (w-prem-03, w-prem-05), en accepte 2 (w-prem-01 implicitement, w-prem-04 réponse contradictoire).
- **Latence** : Assistant complet +5,6 s en médiane (révision) ; RAG complet p95 ×2.
- RAG : aucune différence significative ; une hallucination nouvelle (w-fren-01 : phrase de la doc de `run()` attribuée
  à `communicate()`).

### Défauts restants (non corrigés)

1. **Collision de renvois** : plusieurs fichiers `SKILL.md` dans fygo-docs ; le renvoi « [fygo-docs · SKILL.md #2/2] » est
   résolu vers le mauvais extrait (7653) — 11 réponses justes (toutes variantes de l'Assistant, dont 3 de l'Assistant
   complet) comptées « sans preuve » pour cette seule raison (w-exp-05, w-multi-02, w-prem-02). Correctif à étudier : libellé avec chemin relatif, ou identifiant d'extrait dans le renvoi.
2. **Confusion d'entités** (w-fren-06) : les cinq variantes de l'Assistant donnent l'URL du routeur FYGO au lieu de celle
   de Lemonade Server ; aucune correction n'agit sur ce cas.
3. **Recherche limitée à fygo-docs** pour des questions sur des documents anglais (w-fren-04, w-fren-05) : abstention
   alors que la base python-docs / ia-recherche contient la réponse.
4. **Prémisses sur des comportements proches** (w-prem-04) : le RAG, production comme expérimental, cite la doc de
   `subprocess.run()` pour répondre sur `communicate()`.

### Agentique (vérification de développement, :8094)

10 / 10 scénarios ; 82,8 s cumulées (130 s avant correction du défaut 1, 52 s production). Le délai excédentaire vient
désormais d'appels finaux longs (journal 20 s, catalogue 13 s), pas de la vérification.

### Recommandation mise à jour (soumise au propriétaire)

- **Assistant** : la seule configuration significativement meilleure est **P1–P4 complet** (9 → 22 / 35, p = 0,002, confirmé
  sur deux jeux indépendants), au prix de +5,6 s médians et sans réduction des hallucinations. Mise en production possible
  **après accord**, en expérimentation surveillée ; corriger d'abord la collision de renvois (gain gratuit).
- **RAG** : ne pas déployer (aucun gain significatif, latence p95 ×2, une hallucination de plus).

## 9. Journée du 19/11 — renvois non ambigus, contribution de chaque correction, jeu de validation n° 3

Tout est mesuré **hors production**, sur des instances d'essai (boucle locale, ports 8093 à 8099, arrêtées ensuite) ;
la production (:8091, PID démarré le 18/11 à 11 h 49) n'a pas été touchée. Toutes les réponses ont été relues à la main
(`evals/validation3_verdicts.json`, `evals/ablation2_verdicts.json`), avec la grille habituelle (bonnes = correcte,
clarification, correction, abstention justifiée). Test : McNemar exact apparié (`evals/paired_any.py`).

### Correctif de renvois (ADR-073)

Les 10 `SKILL.md` de fygo-docs portaient le même libellé : « [fygo-docs · SKILL.md #2/2] » renvoyait vers un extrait pris
au hasard. Relecture des réponses de la nuit : **15 renvois SKILL.md dans 12 réponses, aucun résolvable** par (n, of).
Correctif : résolveur strict (un nom ambigu sans (n, of) unique → aucun lien) et libellé par chemin minimal
(`anonymisation/SKILL.md`) derrière l'option `cite_labels`. Défaut trouvé en mesurant le jeu n° 3 et corrigé (0d0e6f8) :
les modèles écrivent des traits d'union insécables (U+2011) dans les libellés, ce qui cassait la résolution.

### Validation — jeu indépendant n° 3 (35 questions, figé avant mesure, dont 9 « homonymes »)

| Condition | Bonnes / 35 | Halluc. | Non conclues | Justes sans preuve | Latence médiane | Homonymes (9) |
|---|---|---|---|---|---|---|
| Production | 10 (28,6 %) | 0 | 8 | 15 | 14,9 s | 0 |
| Production + libellés | 10 | 1 | 9 | 12 | 14,3 s | — |
| P1–P4 sans libellés | 22 (62,9 %) | 0 | 0 | 9 | 26,3 s | 2 |
| **P1–P4 + libellés** | **32 (91,4 %)** | **0** | **0** | **1** | 19,2 s | **9** |

- P1–P4 + libellés contre production : +22 / −0, p < 0,001. Contre P1–P4 sans libellés : **+11 / −1, p = 0,006** — l'effet
  propre des libellés est significatif. Strate homonyme : 0 → 9 / 9 (p = 0,004) ; 2 → 9 contre sans libellés (p = 0,016).
- Libellés **seuls** sur la production : aucun effet (+4 / −4, p = 1) et une hallucination (x-exp-05, port 8080).
  Les libellés ne servent que si le modèle cite : ils complètent P1–P4, ils ne les remplacent pas.
- p95 ≈ 52 à 57 s dans toutes les conditions (mesure faite avec plusieurs instances en parallèle sur le même GPU :
  les latences absolues sont pessimistes, les écarts relatifs restent comparables).

### Contribution de chaque correction — ablation « une correction retirée » (jeu n° 2, mesure de DÉVELOPPEMENT)

Le jeu n° 2 a déjà servi à régler les corrections (ADR-071) : ces chiffres mesurent la contribution relative, pas la
performance attendue. Toutes les variantes ont les libellés, sauf « sans libellés ».

| Configuration | Bonnes / 35 | Contre complet | p | Ce qui se perd |
|---|---|---|---|---|
| Production | 7 | +23 / −1 | < 0,001 | 10 non conclues, 12 sans preuve |
| P1–P4 + libellés (complet) | **29** | — | — | — |
| sans libellés | 22 | +7 / −0 | 0,016 | renvois SKILL.md ambigus (w-exp-05, w-multi-02, w-prem-02) |
| sans P1 (réponse finale) | 21 | +9 / −1 | 0,021 | 6 non conclues reviennent ; 1 hallucination de plus |
| sans P2 (choix des bases) | 23 | +6 / −0 | 0,031 | recherches dans la mauvaise base (w-fren-04, w-multi-03, w-inc-04) |
| sans P3 (vérification des renvois) | 20 | +9 / −0 | 0,004 | le modèle cite le texte entre guillemets au lieu d'un renvoi (9 sans preuve) |
| sans P4 (prémisses) | 23 | +6 / −0 | 0,031 | prémisses acceptées (w-prem-03, w-prem-05 inversée), commande inventée (w-exp-01) |

Lecture : **chaque correction apporte un gain propre** (6 à 9 réponses, p < 0,05 pour chacune, sans correction des
comparaisons multiples : à confirmer). Aucune n'est superflue. P3 et P1 pèsent le plus. Retirer P3 rend les réponses
plus rapides (médiane 9,9 s contre 17,9 s) mais sans preuve vérifiable.

Latence médiane (p95) : production 17,5 s (54,0) ; complet 17,9 s (41,6) ; sans P1 18,4 (47,1) ; sans P2 17,9 (59,5) ;
sans P3 9,9 (50,8) ; sans P4 16,6 (47,3). Sept instances en parallèle ; la démonstration de mission (8 h 08 – 8 h 12) a
chevauché quelques questions : effet limité, non exclu faute d'horodatage par question.

### Échecs persistants (toutes configurations)

- **w-fren-06** : l'URL de Lemonade Server (port 13305) est confondue avec celle du routeur FYGO (8090) — hallucination
  dans les 7 configurations.
- **w-prem-04** : prémisse « communicate() tue l'enfant » acceptée partout ; le complet cite la doc de `run()`.
- **w-prem-01** : prémisse « le chat cherche sur le Web » acceptée (ou non corrigée) partout.
- Ces trois cas sont des confusions d'entités proches que P4 ne détecte pas : prochain chantier, pas un bloquant de
  déploiement surveillé (la production les rate aussi).

### Recommandation mise à jour (soumise au propriétaire, rien n'est activé)

1. Paliers 1 à 3 de docs/MISE-EN-SERVICE.md (code du 19/11 sans changement de comportement du chat, résolution stricte).
2. Palier 4 (libellés) **seulement avec** P1–P4 : seuls, ils n'apportent rien.
3. Palier 5 : P1–P4 + libellés en instance surveillée à côté de la production — 32 / 35 en validation, 0 hallucination,
   +4,3 s médians sur le jeu n° 3.
