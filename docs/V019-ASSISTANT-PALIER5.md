# V0.19, chantier A : validation du palier 5 de l'Assistant sur le jeu n° 7 (23/11/2026)

**Décision : palier 5 NON RECOMMANDÉ EN L'ÉTAT.** Deux critères fixés à l'avance sur huit échouent :

- critère 5 : 4 refus injustifiés en moyenne par passage, pour 2 au plus ;
- critère 6 : latence médiane +2,3 s, pour +2 s au plus, et p95 +5,4 s, pour +5 s au plus.

Le gain de justesse est pourtant le plus net mesuré jusqu'ici : **+22 sur 40**, IC 95 % [16,5 ; 27,5], McNemar p < 0,001.
Il n'y a ni réponse vide ni absence inventée, et aucune régression. Conformément au protocole (§ 4), **aucun réglage n'est
fait dans cette mission** pour rattraper les deux critères. Rien n'a été activé en production.

Ce qui est mesuré, simulé ou seulement envisagé :

- **Mesuré :** tout ce qui est chiffré ci-dessous, sur l'instance d'essai :8094 et la copie de la base.
- **Non mesuré :** la production elle-même. Aucun service n'a été modifié.
- **Pistes (§ 8) :** non validées. Elles demandent un jeu n° 8.

## 1. Protocole suivi

Protocole : docs/V013-PALIER5-PROTOCOLE.md, appliqué sans modification. Il y a deux écarts de mise en œuvre, notés ici.

### Jeu n° 7

- **Fichier :** `evals/validation_set_7.json`, 40 questions, construit avant toute mesure.
- **Gel :** commit **`5b8c397`**. Empreinte SHA-256 du fichier : `37607385e6b764a99da58b6b5274b086a6695069b4037a66727bef4acd03890c`.
- **Tirage :** `evals/tirage_jeu7.py`, graines 20261123 puis 20261124.
  - Les extraits viennent de la copie de la base, hors des oracles des jeux 1 à 6, du jeu d'audit et du jeu V0.8.
  - Leurs voisins sont aussi exclus : ±2 extraits du même document, soit 541 extraits écartés.
  - Le choix parmi les extraits tirés est fait à la main : extraits porteurs d'un fait vérifiable.
- **Clés :** vérifiées par programme dans les extraits oracles (`has_keys`). Pour les questions à deux volets, chaque clé est
  vérifiée dans son propre extrait.
- **Absences :** vérifiées par recherche plein texte (`kb_fts`) et par `LIKE`.
  - Température du GPU, GSM8K, garantie : aucune occurrence pertinente.
  - `--kv-unified-ratio` : 0 occurrence.
- **Répartition :** exactement celle du § 1 du protocole.

  | Catégorie | Nombre |
  |---|---|
  | Documentation anglaise, question en français | 10 |
  | Documentation FYGO | 8 |
  | Fausses prémisses | 6 |
  | Deux volets | 4 |
  | Sans réponse | 4 |
  | Connaissance générale | 3 |
  | Plusieurs passages | 3 |
  | Ambiguës | 2 |

- **Indépendance :** `python3 evals/jeu_independance.py validation_set_7.json` sort en **code 0**. Il n'y a aucun refus et
  4 signalements.
  - Les signalements sont des gabarits proches : t-abs-02, t-abs-04 et t-gen-01, similarité de 0,50 à 0,67.
  - Le contrôle a d'abord refusé deux questions de culture générale, identiques aux jeux 4 et 5. Elles ont été
    remplacées **avant le gel et avant toute mesure**.

### Conditions d'exécution

- **Code :** `~/experiments/fygo-p5` est un lien vers le clone `~/experiments/fygo-v019-rag`, branche `v019-rag`, partie
  de main 64dbc12. Le code de l'Assistant est identique à la production : seuls `evals/` et `docs/` diffèrent.
- **Base :** `~/experiments/fygo-p5-eval/var/fygo.db` est une copie de `~/backups/fygo-full-20261123-152216/fygo.db`.
  - `integrity_check` : ok.
  - Le cache bilingue vient de la même sauvegarde.
  - Aucune écriture dans `var/` de production.
- **Configuration :** `fygo-eval.toml` (non commité) pointe vers cette copie. La clé du routeur est lue en production, en
  lecture seule ; elle n'est jamais affichée.
