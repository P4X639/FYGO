# FYGO OS V0.11 — mesures (20/11/2026)

Les mesures ont été faites sur une instance d'essai :

- adaptateur :8094 ;
- copie de la base (`~/experiments/fygo-v010-eval/var`) ;
- vrai modèle gpt-oss-20b, le serveur d'inférence de production étant lu sans modification ;
- un seul banc GPU à la fois, sous le verrou `~/experiments/.gpu-bench.lock`.

Rapports bruts : `~/experiments/fygo-v011-eval/reports/`. Notation : `evals/fiab2_score.py`, contrôle strict (clés présentes
**et** renvois valides).

## 1. Assistant — jeu de validation n° 5 (31 questions neuves, construit avant toute mesure)

Le jeu tire ses extraits au hasard (graine 20261121), hors des oracles de tous les jeux précédents.

Catégories nouvelles :

- entités proches : GPTQ / GPTQ-R, S4 / S6 ;
- une **contradiction réelle** entre deux sources : bloc vLLM de 16 dans l'article, 64 depuis vLLM 0.34 ;
- multi-passages sur deux bases.

Catégories reprises : fausses prémisses, questions sans réponse (absence vérifiée en plein texte), questions ambiguës,
questions générales.

| Configuration | Justes /31 (passages) | Renvois valides | Non conclues | Abstentions justes /3 | Latence médiane | p95 |
|---|---|---|---|---|---|---|
| production (palier 4) | **7,7** (8, 6, 9) | 3,0 | 7,3 | 2,0 | 15,6 s | 29,7 s |
| palier 5 (« rc », V0.10) | **24,7** (22, 27, 25) | 19,7 | 0 | 3 | 14,5 s | 31,5 s |
| v11 = rc + second regard + garde anti-boucle | **26,0** (26, 26, 26) | 20,0 | 0 | 3 | 15,0 s | 41,7 s |
| v11r = v11 + outil `kb_research` proposé | 27,5 (28, 27), 2 passages | 21,0 | 0 | 3 | 14,4 s | 34,8 s |

Comparaisons appariées par question (bootstrap 10 000 tirages, McNemar exact) :

| | Écart | IC 95 % | McNemar | Lecture |
|---|---|---|---|---|
| production → palier 5 | +17,0 | [12,7 ; 21,3] | p < 0,001 | **confirmé** sur un 2ᵉ jeu neuf (après le jeu 4) |
| palier 5 → v11 | +1,3 | [−1,0 ; 3,7] | p = 0,45 | **non significatif** ; v11 plus stable (26/26/26 contre 22 à 27) |
| palier 5 → v11r (2 passages) | +3,0 | [0,5 ; 6,0] | p = 0,11 | non significatif ; **`kb_research` n'a jamais été appelé** par le modèle |

