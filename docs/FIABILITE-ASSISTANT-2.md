# Fiabilité de FYGO Assistant, suite — nuit du 19 au 20/11/2026

Branche locale `fiabilite2` (clone `~/experiments/fygo-fiab2`, partie de `v09`). **Rien n'est activé en production** ;
aucun service de production n'a été redémarré ni modifié. Suite de docs/FIABILITE-ASSISTANT.md (audit du 19/11 au soir).
Légende : **établi** = démontré par une mesure ou une lecture directe ; **mesuré** = exécuté et compté ; **relu** = lu
réponse par réponse (par l'agent, pas par le propriétaire) ; **hypothèse** = non vérifié.

Données et rapports : `~/experiments/fygo-fiab-data/reports/nuit-*` ; scripts de la nuit : `~/experiments/fygo-fiab-data/nuit/`.

<!-- RESUME -->

## A. Réponses finales vides — cause établie

### Méthode

1. **Historiques exacts** (`evals/empty_final_probe.py record`) : les questions du jeu n° 3 qui finissaient « n'a pas conclu »
   en production sont reposées à FYGO Assistant **dans un processus d'essai** (même code que l'adaptateur, sur une copie de la
   base `~/experiments/fygo-fiab-data/var-nuit/`) ; chaque appel au modèle est enregistré tel qu'envoyé (historique, outils,
   réponse, `finish_reason`). Résultat : 7 questions sur 10 atteignent le dernier tour sans outil ; **6 sur 7 rendent un contenu
   vide** (`finish = stop`, 84 à 160 jetons, raisonnement non vide) — le défaut de production est reproduit
   (`nuit-A-historiques.json`).
2. **Rejeu direct** (`evals/empty_final_probe.py replay`) : chaque historique est renvoyé à `http://127.0.0.1:8080` en ne
   changeant qu'un facteur à la fois, 2 répétitions (`nuit-A-rejeu.jsonl`, 160 appels).
3. **Texte brut** : `reasoning_format = none` (canaux harmony visibles), puis `/completion` sur le gabarit rendu par
   `/apply-template`, ce qui montre aussi les jetons de contrôle (`nuit-A-brut-completion.json`).

### Résultats du rejeu (issues sur 16 essais par variante, 8 historiques × 2)

<!-- TABLE_A -->

### Cause

**Établi** (texte brut, 12 essais sur les 6 historiques vides) : au dernier tour, le modèle **émet un appel d'outil**
(`<|start|>assistant<|channel|>analysis to=functions.kb_search code<|message|>{"query": …}` — 9 fois dans le canal
`analysis`, forme non conforme à harmony ; 3 fois dans `commentary` avec `<|constrain|>json`), terminé par `<|call|>`, jeton
de fin de génération. Aucun outil n'étant déclaré dans la requête, le serveur (llama.cpp b12418, analyseur gpt-oss) ne le
rend **ni en texte ni en `tool_calls`** : contenu vide, `finish_reason = stop`. Le raisonnement visible se termine toujours
par « Let's search… ». Dans les 2 essais non vides (x-inc-02), le canal `final` est bien émis, terminé par `<|return|>`.

