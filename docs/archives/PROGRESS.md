<!-- statut: historique ; remplacé par ETAT.md (D3) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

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

## Session 2, autonomie renforcée V1.1 — 2026-11-15
- GPU Vulkan validé et mesuré ; ROCm mesuré par conteneur (non retenu) ; base CPU corrigée.
- Services utilisateur installés ; `doctor` entièrement vert ; isolation bwrap et Podman validés.
- Relecture indépendante sur preuves (défaut révélé par la mission n°2).
- gpt-oss-120b ajouté (10/10 en agentique) ; Qwen3.8-27B mesuré puis écarté.
- Suite agentique à tests cachés : première évaluation qui départage les modèles ; elle a
  aussi révélé trois défauts du système (imports, développeur muet, appel d'outil mal formé).
- Limite réelle identifiée : la RAM système, pas la VRAM ; plafond de trois modèles.
- Passerelle compatible OpenAI devant le routeur. Version 0.3.0, 33 tests.

## 2026-11-19 soir — prototype d'analyse de données (branche `donnees`, clone isolé)
- `fygo/dataset.py` + `fygo data profile|groupby|report|verify` : CSV / JSON / JSON Lines / XLSX en bibliothèque standard,
  profil, anomalies, group-by, filtres déclaratifs, provenance SHA-256 et recalcul, rapport Markdown / JSON / SVG.
- 57 tests (suite complète 378, OK) ; démonstration sur deux jeux publics locaux, chiffres recoupés par awk et SQLite.
- Non fusionné, non branché au chat : docs/DONNEES.md.
