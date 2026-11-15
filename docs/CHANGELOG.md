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