Ce qui **n'est pas** la cause (mesuré) : la troncature (`max_tokens` 16 384 : toujours vide) ; la température (0 : vide) ;
le flux (vide aussi) ; les messages d'outil de l'historique (`sans_outil_hist`, système + question seulement : **toujours
vide** — la consigne système, qui décrit les outils, suffit à faire chercher le modèle) ; `tool_choice = none` avec les
outils déclarés (vide dans la majorité des cas : le serveur filtre aussi l'appel). Avec les outils déclarés, le même
historique produit un `tool_call` normal (13 / 16) : le modèle veut **chercher encore**, il ne « s'arrête » pas.

Ce qui rend un texte : un effort de raisonnement « low » (15 / 16) ; l'historique aplati avec la consigne « Tu ne peux plus
utiliser d'outil » (14 / 16). La consigne seule ajoutée à l'historique d'outils — c'est la forme de la conclusion forcée
de P1 — reste vide le plus souvent : c'est pourquoi P1 a parfois deux tentatives vides puis le filet (x-exp-05 du 19/11).

<!-- FIX_A -->

## B. Sélection documentaire (choix de la base)

### Constat de départ (19/11)
Sur les 11 questions du jeu n° 3 hors FYGO, la production n'atteint la bonne base que 2 fois ; P1–P4 9 fois. Le signal P2
(« terme absent de la base interrogée, présent dans… ») ne regarde que les termes **distinctifs** (sigles, chiffres, tirets,
majuscules internes) : il ne voit rien dans « argparse tutoriel option -v » (x-multi-03).

### Correctif expérimental (commit 08f4587, désactivé par défaut, `FYGO_CHAT_P2_WIDE=1`)
Le signal considère aussi les **mots pleins** de la requête (≥ 5 lettres, identifiants compris : `argparse`, `getLogger`), hors
mots courants, absents de la base interrogée. Trois gardes, pour ne favoriser aucune base artificiellement :
- **langue** : si la base interrogée n'est pas dans la langue de la question, les bases de la langue de la question ne sont
  pas désignées (« tutoriel » manque à une documentation anglaise parce qu'elle est en anglais, pas parce que le sujet est
  ailleurs) ; langue des bases estimée automatiquement (mots-outils sur un échantillon) ;
- **concentration** : la base désignée porte au moins la moitié des extraits du mot, et au moins 2 extraits ;
- **bases hors choix automatique** (`[knowledge] auto_exclude`, veille-ia) jamais désignées par un mot plein.
Une première version (critère de rareté globale, et un défaut qui déclarait le mot absent de la base interrogée) a été
écartée sur le jeu de développement.

### Mesure hors modèle (`evals/p2_signal_eval.py`, mesuré)
Jeu de **développement** séparé, écrit pour cette nuit : `evals/base_choice_dev.json` (40 questions : 28 nettes dont 8 en
anglais, 6 ambiguës, 6 sans réponse ; aucune question commune avec le jeu n° 3). La question sert de requête ; on simule une
recherche dans chacune des 5 bases documentaires. Le jeu n° 3 sert ensuite de **contrôle**, sans réglage après coup
(bases attendues = bases des extraits oracle).

| Jeu | Signal | Redirection juste (base erronée interrogée) | Fausse piste | Fausse alerte (bonne base interrogée) | Déclenché sans réponse |
|---|---|---|---|---|---|
| développement | origine | 50 / 126 | 8 | 4 / 44 | 3 / 30 |
| développement | **élargi** | **64 / 126** | 13 | 5 / 44 | 10 / 30 |
| développement | élargi sans garde de langue | 83 / 126 | 28 | 18 / 44 | 20 / 30 |
| jeu n° 3 (contrôle) | origine | 53 / 116 | 4 | 2 / 29 | 8 / 30 |
| jeu n° 3 (contrôle) | **élargi** | **66 / 116** | 8 | 3 / 29 | 9 / 30 |

Lecture : +13 à +14 redirections justes pour +4 à +5 fausses pistes ; la garde de langue est indispensable (sans elle, les
fausses alertes quadruplent). Cas ciblés : x-multi-03 et x-hom-06 (fygo-docs interrogée) désignent maintenant python-docs.
Les déclenchements sur les questions sans réponse montent (3 → 10 sur le développement) : risque de recherches inutiles,
pas d'invention en soi (le signal n'apporte aucun contenu).

<!-- B_ONLINE -->

## C. Citations : l'extrait cité soutient-il l'affirmation ?

### Vérificateur (`evals/citation_check.py`, outil d'évaluation)
Indépendant de P3 (`chat/claims.verify` sert à produire les réponses de P1–P4 : l'employer pour les juger serait circulaire) ;
on n'en reprend que le découpage en affirmations et l'extraction des ancres.
1. Chaque affirmation factuelle est rattachée à l'extrait **exact** dont le lien `/extrait/ID` est affiché sous la réponse.
2. **Ancres** : nombres, identifiants, options, sigles qui ne viennent pas de la question doivent figurer dans l'extrait
   (nom et section du document compris ; un identifiant qualifié `logging.getLogger` est accepté par son dernier composant).
3. **Recouvrement** de mots pleins (indicatif : nul entre une affirmation française et un extrait anglais).
4. **Juge local** gpt-oss-20b (température 0, effort « low ») : SOUTENUE / PARTIELLE / NON, d'après le seul texte de l'extrait.
Verdict : soutenue = ancres présentes ET juge SOUTENUE ; partielle = ancres présentes et juge PARTIELLE ; sinon non soutenue.
Une réponse a des **citations valides** si elle cite au moins une affirmation et qu'aucune n'est non soutenue.

### Étalonnage (`evals/citation_calibrate.py`)
40 paires (affirmation, extrait cité) tirées au hasard des réponses du 19/11, **relues par l'agent** (`nuit/calib-labels.json` :
34 S, 3 P, 2 N, 1 hors champ). Les vrais négatifs étant rares, deux familles de négatifs construits : la même affirmation
face à l'extrait d'une autre question (« croisé ») et un nombre altéré (« altéré »).

**Résultat (mesuré, 63 appels du juge, `reports/nuit-C-calibrage.json`)** :