Fonctionnement des candidats (journal de l'instance) :

- **Second regard** : 36 déclenchements. Il a produit 22 reformulations ; la vérification affirmation par affirmation
  en a retenu 9 et rejeté 13.
- **Aucune abstention juste perdue** : 3/3 à chaque passage. Le second regard ne transforme pas une absence en
  réponse inventée.
- **Garde anti-boucle** : 0 déclenchement pendant ces passages ; un seul cas réel connu (production, passage a).
- **Outil `kb_research`** : 0 appel. Proposé à côté de `kb_search`, il n'est pas choisi par gpt-oss-20b.

**Décision.**

- Le palier 5 reste la recommandation. C'est le palier 2 du plan V0.11, en attente de l'accord du propriétaire.
- Second regard et garde anti-boucle : **pas de gain reproductible démontré, ils restent désactivés.** Ils sont sans
  danger mesuré. Le second regard coûte 10 s de plus au p95.
- Ils restent les premiers candidats à mesurer sur un jeu plus grand : 31 questions × 3 passages ne permettent pas de voir
  un écart de 1 à 2 questions.

Échecs restants communs à toutes les configurations :

- **z-contra-01** (contradiction vLLM) : le modèle ne donne que la valeur de l'article. La note de version de la base
  veille-ia n'est pas trouvée, car cette base est exclue du choix automatique.
- **z-prem-01** (« 35,2 BLEU ») : la fausse prémisse est souvent acceptée.
- **z-amb-01** : le modèle répond au lieu de demander une précision.

## 2. Recherche documentaire au niveau recherche (sans génération)

Voir docs/V011-RAG.md § 2. La recherche en plusieurs étapes ne bat pas la référence (35 contre 38 sur 47), et le score
du reclassement ne détecte pas l'absence d'information (1,0 sur les 6 questions sans réponse).

## 3. Données (sous-agent, puis essai réel dans le chat)

- Trois jeux synthétiques nouveaux, oracle indépendant du code : **176/176** valeurs justes après correction, contre 4/176
  avant (docs/V011-DATA.md).
- Essai réel dans le chat (instance d'intégration, gpt-oss-20b), deux défauts trouvés puis corrigés : § 5.

## 4. Routage et chargement des modèles (mesure passive)

Chargement médian relu dans le journal de fygo-llm, 109 chargements du 13 au 20/11 :

| Modèle | Chargement médian | Nombre de chargements |
|---|---|---|
| gpt-oss-20b | 4,0 s | 37 |
| qwen3.6-35b-a3b | 8,0 s | 27 |
| gpt-oss-120b | 21,1 s | 21 |
| embeddings | 0,7 s | — |
| reclassement | 1,0 s | — |

Voir docs/V011-ROUTAGE.md.

## 5. Parcours complets réels (instance d'intégration isolée, `evals/integration_v011.py`)

| Parcours | Résultat | Détail |
|---|---|---|
| Chat → RAG → réponse sourcée | ✔ | valeur juste (16), renvoi avec lien signé vers l'extrait |
| Chat → proposition de mission → confirmation → exécution | ✔ | rien avant « oui » ; mission 34 lancée après « oui », 689 s, statut **à relire** : le relecteur a trouvé et corrigé une attribution fausse (sélection gloutonne d'OBQ attribuée à GPTQ) |
| Chat → données → rapport | ◐ (1 essai réussi sur 3) | essai 1 : tableaux incohérents (doublons comptés dans l'un), « montant » pris en TTC sans demander ; essai 2 : erreurs de syntaxe d'arguments, abandon, puis total avec doublons (1 047 418,33 €) ; **essai 3 (après corrections) : total HT juste 1 036 355,10 € (oracle), et « montant total » → le modèle demande HT ou TTC** |
| Chat → image → édition | ✔ fonctionnel, ◐ qualité | essai 1 : refus correct du contrôle d'admission mémoire (10,2 Gio libres pour 12) ; essai 2 : la configuration de l'instance n'avait que `txt2img` (copie ancienne) ; **essai 3 : génération 33 s après « oui », puis « ajoute un voilier en bas » → `media_edit` (pas une nouvelle image), nouvelle version 35 s après « oui », original inchangé (empreinte)**. Qualité : la zone « bas » couvrait la falaise et la maison, remplacées par de la mer ; le phare semble posé dans l'eau (docs/img/v011/edition-avant.png, edition-apres.png) |

Corrections apportées à la suite de ces essais réels (chacune avec un test) :

- **0accaa8** : colonne ambiguë refusée en nommant les candidates.
- **0b3d5d2** : doublons comptés signalés dans un regroupement.
- Commit suivant :
  - listes transmises en texte lues comme littéraux (`ast.literal_eval`, rien n'est exécuté) ;
  - agrégat « somme(X) » accepté.

Un essai réussi après deux échecs n'établit pas la fiabilité. Les outils de données dans le chat restent à mesurer sur
plusieurs fichiers et plusieurs passages avant activation.

## 6. Missions et sécurité (sous-agent, docs/V011-MISSIONS-SECURITE.md)

- **Arrêt brutal pendant l'écriture** d'un fichier de 48 Mio : fichiers partiels sous le nom définitif, 9/20 avant,
  **0/20** après.
- **Campagne SIGKILL** : 80 arrêts sur 80 repris correctement, à quatre moments différents.
- **5 failles serveur trouvées et corrigées**, chacune avec un test qui échoue sans la correction.

## 7. Tests

**730 tests**, tous réussis, 5 ignorés : 4 tests bwrap dans le bac à sable et 1 préexistant. Il y en avait 631 sur main.
