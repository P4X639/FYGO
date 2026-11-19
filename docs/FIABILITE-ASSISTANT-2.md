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

<!-- SECTIONS -->