| Méthode | Rappel sur les soutenues (34) | « Soutenue » à tort sur les négatifs (26 : 2 relus, 15 croisés, 9 altérés) |
|---|---|---|
| Ancres seules | 0,97 | 0,23 |
| Recouvrement ≥ 0,5 | 0,88 | 0,38 (8 altérés sur 9 acceptés) |
| Juge seul | 0,94 | 0,12 (3 altérés sur 9 acceptés) |
| **Vérificateur (ancres ET juge)** | **0,91** | **0,00** |

Le vérificateur combiné ne déclare aucun négatif « soutenu » et garde 91 % de rappel ; c'est la méthode retenue.
Limite : étiquettes relues par l'agent, pas par le propriétaire ; 2 vrais négatifs seulement, le reste construit.

### Application aux 12 passages de la série D (mesuré, 390 appels du juge, `reports/nuit-C-verif.json`)

Moyennes par passage (35 réponses ; valeurs des 3 passages entre parenthèses) :

| Configuration | Réponses aux citations valides | Affirmations citées | Soutenues | Non soutenues | Affirmations factuelles non citées | Part soutenue des citées |
|---|---|---|---|---|---|---|
| prod | 7,3 (9, 8, 5) | 20,3 | 12,7 | 7,3 | 72,3 | **0,62** |
| prodfix | 8,3 (8, 11, 6) | 22,3 | 13,7 | 7,0 | 108,3 | 0,61 |
| exp (palier 5) | 23,7 (22, 24, 25) | 53,3 | 43,0 | 5,3 | 26,3 | **0,81** |
| exp2 | **25,3** (26, 25, 25) | 60,0 | 54,0 | **3,3** | 24,7 | **0,90** |

Lecture :
- En production, plus d'un tiers des affirmations citées ne sont **pas** soutenues par l'extrait qu'elles citent, et la
  plupart des affirmations factuelles ne citent rien.
- Le palier 5 multiplie par 2,6 les affirmations citées et porte la part soutenue à 0,81.
- exp2 (P2 élargi, nouvel essai, « décomposer ») fait mieux sur la fidélité des citations : 0,90, et 3,3 non soutenues
  contre 5,3. Il n'apporte pourtant rien sur la justesse (section D). Ce gain de fidélité est une mesure, pas encore une
  décision : il reste à isoler la part de chaque élément.

## D. Production contre P1–P4 : 3 passages indépendants par configuration (mesuré, 20/11, 00 h 23 à 02 h 03)

