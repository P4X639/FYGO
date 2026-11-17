# Discovery — évaluation des composants open source pour la V0.2

Relevé du 2026-11-16 (API publique GitHub : licence, étoiles, dernier dépôt de code). La colonne
« Statut » dit ce qui a réellement été fait ici : **intégré** (utilisé par FYGO OS, vérifié en
réel), **essayé** (installé et mesuré en environnement isolé), **étudié** (documentation et
dépôt lus, rien d'installé). Rien de ce qui est « étudié » n'a été vérifié sur cette machine.

Règle de sélection (directive V1.4) : pas d'installation massive. Le noyau reste sans
dépendance ; un composant tiers n'entre que s'il apporte une capacité que le noyau n'a pas,
qu'il tourne sans CUDA, sans privilège et sans service payant.

| Composant | Licence | Étoiles | Statut | Compatibilité Strix Halo / Linux | Décision |
|---|---|---|---|---|---|
| llama.cpp (b12418) | MIT | 135 k | intégré | Vulkan mesuré (55 à 76 t/s), ROCm mesuré | moteur d'inférence, de reclassement et d'embedding |
| SearXNG | AGPL-3.0 | 40 k | intégré | conteneur Podman sans privilège | recherche web locale (service séparé, non modifié) |
| MCP (SDK Python, serveurs de référence `time` et `git`) | MIT | 25 k | intégré | Python pur | client et serveur MCP écrits dans le noyau ; SDK pour la vérification d'interopérabilité |
| Agent Skills (format SKILL.md) | spécification ouverte | 196 k (dépôt d'exemples, licence non déclarée par l'API) | intégré (format seulement) | sans objet | format des dix skills ; aucun skill tiers repris |
| Docling | MIT | 71 k | essayé (session 4) | CPU ; modèles de mise en page lourds | réservé aux PDF à tableaux ; pypdf par défaut |
| PEFT (+ PyTorch CPU, Transformers) | Apache-2.0 | 22 k | essayé (entraînement réel, voir BENCHMARKS) | CPU seulement ici ; pas de roue PyTorch ROCm validée pour ce GPU | chaîne d'adaptation LoRA hors noyau (`~/upstream/venv-lora`) |
| sqlite-vec | Apache-2.0 | 8 k | essayé | extension C, CPU | 9 fois plus rapide que le balayage Python, mais le reclassement domine : optionnel au-delà d'environ 50 000 extraits |
| Lemonade | Apache-2.0 | 6 k | étudié | conçu pour Ryzen AI ; sous Linux, s'appuie sur llama.cpp Vulkan / ROCm | n'apporte rien de plus que llama-server ici ; à revoir si le NPU est pris en charge sous Linux |
| Unsloth | Apache-2.0 | 80 k | étudié | **dépend de CUDA** (bitsandbytes, xformers) ; prise en charge AMD annoncée, non vérifiée | écarté pour l'instant ; ne pas présumer |
| QLoRA (bitsandbytes 4 bits) | MIT | — | étudié | quantification 4 bits liée à CUDA | écarté ; LoRA en pleine précision sur petit modèle à la place |
| LiteLLM | MIT + dossier « enterprise » sous autre licence | 63 k | étudié | Python pur | non retenu : le routeur et le gestionnaire de budgets du noyau couvrent le besoin sans dépendance ; candidat si de vrais fournisseurs sont branchés |
| LangGraph | MIT | 45 k | étudié | Python pur | non retenu : l'orchestrateur (plan, parallèle, délibération, reprise) tient en 500 lignes ; à réévaluer pour des graphes à états durables |
| LlamaIndex | MIT | 53 k | étudié | Python pur | non retenu (RAG écrit dans le noyau, mesuré) |
| Haystack | Apache-2.0 | 27 k | étudié | Python pur | non retenu, même raison |
| Qdrant | Apache-2.0 | 36 k | étudié | binaire Rust, service à part | inutile à cette échelle (6 273 extraits) ; cible si plus d'un million de vecteurs |
| ChromaDB | Apache-2.0 | 30 k | étudié | Python / Rust | non retenu : SQLite suffit et reste un seul fichier sauvegardé |
| LightRAG | MIT | 41 k | étudié | Python ; nombreux appels de modèle à l'indexation | voir « GraphRAG » ci-dessous |
| GraphRAG (Microsoft) | MIT | 37 k | étudié | Python ; indexation très coûteuse en appels de modèle | voir ci-dessous |
| Mem0 | Apache-2.0 | 69 k | étudié | Python ; suppose un magasin vectoriel externe | non retenu : mémoire hybride du noyau |
| DSPy | MIT | 39 k | étudié | Python pur | intéressant pour optimiser les consignes des rôles à partir des suites d'évaluation ; reporté (ROADMAP) |
| Promptfoo | MIT | 27 k | étudié | Node.js (absent de la machine) | non retenu : suites d'évaluation du noyau |
| Langfuse | MIT hors dossier « ee » | 38 k | étudié | pile de conteneurs (Postgres, ClickHouse…) | disproportionné ; le journal d'événements et le dashboard couvrent l'observabilité |
| Open WebUI (v0.13.3) | licence propre (clause de marque) | 159 k | essayé (prototype validé en réel le 17/11, arrêté ensuite) | conteneur Podman sans privilège, 0,35 à 0,4 Go de RAM | retenu comme interface de chat, RAG interne désactivé, derrière `chat/adapter.py` ; mise en service : décision du propriétaire (docs/CHAT.md) |
| LibreChat | MIT | 47 k | étudié | cinq à six conteneurs (MongoDB, Meilisearch, pgvector…) | écarté : pile lourde, son RAG ferait doublon |
| AnythingLLM | MIT | 68 k | étudié | un conteneur | écarté : plateforme RAG à part entière |
| OpenHands | MIT | — (dépôt déplacé) | étudié | conteneurs Docker, privilèges à vérifier | non retenu : exige un démon de conteneurs que Podman sans privilège ne remplace pas à coup sûr |
| n8n | licence « Sustainable Use » (non libre) | 211 k | étudié | Node.js | écarté : licence restrictive, Node absent |

## GraphRAG : faut-il l'intégrer ?

Étudié, **non intégré**. Raisons, dans l'ordre :

1. Le gain attendu de GraphRAG et de LightRAG porte sur les questions « globales » (thèmes d'un
   corpus entier) ; les questions du corpus de démonstration sont locales, et la recherche hybride
   avec reclassement y atteint déjà 0,96 de rappel au premier rang (docs/BENCHMARKS.md).
2. L'indexation extrait entités et relations par appels de modèle sur chaque extrait : pour les
   6 273 extraits actuels, de l'ordre de plusieurs heures de GPU avec les modèles locaux — contraire
   à la consigne de ne pas monopoliser la nuit.
3. La qualité du graphe dépend d'une extraction structurée fiable, point faible mesuré des modèles
   locaux sur les tâches longues.

Ce qui trancherait : un jeu de 20 questions globales sur une base, comparé avec et sans graphe
(LightRAG en environnement isolé, modèle local). Inscrit dans docs/ROADMAP.md.

## Nouveautés repérées par la veille

Voir `var/reports/veille-AAAA-MM-JJ.md` (minuterie quotidienne `fygo-watch`).
