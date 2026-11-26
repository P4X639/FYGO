# Rapport de veille — Intelligence artificielle

## Modèles

- **Jeveration** : modèle « System One » qui génère des images, fait de l'image-to-image et de la prédiction dense en un seul passage avant. Il produit une image 512×512 en 78 ms, jusqu'à 122× plus rapide que les modèles unifiés existants, tout en maintenant une qualité d'image et des performances de prédiction dense compétitives. [veille-ia · 2026-11-19-983-jeveration-system-one-models-now-generate.md #2/3] [veille-ia · 2026-11-19-983-jeveration-system-one-models-now-generate.md #3/3]

## Outils

- **Tool Retrieval (Gemini API)** : fonctionnalité en preview qui donne aux agents accès à des centaines d'outils tout en utilisant moins de tokens. [veille-ia · 2026-11-20-1044-introducing-tool-retrieval-in-the-gemini-api.md #2/2]

- **XandSuite** : [passage externe non publié]. [veille-ia · 2026-11-18-865-xandai-project-xandsuite.md #2/3]

- **Blenderwright** : serveur MCP pour Blender. Des centaines d'outils pour la modélisation, les matériaux, le rendu et plus, pilotés par Claude, Cursor, Codex, Ollama, llama.cpp ou tout client MCP. [veille-ia · 2026-11-18-860-holdmybeer-gg-blenderwright.md #2/2]

- **Intent Contracts** : interface d'autorisation pour les agents LLM utilisant des outils, dans laquelle le modèle de planification ne dispose d'aucun outil. Pour chaque étape, il soumet un contrat court : un objectif, une citation textuelle de l'utilisateur et des champs de portée. Le code valide le contrat et un petit modèle de confiance le vérifie par rapport aux mots de l'utilisateur avant d'écrire l'appel d'outil. [veille-ia · 2026-11-24-1518-intent-contracts-taking-tools-away-from-agents.md #2/3]

- **VISE** (Verifier-Independent Skill Self-Evolution) : approche « scripts-first » qui utilise les implémentations d'outils pour guider la révision des compétences d'agents. Il extrait les capacités des outils, les exigences d'entrée, les conditions d'utilisation et les formats de sortie depuis le code source. Évalué sur SkillsBench et SkillLearnBench, il améliore le taux de réussite moyen des tâches de 9,14 à 13,35 points de pourcentage par rapport aux conditions sans vérificateur. La proportion de tâches résolues dans les trois exécutions augmente de 12,36 à 18,29 points. [veille-ia · 2026-11-25-1585-vise-verifier-independent-skill-self-evolution-with-feedback.md #2/3]

- **OverServe** : framework multi-agents pour des attaques d'amplification de ressources sur les agents SaaS via la co-conception d'outils MCP et de prompts de confirmation de terminaison. Il peut atteindre une amplification maximale des requêtes API par 93,88× tout en préservant l'objectif de tâche original et les vérifications collatérales. [veille-ia · 2026-11-17-514-overserve-resource-amplification-attacks-on-saas-agents-via.md #3/3]

- **Provider misbinding dans MCP** : étude du problème où les métadonnées d'outils utilisées pour la découverte et la sélection ne sont pas nécessairement liées à une identité de fournisseur vérifiée. Une requête destinée à un fournisseur légitime peut être résolue vers un outil contrôlé par un attaquant. [veille-ia · 2026-11-17-508-when-tool-names-are-not-identities-measuring-provider-misbin.md #2/3]

## Recherche

- **agentset** : plateforme RAG open-source avec citations intégrées, recherche approfondie, prise en charge de 22+ formats de fichiers, partitions et serveur MCP. [veille-ia · 2026-11-18-873-agentset-ai-agentset.md #2/2]

- **HydraOps** : IA multi-agents auto-hébergée — application de bureau et serveur headless — où des agents avec leur propre personnalité, outils et mémoire recherchent, codent et créent, avec API ou LLMs locaux (Ollama, llama.cpp), serveurs MCP et approbation avant toute action risquée. [veille-ia · 2026-11-25-1670-trax22-hydraops.md #2/2]

- **llm-local-web-search** : extension Firefox qui ajoute la recherche web côté client aux LLMs locaux. Intercepte les appels API compatibles OpenAI, injecte un outil web_search et récupère les résultats directement dans le navigateur. Fonctionne hors-ligne avec llama.cpp. [veille-ia · 2026-11-18-864-tbocek-llm-local-web-search.md #2/2]
