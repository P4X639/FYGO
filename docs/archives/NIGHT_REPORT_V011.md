<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# FYGO OS V0.11 — rapport de mission (20/11/2026, 15 h 18 → 17 h 30)

**Branche `v011`** (clone `~/experiments/fygo-v011`, partie de main 65e45d4 = V0.10 fusionnée) ; version candidate
**`v011-rc1`**. **Rien n'est fusionné, rien n'est activé, aucun service de production n'a été redémarré.**

Méthode de travail :

- trois chantiers ont été confiés à des sous-agents, chacun dans son clone : données, missions et sécurité, portail ;
- le coordinateur a mené les autres chantiers, mesuré, fusionné les branches et fait les essais réels ;
- tous les essais ont tourné sur des copies : base d'évaluation, instance d'intégration `~/experiments/fygo-v011-integ`.

## A. Rapport exécutif

**Ce qui fonctionne réellement (testé avec le vrai modèle et le vrai GPU, sur une copie)**

1. **Palier 5 de l'Assistant** (déjà en attente depuis la V0.10) : confirmé sur un **deuxième jeu neuf**.
   - 7,7 → **24,7/31**, avec 0 réponse vide (la production en a 7,3 par passage), p < 0,001.
   - Latence inchangée.
   - C'est le gain le plus important disponible aujourd'hui. **Il attend votre accord** (palier 2).
2. **Parcours complets réussis dans le chat** :
   - question documentaire → réponse avec renvoi vérifiable ;
   - proposition de mission → « oui » → exécution, le relecteur ayant trouvé et corrigé une erreur factuelle ;
   - image → « oui » → génération (33 s) → « ajoute un voilier » → édition (35 s), original conservé ;
   - analyse d'un CSV français → total juste, et demande de précision sur une colonne ambiguë.
3. **Données** : `data_analyse` comprend les fichiers « à la française » (virgule décimale, espaces, unités, dates
   mêlées, colonnes ambiguës). Sur trois nouveaux jeux avec oracle indépendant : **176/176** valeurs justes, contre 4/176.
4. **Missions** :
   - aucun fichier partiel après un arrêt brutal (0/20, contre 9/20) ;
   - 80 reprises sur 80 correctes après SIGKILL ;
   - chiffres du livrable contrôlés contre les sources ;
   - droits limités au plan de la mission.
5. **Sécurité** : 5 failles côté serveur trouvées et corrigées. La plus sérieuse : un objectif de mission comme
   `--resume=7`, proposé depuis le chat, était lu comme une option et pouvait relancer la mission d'un autre compte.
   - En production, l'identité web est désactivée (un seul compte) : c'est inexploitable aujourd'hui entre comptes.
   - La correction est **indispensable avant toute activation de l'identité**.
6. **Portail** : chaque service affiche son autorisation, ses limites et son statut réel. « Code présent » est distingué
   de « fonction activée ». La recherche par intention :
   - 22/22 sur le jeu de réglage ;
   - **9/14 au premier passage sur un jeu de contrôle indépendant**.

**Ce qui n'a pas apporté de gain démontré (et reste désactivé)**

- **Second regard de l'Assistant** (relance de la recherche dans toutes les bases quand la réponse dit « pas trouvé ») :
  - +1,3 question, **non significatif** (p = 0,45), pour +10 s au p95 ;
  - sans danger mesuré : aucune abstention juste perdue ;
  - il rend les résultats plus stables (26/26/26).
- **Recherche documentaire en plusieurs étapes** : pas meilleure que la recherche actuelle au niveau recherche. Le modèle
  n'appelle jamais l'outil `kb_research` quand il est proposé.
- **Arrêt « preuve insuffisante » fondé sur le score de reclassement** : **ne fonctionne pas**. Le score vaut 1,0 même
  pour les questions sans réponse. Ce constat négatif est utile : il évite de croire à un faux garde-fou.

**Problèmes constatés (non résolus)**

- **Édition d'image par zone** : la zone « bas » a remplacé la falaise par de la mer, et le phare semble posé dans l'eau.
  Une édition guidée par l'instruction demande un modèle dédié (FLUX.2 klein, ≈ 2,9 Go), donc votre accord pour le
  télécharger.
- **Images bloquées par la mémoire** : le contrôle d'admission refuse quand qwen3.6 reste chargé (10,2 Gio libres pour 12).
- **Outils de données dans le chat avec gpt-oss-20b** : un essai réussi sur trois. Le modèle se trompe de syntaxe
  d'arguments et ignore les avertissements.
