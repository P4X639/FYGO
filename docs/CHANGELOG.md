# CHANGELOG

## 0.1.0 — 2026-11-15
Première version fonctionnelle.
- Compute : llama-server en mode routeur piloté par le registre ; profils cpu/gpu ; llama-bench.
- Brain : routage par scores mesurés, escalade, validation croisée.
- Agents : quatre rôles, boucle d'outils, orchestration de missions avec leçon mémorisée.
- Memory : SQLite FTS5 + vecteurs, fusion RRF.
- Guardian : permissions par rôle, confinement, exécution isolée (bwrap), audit, clé d'API locale.
- Evolution : propose / measure / promote (accord humain) / rollback.
- Discovery : veille GitHub et Hugging Face.
- Interface de supervision, CLI, sauvegarde, 24 tests.

## 0.2.0 — 2026-11-15
- `fygo autotune` et profil `auto` : choix mesuré CPU / Vulkan / ROCm par modèle, appliqué
  par le serveur et pris comme coût par le routeur.
- `fygo doctor`, `fygo report`.
- Suite d'évaluation `hard` ; réponse brute conservée pour les tâches échouées.
- Détection et second essai des réponses vides par raisonnement tronqué.
- Mesure des pics de mémoire résidente et de VRAM pendant les benchmarks.

## 0.3.0 — 2026-11-15
- GPU Vulkan en service ; base CPU mesurée avec `-dev none` ; mémoire GPU incluant le GTT.
- Suite d'évaluation agentique à tests cachés ; catégorie `agent` pour router le développeur.
- Relecteur sur preuves, avec accès en lecture à l'espace de travail.
- Passerelle compatible OpenAI (`fygo-auto`, `fygo-fast`) sur le port de l'interface.
- Boucle d'agent : relance du développeur muet, second tirage sur appel d'outil mal formé.
- Exécution du code des agents avec imports locaux (`-E -s`).
- `models_max = 3` et marge de VRAM ; gpt-oss-120b ajouté au registre.