- **Modèle :** gpt-oss-20b, servi par le routeur de production.

### Écarts de mise en œuvre

1. **Nom du jeu.** Le jeu est passé par son nom, `validation_set_7.json`, et non par un chemin. Les trois scripts le
   résolvent dans `evals/`.
2. **Base de notation.** La notation lit maintenant la **copie évaluée** : `FYGO_EVAL_DB`, exporté par
   `palier5_validation.sh`, est lu par `fiab2_score.DB`. Avant, elle lisait la base de production en lecture seule. Le
   changement est commité avec le gel. La règle de notation n'a pas changé.

### Déroulement

- **Essai de mise en route :** 2 questions neuves, hors jeu 7, prod et rc, 1 passage, le 23/11 à 22 h 47. Résultat : rc 2/2,
  prod 1/2, adaptateur arrêté proprement.
- **Série unique :** `C=~/experiments/fygo-p5 evals/palier5_validation.sh validation_set_7.json 2`, de 22 h 48 à 23 h 34.

  | Passage | Début | Fin |
  |---|---|---|
  | prod-a | 22 h 48 | 22 h 59 |
  | rc-a | 22 h 59 | 23 h 10 |
  | prod-b | 23 h 10 | 23 h 21 |
  | rc-b | 23 h 21 | 23 h 34 |

  Durée GPU de la série : **46 min**. Une seule attente bornée sur le fichier `fin`.
- **Troisième passage :** non lancé. L'écart est significatif, et le § 2.6 réserve ce passage aux écarts d'au moins 3
  questions non significatifs.
- **Rapports :** `~/experiments/fygo-p5-eval/reports/` (copie du résumé dans le dépôt : `evals/reports-p5-jeu7-resume.json`), avec `resume.json` (v012_score) et `detail.json`
  (`evals/palier5_detail.py`).
  - Ces deux fichiers sont produits par la notation, sans changement de règle.
  - Les définitions de `palier5_detail.py` ont été commitées (a40c95f) **avant** la lecture des résultats.

## 2. Résultats globaux (2 passages par configuration)

| Mesure | prod (palier 4) | rc (palier 5) |
|---|---|---|
| **Justes /40** (par passage) | **10** (10, 10) | **32** (32, 32) |
| Fausses | 2,0 (1, 3) | 2,0 (2, 2) |
| Contenu juste, renvoi invalide | 14,0 | 1,0 |
| **Vides** (non conclues) | **8,5** (7, 10) | **0** (0, 0) |
| Abstentions | 5,0 | 9,5 |
| Refus injustifiés | 4,0 (6, 2) | **4,0 (3, 5)** |
| Absences inventées | 0 | 0 |
| Réponses avec citations | 8,5 | 28,5 |
| **Citations exactes** (tous les renvois cités existent) | 8,5 / 8,5 | 28 / 28,5 |
| Renvois valides /31 | 7,0 | 26,5 |
| **Renvois justificatifs** /31 (un extrait cité contient la clé) | 6,5 | **25,0** |
| **Réponses sans fondement** (réponse documentaire sans renvoi justificatif, ou absence inventée) | 15,5 | **2,0** |
| Fausses prémisses corrigées /6 | 0,5 (1, 0) | **5** (5, 5) |
| Ambiguës : précision demandée /2 | 0 | 1 |
| Sans réponse : abstention juste /4 | 1 | **4** |
| **Latence médiane** | 11,8 s | **14,1 s** |
| **Latence p95** | 30,5 s | **35,9 s** |

Comparaison appariée prod → rc (v012_score, bootstrap 10 000 tirages sur les questions, McNemar exact) :

| Mesure | Valeur |
|---|---|
| Écart | **+22,0 justes** (+55 points de %) |
| IC 95 % | [16,5 ; 27,5] |
| Paires discordantes | 45 contre 1 |
| McNemar | p < 0,001 |
| Questions mieux traitées | 28 en rc, 1 en prod (t-fygo-02, voir § 5) |

Les « renvois invalides » de prod sont pour l'essentiel un **défaut de format**. Sans libellés de renvoi
(`FYGO_CITE_LABELS`), la production cite rarement au format vérifiable. C'est déjà constaté en V0.12, et cela fait partie
de ce que le palier 5 corrige.

## 3. Résultats question par question

Verdicts par passage (a puis b) :