- **Erreurs persistantes de l'Assistant, toutes configurations** :
  - contradiction entre sources non signalée (la note de version de la base veille-ia n'est pas cherchée) ;
  - fausse prémisse « 35,2 BLEU » souvent acceptée ;
  - question ambiguë souvent traitée sans demander de précision.

**Décisions demandées au propriétaire** (détail : § D et docs/V011-DEPLOYMENT.md)

1. Palier 2 de la V0.10 / V0.11 : **activer le palier 5 de l'Assistant** (variables d'environnement de l'adaptateur).
2. **Fusionner `v011-rc1`** (palier 1 : correctifs de sécurité et de missions actifs, nouvelles options désactivées).
   Redémarrage de fygo-ui et de l'adaptateur.
3. Vérification des chiffres des missions **bloquante** ou non (`[missions] claims_blocking`, `false` dans la branche).
4. Téléchargement de FLUX.2 klein 4B (édition guidée par instruction) et de Real-ESRGAN (agrandissement réel).
5. Mémoire : plafonner le cache d'invites ou réduire le délai de mise en veille de fygo-llm (redémarrage de fygo-llm).
6. Avant d'activer les outils de données dans le chat : un essai sur vos propres fichiers.

## B. Tableau des fonctionnalités

États : **développé** (code sur la branche) · **testé** (tests automatiques) · **validé** (essai réel mesuré) ·
**fusionné** (sur main) · **activé** (en production). Rien de la V0.11 n'est fusionné ni activé.

| Fonctionnalité | Avant | Après | Tests | Gain | Limites | Statut | Décision requise |
|---|---|---|---|---|---|---|---|
| Assistant palier 5 (V0.10) | prod 7,7/31, 7,3 vides | 24,7/31, 0 vide | 3 passages × 2 configurations, jeu 5 neuf | **+17, p < 0,001** (2ᵉ jeu neuf) | 3 erreurs persistantes (ci-dessus) | validé, non activé | **oui : activer** |
| Second regard (V0.11) | 24,7 | 26,0 | 3 passages, 36 déclenchements | +1,3, p = 0,45 | +10 s au p95 | testé, validé sans gain démontré | non (désactivé) |
| Garde anti-boucle | 1 réponse en boucle | traitée comme vide | 747 réponses rejouées : 0 faux positif | 1 cas connu | jamais déclenchée pendant les passages | testé | non |
| Recherche en plusieurs étapes / `kb_research` | — | prototype | 7 tests, mesure au niveau recherche | aucun (35 contre 38/47) | absence non détectable par le score | développé, testé | non |
| Données « à la française » | 4/176 | 176/176 | 18 tests (échouent sans correction), oracle indépendant | ×44 | oracle et code issus de la même spécification | testé, validé (CLI) | fusion |
| Données dans le chat | non essayé | 1 essai juste sur 3 | 3 essais réels | 4 défauts corrigés | gpt-oss-20b se trompe d'arguments | testé, validé partiellement | essai sur vos fichiers |
| Image → édition dans le chat | non essayé (V0.10) | parcours complet | 3 essais réels | fonctionne | qualité de l'édition par zone | validé (fonction), qualité ◐ | FLUX.2 klein |
| Missions : écriture atomique, SIGKILL | 9/20 fichiers partiels | 0/20 ; 80/80 reprises | 49 tests nouveaux, campagnes réelles | robustesse | délai n'interrompt pas un appel modèle en cours | testé, validé | fusion |
| Missions : vérification des chiffres | relecteur seul | chiffres contrôlés contre les sources | tests ; cas réel n° 1 attrapé | erreurs factuelles détectées | un nombre peut coïncider par hasard | testé | bloquante ou non |
| Missions : droits par plan | droits du rôle | droits du plan ∩ configuration courante | tests | moindre privilège | console web sans `--droits` | testé | fusion |
| Sécurité : 5 failles serveur | présentes | corrigées | 21 tests d'attaque | — | rebinding DNS non traité | testé | **fusion (avant l'identité)** |
| Portail : cartes complètes, statut réel | 6/22 intentions | 22/22 (réglage), 9/14 (contrôle) | 21 tests, Firefox 34/34 | recherche honnête | lexicale ; mobile < 500 px non vérifié | testé, validé | fusion |
| Routage | 20b par défaut | inchangé ; coût de chargement mesuré | mesure passive (109 chargements) | décision documentée | pas de routage automatique | documenté | non |

## C. Démonstration (instance d'intégration isolée, déjà jouée)

```
cd ~/experiments/fygo-v011-eval
TAG=demo flock ~/experiments/.gpu-bench.lock ./integ.sh rag donnees image mission   # ≈ 15 min, adaptateur :8095
```

Rapports des essais joués : `reports/integ1.json` à `integ3.json`. Vignettes avant/après : docs/img/v011/.

## D. Rapport technique

- docs/V011-BENCHMARKS.md : toutes les mesures.
- docs/V011-RAG.md : prototype, constats négatifs, causes réelles d'échec.
- docs/V011-DATA.md
- docs/V011-MISSIONS-SECURITE.md
- docs/V011-PORTAIL.md
- docs/V011-ROUTAGE.md
- docs/V011-DEPLOYMENT.md : paliers et retour arrière.

Tests : **731**, tous réussis, 5 ignorés (631 sur main).

Ressources consommées :

- **GPU** : environ 1 h 50 sous le verrou unique, dont 17 passages de l'Assistant, la mesure de recherche et 3 essais
  d'intégration.
- **Disque** :
  - copies d'essai : 70 Mo ;
  - images : 5 Mo ;
  - aucun modèle ajouté.

## E. Feuille de route (par utilité réelle)

1. **Activer le palier 5** : le gain est mesuré deux fois, sur deux jeux neufs.
2. **Fusionner la V0.11** : correctifs de sécurité et robustesse des missions.
3. **Choix de base par l'Assistant** : c'est la première cause d'échec. Deux pistes :
   - inclure la base de veille datée dans le choix automatique pour les questions de version ;
   - mesurer le second regard sur un jeu de 100 questions, seule façon de voir un écart de 1 à 2 questions.
4. **Édition d'images guidée par instruction** (FLUX.2 klein, après accord) et partage mémoire entre LLM et images.
5. **Données dans le chat** : essais sur de vrais fichiers, comparaison N / N−1, conversion d'unités explicite.
6. **Fausses prémisses et ambiguïtés** : jeu dédié plus grand. CLARIFY (V0.10) n'a pas été remesuré ici.
7. **Comparaison de deux versions d'un document, documents obsolètes** : non commencé ; il faut une notion de version dans
   la base.
