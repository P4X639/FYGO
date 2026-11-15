# VISION

FYGO OS est un environnement de travail et de recherche pour un ingénieur IA, sur sa
propre machine : il comprend un objectif, le décompose, choisit les modèles adaptés,
fait travailler des agents spécialisés, retient ce qu'il apprend et s'améliore — dans
un cadre sécurisé, mesurable et réversible.

Trois convictions guident la conception :

1. **Mesurer plutôt que croire.** Le choix d'un modèle, d'un moteur ou d'une
   modification du système repose sur des mesures faites sur cette machine, enregistrées
   et rejouables — pas sur des classements publics ni sur l'avis d'un modèle.
2. **Fédérer plutôt que réécrire.** Les moteurs d'inférence, les modèles, la recherche et
   le stockage existent. La valeur propre de FYGO OS est la boucle qui les relie :
   mesure → routage → mission → mémoire → évolution contrôlée.
3. **Ne dépendre de personne.** Aucun modèle, fournisseur ou agent n'est indispensable ;
   le système reste petit et lisible pour que son propriétaire, ou n'importe quel agent,
   puisse le reprendre en une heure.

Ce que FYGO OS n'est pas : un chatbot, une interface de plus autour d'un LLM, une
distribution Linux, ni un système qui se modifie sans accord humain.

Correspondance avec les capacités visées : Brain (`brain.py`), Agents (`agents.py`),
Memory (`memory.py`), Discovery (`discovery.py`), Compute (`compute.py`), Guardian
(`guardian.py`), Evolution (`evolution.py`). Studio et Automation sont des usages des
agents, pas des modules. Cluster n'est qu'amorcé (points d'accès distants).
