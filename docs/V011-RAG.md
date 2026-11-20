# FYGO OS V0.11 — recherche documentaire avancée (chantier RAG, 20/11/2026)

## 1. Prototype : recherche en plusieurs étapes (`fygo/research.py`)

Désactivé par défaut. Il est servi de deux façons :

- l'outil de chat `kb_research` (`FYGO_CHAT_RESEARCH=1`) ;
- le « second regard » de l'Assistant (`FYGO_CHAT_SECOND_LOOK=1`, § 3).

Fonctionnement :

- découpage de la question en volets : ceux que donne le modèle, sinon un découpage sur « et d'après… » ;
- recherche de chaque volet dans **toutes** les bases que le rôle peut lire ; les droits sont vérifiés côté serveur, comme
  pour `kb_search` ;
- reformulation (requête doublée en anglais, puis mots-clés seuls) tant que le budget de 6 recherches le permet ;
- statut explicite par volet :
  - « preuve trouvée » ;
  - « preuve insuffisante » : recherche faite, rien d'assez pertinent ;
  - « recherche en échec » : erreur technique, ce n'est **pas** une absence d'information ;
- dates des documents retenus quand plusieurs sources répondent, pour signaler une divergence et la source la plus
  récente (notes de veille datées dans leur nom, sinon date d'indexation) ;
- trace de chaque recherche : requête, bases, meilleur score, durée.

Tests : `tests/test_research.py` (budget, statuts, base interdite jamais interrogée, échec technique, dates).

## 2. Mesure au niveau recherche (sans modèle de génération) — `evals/research_eval.py`

Jeux 4 et 5, questions avec extrait oracle. La référence est ce que fait `kb_search` sans base (choix automatique, 5 extraits).

| | Référence : oracle trouvé | Multi-étapes : oracle trouvé | Temps médian |
|---|---|---|---|
| Jeu 4 (24 questions) | 21 (18 complets) | 20 (18 complets) | 0,73 s / 0,74 s |
| Jeu 5 (23 questions) | 17 (16 complets) | 15 (14 complets) | 0,69 s / 0,72 s |

**Constat négatif 1.** Au niveau recherche, le prototype ne fait pas mieux que la référence :

- il gagne `y-multi-03` et `z-multi-01` (questions à deux volets) ;
- il perd `y-doc-08`, `z-doc-12`, `z-proche-01` et `z-multi-02`.

Il ne garde que les extraits au-dessus du seuil, d'où une liste plus courte. La référence trouve déjà l'extrait dans
la plupart des cas. **Les échecs de l'Assistant ne viennent donc pas surtout du moteur de recherche** : ils viennent de
la base que choisit le modèle (§ 3).

**Constat négatif 2 : l'arrêt « preuve insuffisante » ne fonctionne pas avec ce seuil.** Sur les 6 questions sans
réponse des jeux 4 et 5, le meilleur score du reclassement vaut **1,0**. Le reclassement juge l'extrait « sur le sujet »
(il parle de BLEU, de watts, de Mamba) même quand il ne contient pas la valeur demandée. Un seuil de pertinence ne peut
pas détecter l'absence. Ce rôle est confié à la vérification des affirmations (P3), qui contrôle que chaque phrase est
soutenue par un extrait.

## 3. Ce qui échoue réellement : le choix de la base par le modèle

Échecs du palier 5 sur le jeu 5 (passage a), 9 sur 31 :

| Cause | Questions | Nombre |
|---|---|---|
| le modèle cherche dans **une seule** base (fygo-docs ou inference-locale) et conclut « pas trouvé » | z-doc-12, z-doc-13, z-proche-02, z-contra-01 ; z-doc-03 (fygo-docs au lieu de llama.cpp) | 5 |
| fausse prémisse acceptée | z-prem-01 (« 35,2 BLEU ») | 1 |
| demande de précision attendue, réponse donnée | z-amb-01, z-amb-02 | 2 |
| deux volets, un seul cité | z-multi-01 | 1 |

D'où le candidat « second regard » : sur une réponse « pas trouvé », FYGO relance la recherche en plusieurs étapes dans
toutes les bases autorisées. Le modèle reformule à partir de ces seuls extraits, et sa réponse n'est retenue que si chaque
affirmation est soutenue. Mesure : docs/V011-BENCHMARKS.md.

## 4. Autres capacités demandées : état honnête

| Capacité | État |
|---|---|
| Informations réparties sur plusieurs documents | volets cherchés séparément (prototype) ; gain mesuré au niveau recherche sur 2 questions seulement |
| Contradiction entre sources | une question réelle (`z-contra-01`, vLLM : bloc de 16 dans l'article, 64 depuis la 0.34) ; dates fournies au modèle par le prototype |
| Comparaison de deux versions d'un document, documents obsolètes | **non développé** : les dates d'indexation existent, mais aucune notion de version d'un même document dans la base |
| Tableaux de PDF et de documents bureautiques | inchangé (extraction V0.8) ; non mesuré dans cette mission |
| Collections volumineuses, actualisation incrémentale | inchangées (mise à jour incrémentale par empreinte, V0.3) ; non mesurées |
| Traçabilité | trace de chaque recherche dans le résultat et dans le journal (`chat_research`, `chat_second_look`) |