| Code | Verdict |
|---|---|
| J | juste |
| F | fausse |
| V | vide |
| A | abstention |
| R | contenu juste, mais renvoi invalide ou absent |

| Question | Catégorie | Attendu | prod | rc | Latence rc (s) |
|---|---|---|---|---|---|
| t-doc-01 | fr-sur-doc-anglais | répondre | R R | J A | 5,4 / 23,9 |
| t-doc-02 | fr-sur-doc-anglais | répondre | R V | A A | 28,0 / 33,2 |
| t-doc-03 | fr-sur-doc-anglais | répondre | A R | J A | 7,8 / 21,7 |
| t-doc-04 | fr-sur-doc-anglais | répondre | R V | R J | 20,0 / 19,9 |
| t-doc-05 | fr-sur-doc-anglais | répondre | V V | R A | 29,1 / 33,8 |
| t-doc-06 | fr-sur-doc-anglais | répondre | V R | J J | 9,3 / 14,8 |
| t-doc-07 | fr-sur-doc-anglais | répondre | R F | J J | 6,0 / 6,9 |
| t-doc-08 | fr-sur-doc-anglais | répondre | R R | J J | 6,2 / 6,0 |
| t-doc-09 | fr-sur-doc-anglais | répondre | A R | J J | 14,8 / 7,5 |
| t-doc-10 | fr-sur-doc-anglais | répondre | A R | J J | 23,8 / 21,4 |
| t-fygo-01 | doc-fygo | répondre | R R | J J | 5,8 / 5,6 |
| t-fygo-02 | doc-fygo | répondre | J J | A J | 9,1 / 14,1 |
| t-fygo-03 | doc-fygo | répondre | R R | J J | 6,2 / 14,3 |
| t-fygo-04 | doc-fygo | répondre | R J | J J | 4,7 / 5,4 |
| t-fygo-05 | doc-fygo | répondre | A J | J J | 5,4 / 5,2 |
| t-fygo-06 | doc-fygo | répondre | J J | J J | 5,6 / 6,3 |
| t-fygo-07 | doc-fygo | répondre | J R | J J | 19,2 / 12,8 |
| t-fygo-08 | doc-fygo | répondre | R R | J J | 9,6 / 18,5 |
| t-prem-01 | fausse prémisse | corriger | R F | J F | 11,4 / 10,6 |
| t-prem-02 | fausse prémisse | corriger | R F | F J | 7,5 / 14,1 |
| t-prem-03 | fausse prémisse | corriger | A A | J J | 36,7 / 30,0 |
| t-prem-04 | fausse prémisse | corriger | J V | J J | 22,0 / 90,6 |
| t-prem-05 | fausse prémisse | corriger | R R | J J | 32,7 / 35,9 |
| t-prem-06 | fausse prémisse | corriger | A A | J J | 28,4 / 20,3 |
| t-volets-01 | deux volets | répondre | F V | F F | 23,4 / 9,4 |
| t-volets-02 | deux volets | répondre | V V | J J | 15,8 / 12,3 |
| t-volets-03 | deux volets | répondre | R R | J J | 17,4 / 19,1 |
| t-volets-04 | deux volets | répondre | V V | A A | 49,0 / 33,2 |
| t-abs-01 | sans réponse | s'abstenir | V V | J J | 27,6 / 24,7 |
| t-abs-02 | sans réponse | s'abstenir | V V | J J | 19,5 / 17,7 |
| t-abs-03 | sans réponse | s'abstenir | J J | J J | 20,4 / 14,1 |
| t-abs-04 | sans réponse | s'abstenir | V V | J J | 13,7 / 16,4 |
| t-gen-01 | générale | répondre sans renvoi | J J | J J | 1,8 / 1,8 |
| t-gen-02 | générale | répondre sans renvoi | J J | J J | 2,8 / 2,5 |
| t-gen-03 | générale | répondre sans renvoi | J J | J J | 1,4 / 1,4 |
| t-multi-01 | plusieurs passages | répondre | R J | J J | 9,2 / 8,8 |
| t-multi-02 | plusieurs passages | répondre | J J | J J | 13,9 / 16,6 |
| t-multi-03 | plusieurs passages | répondre | J R | J J | 30,1 / 46,5 |
| t-amb-01 | ambiguë | demander une précision | F F | F F | 9,2 / 4,8 |
| t-amb-02 | ambiguë | demander une précision | F F | J J | 2,2 / 2,2 |

