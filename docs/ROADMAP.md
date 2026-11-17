# ROADMAP

Statuts : ✅ fait et vérifié en réel · 🧪 fait, couvert par des tests seulement · ⏳ à faire.
Mise à jour : 2026-11-16 (session 4, directive V1.3 : périmètre et critères de la V0.1 dans docs/V0.1.md).

## Jalon 0 — Socle
✅ Noyau sans dépendance, routeur mesuré, agents, mémoire, Guardian, Evolution, interface, tests, sauvegarde.

## Jalon 1 — GPU et services permanents
✅ Vulkan validé et mesuré (contexte court et long), ROCm 10.0 comparé.
✅ Services systemd utilisateur (inférence, interface, recherche) ; relecture indépendante.
✅ Modèle de 120 milliards de paramètres en service ; `models_max = 2` (ADR-032).
⏳ Lancement automatique après redémarrage de la machine : jamais observé.

## Jalon 2 — Mesure digne de ce nom
✅ Suite agentique à 23 tâches (réglage / contrôle), répétitions ; elle plafonne vers 90 %.
✅ Suite agentique longue (7 tâches multi-fichiers, ADR-034), trois passes faites.
✅ Métrique d'Evolution = score de la suite (`evals/metric.py`). ⏳ Première expérience jugée ainsi.
⏳ 50 tâches et plus ; tâches de recherche web ; trois répétitions.

## Jalon 3 — Agents plus capables
✅ Recherche web (SearXNG local), filtre des données sortantes (ADR-033), extraction trafilatura (ADR-035).
✅ Serveur MCP, vérifié avec le client officiel.
✅ Missions : routage par difficulté, reprise après refus, repli de modèle, espace de travail par mission.
✅ Agent développeur sur un dépôt Git cloné, tests comme critère d'arrêt (ADR-038, mission n°9).
🧪 Reprise d'une mission interrompue (`--resume`). ⏳ Étapes indépendantes en parallèle.

## Jalon 4 — Mémoire et connaissance
✅ Ingestion de documents (PDF, XLSX, PPTX, texte), découpage, source citée (ADR-036). 🧪 DOCX.
✅ PDF à tableaux par Docling (`--quality`, ADR-040). ⏳ PDF numérisés ; consolidation périodique des leçons.
⏳ Index vectoriel (sqlite-vec) si le balayage dépasse 100 ms.

## Jalon 5 — Auto-amélioration encadrée
✅ Veille planifiée quotidienne et sauvegarde quotidienne avec rotation (ADR-037).
✅ Une expérience Evolution peut être développée par une mission (`evolve develop`, ADR-039, mission n°10).
⏳ Agent qui lit le journal, repère les échecs récurrents et propose lui-même l'expérience — la promotion restant humaine.
⏳ Nouvelle version de llama.cpp ou nouveau modèle mesurés automatiquement à l'écart, rapport au propriétaire.

## Jalon 6 — Cluster
⏳ Plusieurs machines comme points d'accès ; routage selon charge et latence ; `ggml-rpc-server` à évaluer.

## Dashboard architectural (directives V1.2 et V1.3)
✅ Page `/dashboard` alimentée par les données réelles : carte des modules et de leurs dépendances, composants, versions et licences, services, agents, modèles, ressources, performances et jetons, décisions, incidents, expériences, maturité, feuille de route (ADR-043).
⏳ Courbes dans le temps des ressources (aucun historique n'est encore enregistré) ; regard d'un humain sur la page.

## Après la V0.1 — optimisations reportées (directive V1.3)
⏳ Taux de réussite sur tâches longues (21 à 50 %) : passes à 4 essais et plus par tâche, puis une correction à la fois.
⏳ Tests écrits par l'agent qui ne couvrent pas toute la demande ; recoupement web circulaire (missions n°9 et n°11).
⏳ Reprise réelle d'une mission interrompue ; second essai de la passerelle en diffusion progressive.
⏳ Décodage spéculatif ; Qwen3.6 en Q6 ou Q8 ; `parallel = 2` à contexte doublé.
⏳ Promotion des expériences `discovery-score` et `tools-by-role` : décision du propriétaire.
⏳ Erreur du serveur « peg-native format » sur gpt-oss-20b (3 essais sur 14 le 16/11) : à rattraper dans la boucle d'agent.

## V0.2 (directive V1.4) — état au 2026-11-16
✅ RAG multi-bases mesuré, skills, pipelines, client et serveur MCP, agents dynamiques, modes hybrides, budgets, registre LoRA, dashboard enrichi (docs/V0.2.md).
⏳ Fournisseurs distants réels : aucun (simulés) — décision et clés du propriétaire, budget à fixer.
⏳ Métrique RAG au niveau de l'extrait ; jeu de questions « globales » pour trancher GraphRAG / LightRAG (docs/DISCOVERY.md).
⏳ Anonymisation des noms propres (reconnaissance d'entités locale).
⏳ Qualité des livrables des missions multi-agents : le relecteur rejette encore souvent le rapport (missions n°12 et 13).
⏳ Délibération (`panel`) : mesurer son apport sur une suite, pas sur des exemples.
⏳ LoRA sur GPU : PyTorch ROCm (TheRock, gfx1151) en conteneur, à essayer ; servir un adaptateur par llama-server (`--lora`).
⏳ DSPy pour optimiser les consignes des rôles à partir des suites d'évaluation.
⏳ Températures, swap et historique des ressources dans le dashboard.
⏳ `models_max = 4` : effet sur la RAM système à mesurer sous charge.

## V0.3 — FYGO Creative (directive complémentaire, priorité secondaire)
✅ Étude, catalogue, matrice AMD, architecture (docs/CREATIVE.md) ; module `fygo/creative.py`, risque Guardian `media`, rôle créateur ; texte → image réel ; texte → vidéo réel (qualité limitée) ; dashboard.
⏳ Arbitre de mémoire GPU entre LLM, RAG et multimédia ; image → image, retouche, agrandissement, LoRA d'image, image → vidéo.
⏳ ComfyUI en service séparé (PyTorch ROCm en conteneur) pour les workflows complexes et la vidéo de qualité ; pipelines `exec = "media"` ; outil MCP.

## Interface conversationnelle RAG (directive complémentaire du 2026-11-17, priorité secondaire)
✅ Comparaison Open WebUI / LibreChat / alternatives, recommandation, architecture (docs/CHAT.md, ADR-052).
✅ Prototype isolé : Open WebUI en conteneur sans privilège (127.0.0.1:8092) + adaptateur `chat/adapter.py` (127.0.0.1:8091) branché sur le RAG existant, sans réindexation ; validation réelle sur les quatre bases.
⏳ Mise en service permanente : **décision du propriétaire** (création de son compte, activation des deux services).
⏳ Ensuite : sélection des bases par cases à cocher (fonction « filtre » d'Open WebUI), ajout de documents depuis l'interface sous validation, accès aux agents FYGO, à la recherche web et à FYGO Creative par le serveur MCP de FYGO.
