# NEXT_STEPS — par ordre de priorité

## Propriétaire (terminal normal, quelques minutes)
1. `scripts/gpu-check.sh` — mesure CPU/Vulkan et écrit le plan de calcul (10 à 20 min).
2. `scripts/install-services.sh` — services permanents ; ouvrir http://127.0.0.1:8090.
3. Trancher l'expérience `discovery-score` (`fygo evolve promote discovery-score --approve`
   ou la laisser).
4. Vérifier hors bac à sable que l'exécution isolée fonctionne :
   `python3 -c "from fygo.system import System; print(System().guardian.bwrap_ok())"` → `True` attendu.

## Prochain agent
1. Lire `var/compute-plan.json` et la table `bench` après le passage de `gpu-check.sh` ;
   reporter les mesures Vulkan dans BENCHMARKS.md ; vérifier que `fygo status` montre les
   deux modèles disponibles et que la relecture des missions devient indépendante.
   Première exécution réelle de la branche GPU : s'attendre à des défauts à corriger.
2. Durcir encore l'évaluation (ROADMAP jalon 2) : 18/19 pour les deux modèles ne les
   départage pas. Viser des tâches d'agent complètes et du contexte long. C'est le
   verrou : routage et Evolution ne valent que ce que vaut la mesure.
3. Borner le raisonnement (`--reasoning-budget` de llama-server) et mesurer l'effet sur
   les réponses vides et sur le score.
4. ROCm : seulement si Vulkan déçoit (D-005).
5. Valider Podman hors bac à sable, puis SearXNG en conteneur pour la recherche web.
6. Ajouter l'authentification de l'interface si la machine devient partagée.

## Questions ouvertes pour le propriétaire
- L'agent doit-il pouvoir utiliser le GPU depuis Claude Code (D-002) ?
- Des points d'accès distants (modèles payants) sont-ils souhaités ? Aucun n'est configuré.