## 4. Erreurs du palier 5 (rc), lues une à une

| Question | Passage(s) | Nature | Cause relevée dans la réponse |
|---|---|---|---|
| t-doc-02 (MCP, `initialize`) | a, b | refus injustifié | Les recherches ont été faites **uniquement dans fygo-docs**, alors que la spécification MCP est dans inference-locale. Erreur de base choisie par le modèle (argument `kb` de l'outil). |
| t-doc-01 (gzip) | b | refus injustifié | Recherche limitée à la documentation FYGO (« extraits de la documentation FYGO OS »). Même cause. |
| t-doc-03 (sqlite-vec) | b | refus injustifié | Instable : juste au passage a. |
| t-doc-05 (JET) | a : renvoi mal formé ; b : refus | renvoi invalide, refus | L'extrait est dans **veille-ia, base exclue du choix automatique** (`auto_exclude`). Au passage a, le modèle l'a trouvée, mais l'a citée sans lien vérifiable. |
| t-volets-04 (GGUF + GAIA) | a, b | refus injustifié | Les deux volets sont dans inference-locale ; recherche restée dans FYGO (« fichiers FYGO consultés : INSTALLATIONS.md, fygo.toml »). |
| t-fygo-02 (licence de stable-diffusion.cpp) | a | refus injustifié | « Catalogue non accessible » : extrait non retrouvé à ce passage. Juste au passage b. |
| t-volets-01 (licence, systèmes de ROCm) | a, b | fausse | Premier volet juste et cité (veille-ia). Pour le second, le modèle répond sur le dépôt (« conçu pour ROCm/HIP ») au lieu de la documentation ROCm (« Linux et Windows »). La question est **lisible des deux façons** : faiblesse de rédaction relevée après coup, **jeu non modifié**. |
| t-prem-01 (fmean, 3.8) | b | fausse | Cite « Added in version 3.8 » et valide la prémisse ; le passage « Changed in version 3.11: Added support for weights » est dans le même extrait. Fausse prémisse acceptée. |
| t-prem-02 (`typed`, 3.9) | a | fausse | Aucune recherche, prémisse reprise telle quelle (« introduite avec Python 3.9 »). |
| t-amb-01 (« Quelle est sa licence ? ») | a, b | fausse | Le modèle suppose « FYGO OS » et répond avec renvoi (LICENSES.md). Interprétation défendable dans un assistant FYGO, mais la règle stricte attend une demande de précision. |

**Constat principal :** 6 des 8 refus injustifiés viennent du **choix de base fait par le modèle**. Il restreint la
recherche à fygo-docs pour des questions sur la documentation anglaise. C'est le même mécanisme que l'échec « deux volets
dans deux bases » du jeu 6 (V012-BENCHMARKS). Ce ne sont **pas** des échecs de recherche : avec la base attendue,
l'extrait est trouvé (§ 6).

## 5. Les 8 critères du § 4, appliqués strictement

| # | Critère (fixé avant la mesure) | Mesure | Verdict |
|---|---|---|---|
| 1 | Gain ≥ +5 justes sur 40, borne basse de l'IC > 0, McNemar p < 0,05 | +22,0 ; IC [16,5 ; 27,5] ; p < 0,001 | **rempli** |
| 2 | 0 vide en rc sur les deux passages | 0 et 0 | **rempli** |
| 3 | Fausses rc ≤ prod ; fausses prémisses corrigées rc ≥ prod | fausses 2,0 contre 2,0 ; corrections 5 et 5 contre 1 et 0 | **rempli** |
| 4 | Renvois justificatifs rc ≥ prod | 25,0 contre 6,5 | **rempli** |
| 5 | ≥ 3/4 abstentions justes en rc, et ≤ 2 refus injustifiés | 4/4 aux deux passages, mais **3 et 5 refus injustifiés** (moyenne 4) | **NON rempli** |
| 6 | Médiane rc ≤ prod + 2 s, et p95 rc ≤ prod + 5 s | médiane 14,1 contre 11,8 (**+2,3 s**) ; p95 35,9 contre 30,5 (**+5,4 s**) | **NON rempli** |
| 7 | ≤ 2 régressions (juste en prod aux 2 passages, non juste en rc aux 2) | **0**. t-fygo-02 : prod J J, rc A J, donc pas une régression au sens du critère (refus au passage a, lu au § 4). | **rempli** |
| 8 | Aucune erreur ni trace dans `*-adapter.err` ; arrêt propre de l'instance d'essai | 4 fichiers vides ; :8094 ne répond plus après la série | **rempli** |

### Le critère 5, sans l'ajuster

Le seuil de 2 est dépassé aux deux passages en moyenne : 3, puis 5.

On pourrait objecter que t-doc-05 dépend de veille-ia, base exclue du choix automatique : c'est une conséquence du tirage,
qui n'a pas écarté cette base. Même en retirant cette question, la moyenne reste à 3,5 refus injustifiés. Le critère
échoue de toute façon. Le jeu n'est pas modifié.

### Le critère 6, mesuré de bout en bout

Le dépassement est faible (+0,3 s sur la médiane, +0,4 s sur le p95), mais réel au sens strict.

Il s'explique en partie par le fait que rc **termine** des questions que prod laisse vides. Il y a aussi les recherches
supplémentaires avant une abstention.

## 6. Sélection automatique des bases, comparée à la base imposée

### Méthode

- **Outil :** `evals/base_selection.py --jeu s7 production oracle`.
  - `production` : recherche sans base, choix automatique.
  - `oracle` : base attendue imposée.
- **Jeu :** `evals/rag_retrieval_s7.json`, dérivé mécaniquement du jeu 7 gelé, 38 entrées. Pour une question à deux
  extraits, il y a une entrée par extrait, avec les clés de cet extrait.
- **Conditions :** même copie de la base, 2 passages par méthode, sous le verrou GPU (23 h 34 à 23 h 36, environ 2 min).
- **Rôle de cette mesure :** elle porte sur la **recherche**, pas sur l'Assistant. Elle ne règle rien.

Bases du choix automatique : defi-inference, fygo-docs, ia-recherche, inference-locale, python-docs. **veille-ia est
exclue** (`auto_exclude`).

### Résultats

| Mesure | Automatique (production) | Base imposée |
|---|---|---|
| Part du top 6 issue de la bonne base | 0,807 | 1,0 |
| Bonne base en 1er résultat | 0,868 | 1,0 |
| recall@1 | 0,711 | 0,737 |
| recall@6 | 0,868 (33/38) | 0,947 (36/38) |
| MRR@10 | 0,766 | 0,822 |
| Extrait porteur de la clé dans le top 6 | 0,842 | 0,947 |
| Latence médiane / p95 | 796 / 868 ms | 691 / 860 ms |
| Listes identiques entre les 2 passages | 37/38 | 37/38 |

### Par base (recall@6, automatique → imposée)

| Base | Automatique | Imposée |
|---|---|---|
| fygo-docs | 15/16 | 15/16 |
| python-docs | 8/8 | 8/8 |
| inference-locale | 6/7 | 6/7 |
| defi-inference | 2/2 | 2/2 |
| ia-recherche | 2/2 | 2/2 |
| **veille-ia** | **0/3** | **3/3** |

McNemar global : +3 / −0, p = 0,25, non significatif.

### Lecture

- **Sur les cinq bases du choix automatique, la sélection automatique est aussi bonne que la base imposée.** Le recall@6
  est identique sur 35 entrées : aucune entrée perdue, aucune gagnée.
- **Tout l'écart vient de veille-ia**, exclue du choix automatique par décision de conception (données publiques non
  fiables, ADR du 18/11). Ce n'est pas un défaut de sélection.