Jeu n° 3 (35 questions), instance expérimentale :8094 à côté de la production, même base, contrôle corrigé strict (une
non-conclusion n'est jamais comptée comme abstention). Notation : `evals/fiab2_score.py`, `reports/nuit-D-comparaison.json`.

| Configuration | Justes /35 (moyenne ± écart-type ; valeurs) | Renvois valides | Non conclues | Abstentions justes /5 | Latence médiane | p95 |
|---|---|---|---|---|---|---|
| **prod** (code de production) | **9,0 ± 1,7** (10, 10, 7) | 7,3 | **7,3** | 2,3 | 7,8 s | 22,0 s |
| **exp** (P1–P4 + libellés = palier 5) | **28,3 ± 1,5** (27, 28, 30) | 25,7 | 0 | 4,3 | 11,1 s | 24,7 s |
| **exp2** (exp + P2 élargi + nouvel essai + « décomposer ») | **28,3 ± 0,6** (28, 29, 28) | 25,7 | 0 | 4,3 | 11,3 s | 32,7 s |
| **prodfix** (production + nouvel essai du tour final seul) | **11,7 ± 3,1** (11, 15, 9) | 8,0 | **0** | 4,3 | 9,5 s | 27,2 s |

Comparaisons appariées (mêmes questions, mêmes passages) :

| | Écart de justes par passage | IC 95 % (bootstrap) | Paires discordantes | McNemar |
|---|---|---|---|---|
| prod → exp | **+19,3** | [14,3 ; 24,0] | 59 contre 1 | p < 0,001 |
| prod → exp2 | +19,3 | [15,0 ; 23,7] | 60 contre 2 | p < 0,001 |
| prod → prodfix | +2,7 | [−1,0 ; 6,7] | 18 contre 10 | p = 0,18 (non significatif) |

**Hallucinations** : la seule question « sans réponse » répondue (x-abs-03, toutes configurations, 1 à 2 passages sur 3)
reçoit une réponse juste et sourcée (LICENSES.md : code propriétaire, aucune licence accordée). C'est la question qui est mal
classée (prémisse fausse), déjà signalée le 19/11. **0 hallucination relevée sur les 12 passages.**

Lecture :
- Le palier 5 (exp) confirme sur 3 passages chacun ce que montraient les mesures isolées du 19/11 : **+19 réponses justes
  sur 35**, au prix de +3,3 s de latence médiane.
- Le nouvel essai du tour final (prodfix) **supprime toutes les réponses vides** (7,3 → 0 par passage) et double les
  abstentions justes (2,3 → 4,3). Mais à lui seul il ne rend pas la production juste : les réponses vides deviennent surtout
  des abstentions ou des réponses incomplètes, car la cause principale reste le choix de base (indicateur « bonne base » du score : 1 en production contre 8,3 avec P1–P4).
- exp2 n'apporte rien de plus que exp en moyenne. Dispersion plus faible (0,6 contre 1,5), mais p95 plus élevé (+8 s).
  Le signal P2 élargi et la consigne « décomposer » **ne sont pas retenus** en l'état.
- Questions instables : 14 questions changent de verdict d'un passage à l'autre en production, 6 avec exp. Un seul passage
  ne suffit jamais à décider ; trois passages appariés, si.

## D bis. Isolement de P2 élargi et de « décomposer » (mesuré, 20/11, 05 h 19 à 06 h 18)

Mêmes conditions que D, 3 passages par configuration ; `reports/nuit-iso-comparaison.json`, `reports/nuit-C-verif-iso.json`.

| Configuration | Justes /35 | Écart contre exp (IC 95 %) | Abstentions justes /5 | Latence médiane / p95 | Part soutenue des citations | Citations toutes valides /35 |
|---|---|---|---|---|---|---|
| exp (palier 5) | 28,3 (27, 28, 30) | — | 4,3 | 11,1 s / 24,7 s | 0,81 | 23,7 |
| expw (+ P2 élargi) | 29,7 (31, 29, 29) | +1,3 [−1,0 ; 4,0], p = 0,45 | **5** | 11,2 s / 28,0 s | 0,86 | 23,0 |
| expd (+ « décomposer ») | 28,0 (29, 28, 27) | −0,3 [−3,7 ; 2,7], p = 1 | **5** | 12,1 s / 29,3 s | 0,88 | 23,0 |
| exp2 (les deux + nouvel essai) | 28,3 (28, 29, 28) | 0,0 [−2,7 ; 2,7], p = 1 | 4,3 | 11,3 s / 32,7 s | 0,90 | 25,3 |

Lecture :
- **Aucun élément n'a d'effet établi sur la justesse.**
- Chacun relève un peu la part des citations soutenues (0,81 → 0,86 à 0,90), mais avec une forte dispersion entre
  passages (expw : 12, 2 puis 4 affirmations non soutenues) et sans gain sur les réponses aux citations toutes valides.
- Les deux suppriment les réponses à x-abs-03 (0 sur 3 passages chacun) et donnent 5 abstentions justes sur 5.
- Coût : p95 +3 à +8 s.
- **Conclusion** : bénéfice plausible mais non démontré à 3 passages. Ils restent expérimentaux, à remesurer sur un jeu plus
  large si la fidélité des citations devient prioritaire.

## E. Confusions entre services proches, abstentions injustifiées

- La documentation est cohérente (SECURITY.md n° 14 : adaptateur 8091, interface 8092). Les erreurs viennent de l'extrait
  choisi pour citer (ARCHITECTURE, PROTOCOLE-COMPARAISON) et de l'ambiguïté du nom « FYGO Chat », qui désigne les deux. Le
  jeu n° 3 attend 8091 pour « FYGO Chat » (x-multi-01) : clé à revoir.
- Abstentions injustifiées restantes avec exp : x-multi-03 (3 passages sur 3), x-fren-05 (2 sur 3), x-prem-03, x-exp-05.
  Avec exp2 : x-fren-05 (2 sur 3), x-prem-03, x-hom-02. x-multi-03 disparaît avec le signal élargi, mais d'autres apparaissent.

## Recommandations (au propriétaire, rien n'est déployé)

1. **Palier 5 (exp)** : le gain est établi sur 3 passages appariés (+19,3, IC [14,3 ; 24], p < 0,001), sans hallucination.
   Proposition : l'activer en production (redémarrage de fygo-chat-adapter), puis le mesurer à nouveau sur la production.
2. **Ajouter `FYGO_CHAT_FINAL_RETRY` au palier 5** (déjà actif dans exp2 sans effet négatif sur la justesse) : cause
   établie, suppression totale des réponses vides. Seul, il ne suffit pas.
3. Signal P2 élargi et consigne « décomposer » : isolés (section D bis). Aucun effet établi sur la justesse ; léger gain
   de fidélité des citations, dans le bruit ; p95 +3 à +8 s. **Pas d'activation** ; à remesurer sur un jeu plus large.
4. Jeu n° 3 : reclasser x-abs-03 (prémisse fausse) et revoir la clé de x-multi-01 avant la prochaine mesure.


