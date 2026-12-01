# Architecture : vue d'ensemble

Vue d'ensemble de la version 0.23, au 01/12/2026. Le détail d'origine est dans [docs/ARCHITECTURE.md](../ARCHITECTURE.md) : il décrit la
V0.7 et n'est **pas entièrement à jour** (constat de l'audit M8). L'état réel des services est dans [ETAT.md](../../ETAT.md).

```mermaid
flowchart LR
  U[Utilisateur] --> OW[Open WebUI]
  U --> P[Portail et tableau de bord]
  OW --> A[Adaptateur FYGO]
  A --> N[Noyau FYGO]
  P --> N
  A --> L[llama.cpp : modèles locaux]
  N --> L
  N --> S[(SQLite)]
  N --> W[SearXNG : recherche web]
  N --> G[Guardian : droits et isolement]
```

| Élément | Rôle | Technologie |
|---|---|---|
| Noyau `fygo/` | routage, agents, RAG, Guardian, missions, évolution, portail | Python, bibliothèque standard |
| Adaptateur `chat/` | relie Open WebUI au RAG, aux outils et aux missions | Python |
| Inférence | modèles locaux, chargés à la demande | llama.cpp avec Vulkan ; gpt-oss, Qwen3 |
| RAG | recherche lexicale et vectorielle, reclassement, citations | SQLite, Qwen3-Embedding, Qwen3-Reranker |
| Interface | conversation | Open WebUI, dans un conteneur Podman |
| Recherche web | à la demande | SearXNG local |
| Isolement | exécution du code des agents | bubblewrap |
| Exploitation | services, minuteurs, sauvegardes et retour arrière | systemd utilisateur, Git |

Les services écoutent sur `127.0.0.1`. Les fournisseurs distants sont **simulés**.

## Choix techniques

Les [décisions (ADR)](../DECISIONS.md) donnent le contexte et les raisons de chaque choix.

| Choix | Raison | ADR |
|---|---|---|
| RAG hybride dans SQLite | pas de second serveur, citations vérifiables | 044 |
| Open WebUI derrière un adaptateur | interface existante, sans second RAG | 052 |
| Actions du chat gérées par FYGO | garder les contrôles et les confirmations de FYGO | 055 |
| Combinaison complète des corrections du RAG | les corrections P1 et P2 seules ne suffisaient pas | 068 et 071 |
| Intention enregistrée avant chaque action d'une mission | reprendre après une panne avec des garde-fous | 069 et 074 |
| Refus de démarrer sans clé utilisable | une erreur de configuration ne doit pas ouvrir l'accès | 084 |