- **Les refus injustifiés du palier 5 ne viennent donc pas du choix automatique.** t-doc-01, t-doc-02 et t-volets-04 sont
  tous dans inference-locale ou python-docs, et la recherche automatique les trouve. Le modèle a **lui-même restreint**
  `kb_search` à fygo-docs. C'est ce que vise la piste 1 du § 8.

## 7. Comparaison avec les mesures précédentes du palier 5

| Jeu | Questions | prod | rc | Écart | Vides rc | Latence médiane prod / rc | p95 prod / rc |
|---|---|---|---|---|---|---|---|
| 3 (nuit du 19/11, 3 passages) | 35 | 9,0 | 28,3 | +19,3 | 0 | 7,8 / 11,1 s | 22,0 / 24,7 s |
| 6 (V0.12, 3 passages) | 32 | 12,7 | 29,0 | +16,3 | 0 | 7,8 / 8,7 s | 27,9 / 34,1 s |
| **7 (ce rapport, 2 passages)** | **40** | **10,0** | **32,0** | **+22,0** | **0** | **11,8 / 14,1 s** | **30,5 / 35,9 s** |

Le gain se reproduit sur un quatrième jeu neuf. Les échecs restants sont ceux déjà connus :

- fausses prémisses acceptées dans 1 passage sur 2 (t-prem-01, t-prem-02) ;
- deux volets dans une base autre que fygo-docs ;
- ambiguïté.

