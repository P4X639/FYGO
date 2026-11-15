# ROADMAP

Statuts : ✅ fait et vérifié · 🧪 fait, non testé · ⏳ à faire.

## Jalon 0 — Socle (session 2, 2026-11-15)
✅ Noyau, routeur mesuré, agents, mémoire, Guardian, Evolution, interface, tests, sauvegarde.
✅ Inférence et mesures CPU. 🧪 Unités systemd, profil GPU, isolation bwrap.

## Jalon 1 — GPU et services permanents
⏳ Valider Vulkan sur le GPU, mesurer contexte court et long ; comparer ROCm 10.0.
⏳ Services systemd en place ; les deux modèles disponibles → relecture réellement
indépendante et escalade utile.
⏳ Essayer un modèle ~120B (≈ 80 Go) et un grand contexte ; régler `models_max` et la
marge mémoire du routeur.

## Jalon 2 — Mesure digne de ce nom
⏳ Suite d'évaluation plus dure et plus large (50+ tâches, dont tâches d'agent complètes
avec outils), séparée en jeu de réglage et jeu de contrôle.
⏳ Métrique d'Evolution = score de cette suite ; comparaison de variantes d'invites et
de plans.

## Jalon 3 — Agents plus capables
⏳ Recherche web (SearXNG en conteneur Podman rootless) ; lecture de documents (Docling).
⏳ Agent développeur travaillant sur un dépôt Git cloné, avec tests comme critère d'arrêt.
⏳ Reprise de mission interrompue ; exécution parallèle d'étapes indépendantes.
⏳ Serveur MCP exposant mémoire et missions à Claude Code, Codex et autres agents.

## Jalon 4 — Mémoire et connaissance
⏳ Ingestion de documents, découpage, citations ; consolidation périodique des leçons.
⏳ Index vectoriel (sqlite-vec ou Qdrant) si le balayage dépasse 100 ms.

## Jalon 5 — Auto-amélioration encadrée
⏳ Agent qui lit le journal, repère les échecs récurrents, propose une expérience
Evolution et la mesure — la promotion restant humaine.
⏳ Veille planifiée : nouveaux modèles et versions de llama.cpp mesurés automatiquement
dans un clone, rapport au propriétaire.

## Jalon 6 — Cluster
⏳ Plusieurs machines comme points d'accès ; routage tenant compte de la charge et de la
latence ; `ggml-rpc-server` de llama.cpp à évaluer pour répartir un grand modèle.
