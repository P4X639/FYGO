# NEXT_STEPS — par ordre de priorité

## Propriétaire (terminal normal, quelques minutes)
1. `scripts/gpu-check.sh` — première validation et mesure GPU.
2. `scripts/install-services.sh` — services permanents ; ouvrir http://127.0.0.1:8090.
3. Trancher l'expérience `discovery-score` (`fygo evolve promote discovery-score --approve`
   ou la laisser).
4. Vérifier hors bac à sable que l'exécution isolée fonctionne :
   `python3 -c "from fygo.system import System; print(System().guardian.bwrap_ok())"` → `True` attendu.

## Prochain agent
1. Lire les mesures GPU dans la table `bench` ; mettre à jour BENCHMARKS.md, ADR-004 et
   les `prior`/`cost` du registre. Si Vulkan échoue : télécharger le build ROCm 10.0.
2. Évaluer Qwen3.6-35B (`fygo eval`) ; vérifier que la relecture devient indépendante.
3. Durcir `evals/core.json` (voir ROADMAP jalon 2) : c'est le verrou de tout le reste,
   car routage et Evolution ne valent que ce que vaut la mesure.
4. Tester une restauration complète à partir de `~/backups` (ROLLBACK.md) et le noter.
5. Valider Podman hors bac à sable, puis SearXNG en conteneur pour la recherche web.
6. Ajouter l'authentification de l'interface si la machine devient partagée.

## Questions ouvertes pour le propriétaire
- L'agent doit-il pouvoir utiliser le GPU depuis Claude Code (D-002) ?
- Des points d'accès distants (modèles payants) sont-ils souhaités ? Aucun n'est configuré.