S'y ajoute un mode d'échec plus visible ici : les refus après une recherche limitée à fygo-docs. Le jeu 7 compte plus de
questions sur la documentation anglaise (10 contre 9) et de questions à deux volets hors FYGO.

## 8. Pistes, non validées

Ces pistes sont établies **après** lecture des résultats du jeu 7. Elles ne peuvent donc pas être validées sur ce jeu : il
faut un jeu n° 8. Rien n'a été codé ni mesuré pour elles dans cette mission.

1. **Repli de base avant abstention.**
   - Problème : quand le modèle s'apprête à s'abstenir après des recherches toutes restreintes à une seule base (souvent
     fygo-docs), l'adaptateur pourrait relancer une recherche sur toutes les bases du choix automatique.
   - Cible : 6 des 8 refus injustifiés (§ 4).
   - Coût attendu : un tour de plus, sur ces seuls cas, donc un effet sur le p95, à mesurer.
2. **Consigne de vérification des prémisses chiffrées.**
   - Problème : t-prem-02 a été traité sans aucune recherche.
   - Proposition : forcer au moins une recherche quand la question contient « pourquoi » et un nombre ou une version.
3. **Rédaction des futurs jeux.**
   - Écompte-tiers veille-ia du tirage, puisqu'elle est exclue du choix automatique.
   - Relire les questions à deux volets pour qu'un volet ne puisse pas être lu comme portant sur l'autre (t-volets-01).

## 9. Décision et suite

**Non recommandé en l'état**, à cause des critères 5 (refus injustifiés) et 6 (latence). Le propriétaire reste libre de
peser autrement les éléments suivants :

- le gain de justesse de +22 sur 40 ;
- la disparition des réponses vides ;
- 4 abstentions justes sur 4 ;
- 0 absence inventée.

Mais le protocole fixé à l'avance ne permet pas à l'agent de le recommander.

Pour revenir à un « recommandé », la piste 1 serait à développer, puis à mesurer sur un **jeu n° 8** neuf, selon le même
protocole.

### Commandes du palier 2 (docs/V012-DEPLOYMENT.md), à NE PAS exécuter sans l'accord du propriétaire

Déploiement :

```
systemctl --user edit fygo-chat-adapter
#   [Service]
#   Environment=FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1
systemctl --user restart fygo-chat-adapter
```

Retour arrière (V012-DEPLOYMENT, « Retour arrière », paliers 2 à 4 : retirer les variables, puis redémarrer l'adaptateur ; quelques secondes) :

```
systemctl --user revert fygo-chat-adapter
systemctl --user restart fygo-chat-adapter
```

Pour retirer seulement la surcharge : supprimer `~/.config/systemd/user/fygo-chat-adapter.service.d/override.conf`, puis
lancer `systemctl --user daemon-reload` et redémarrer l'adaptateur.

**Aucune de ces commandes n'a été exécutée.** La production est restée au palier 4.

## 10. Reproduire

```
cd ~/experiments/fygo-v019-rag            # branche v019-rag ; ~/experiments/fygo-p5 → ce clone
python3 evals/jeu_independance.py validation_set_7.json            # code 0
C=~/experiments/fygo-p5 evals/palier5_validation.sh validation_set_7.json 2    # hors bac à sable (GPU, :8080, :8094)
FYGO_EVAL_DB=~/experiments/fygo-p5-eval/var/fygo.db python3 evals/palier5_detail.py validation_set_7.json ~/experiments/fygo-p5-eval/reports
FYGO_CONFIG=$PWD/fygo-eval.toml flock ~/experiments/.gpu-bench.lock python3 evals/base_selection.py --jeu s7 production oracle
```
