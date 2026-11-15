# PROGRESS

## Session 1 — 2026-11-15
Shell bloqué (bac à sable, D-001). Inventaire partiel par lecture de fichiers, recherche
initiale, quatre documents. Aucun code.

## Session 2 — 2026-11-15
- D-001 résolu par l'administrateur ; Bash, Git, réseau vérifiés. GPU, Podman et systemd
  inaccessibles depuis le bac à sable (D-002 à D-004).
- llama.cpp b12418 précompilé téléchargé ; trois modèles téléchargés, empreintes conformes.
- Noyau `fygo/` écrit (12 modules), 24 tests verts, zéro dépendance.
- Exécutions réelles sur CPU : question (39,7 t/s), mémoire sémantique, évaluation
  gpt-oss-20b (14/14), mission multi-agents n°1 réussie, veille GitHub, interface (API),
  sauvegarde.
- Mesures llama-bench CPU pour les trois modèles (BENCHMARKS.md).
- Evolution exercée en réel : expérience `discovery-score` mesurée « eligible »,
  promotion refusée faute d'accord humain — en attente du propriétaire.
- Défauts trouvés et corrigés en route : processus llama-server orphelin (→ `execve`),
  identité Git absente des clones d'expérience, serveur sans clé d'API.
- Documentation complète rédigée ; unités systemd et scripts GPU préparés, non testés.

## Session 2, suite — 2026-11-15
- Suite `evals/hard.json` (19 tâches) ; les deux modèles évalués sur CPU : 18/19 chacun.
- Cause de l'échec commun identifiée (raisonnement tronqué, réponse vide) et traitée.
- Commandes `doctor`, `report`, `autotune` ; profil `auto` et plan de calcul mesuré,
  utilisé par le serveur et par le routeur. 30 tests.
- Restauration répétée à partir d'une sauvegarde.
- Build ROCm téléchargé ; bibliothèques ROCm absentes du système (D-005).
- GPU confirmé par l'administrateur hors bac à sable ; toujours invisible depuis le bac à
  sable, donc aucune mesure Vulkan par l'agent.
