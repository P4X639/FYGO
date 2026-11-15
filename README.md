# FYGO OS

Plateforme locale d'intelligence autonome : un noyau Python sans dépendance qui route des
modèles locaux d'après des mesures, fait travailler des agents spécialisés sous
permissions, capitalise en mémoire et n'accepte ses propres modifications qu'après mesure
et accord humain. Projet confidentiel, strictement local.

Version 0.1.0 — état détaillé dans [HANDOVER.md](HANDOVER.md).

## Démarrage

Prérequis : Python ≥ 3.11 (aucun paquet à installer), llama.cpp précompilé dans
`~/upstream`, modèles GGUF dans `~/models` (voir [docs/PACKAGES.md](docs/PACKAGES.md)).

```bash
cd ~/workspace/fygo-os
python3 -m unittest discover -s tests -t .      # 26 tests, sans modèle
python3 -m fygo doctor                          # diagnostic de l'environnement
python3 -m fygo status                          # état, modèles, points d'accès

# Services permanents (terminal normal, hors bac à sable Claude Code) :
scripts/install-services.sh                     # llama-server GPU + interface
# ou, à la main, dans deux terminaux :
FYGO_PROFILE=gpu python3 -m fygo serve-llm      # ou FYGO_PROFILE=cpu
python3 -m fygo ui                              # http://127.0.0.1:8090

# Là où un service ne survit pas d'une commande à l'autre (bac à sable) :
scripts/with-llm.sh python3 -m fygo ask "Bonjour"
```

## Commandes

| Commande | Rôle |
|---|---|
| `fygo status` | mémoire, VRAM, modèles disponibles, scores mesurés |
| `fygo serve-llm [--profile cpu\|gpu]` | llama-server en mode routeur (modèles à la demande) |
| `fygo bench MODELE [--ngl N]` | mesure llama-bench, enregistrée en base |
| `fygo eval MODELE [--suite core\|hard]` | évalue sur `evals/*.json`, alimente le routeur |
| `fygo ask "…" [--prefer speed] [--check]` | question routée, validation croisée facultative |
| `fygo mission "…"` | mission multi-agents (plan → étapes → revue → leçon) |
| `fygo memory add\|search "…"` | mémoire persistante hybride |
| `fygo discover "…" [--models]` | veille GitHub / Hugging Face |
| `fygo evolve propose\|measure\|promote\|rollback\|list` | expérimentation contrôlée |
| `fygo report` | auto-diagnostic à partir du journal (échecs, refus, modèles non évalués) |
| `fygo doctor` | vérifie moteur, modèles, GPU, isolation, Podman, services |
| `fygo ui` | interface de supervision locale |
| `fygo backup` | sauvegarde de la base et de la configuration |

(`fygo` = `python3 -m fygo`, depuis la racine du dépôt.)

## Ce qui est opérationnel, expérimental, envisagé

| Capacité | Statut | Preuve |
|---|---|---|
| Inférence locale CPU (llama-server routeur, 2 modèles + embeddings) | opérationnel | mesuré, docs/BENCHMARKS.md |
| Routage par mesures, escalade, validation croisée | opérationnel | tests + exécution réelle |
| Agents avec outils, missions multi-agents | opérationnel (1 mission réelle réussie) | mission n°1 |
| Mémoire persistante hybride FTS5 + vecteurs | opérationnel | tests + exécution réelle |
| Guardian : permissions, confinement, audit | opérationnel | tests |
| Exécution isolée du code des agents (bwrap) | **non testé** hors bac à sable | voir SECURITY |
| Evolution : propose / mesure / promotion sur accord humain / retour arrière | opérationnel | tests + expérience `discovery-score` |
| Interface de supervision | opérationnel (API vérifiée ; rendu navigateur non vérifié) | test + curl |
| Sauvegarde | opérationnel ; restauration décrite, non répétée | docs/ROLLBACK.md |
| Veille open source | expérimental (classement heuristique grossier) | 2 requêtes réelles |
| Inférence GPU (Vulkan / ROCm) | **non testé** : GPU invisible depuis le bac à sable | docs/SYSTEM_CHANGES.md D-002 |
| Services systemd utilisateur | préparé, **non testé** | deploy/ |
| Conteneurs Podman | **non testé** (inutilisable depuis le bac à sable) | D-003 |
| Modèles distants, cluster, RAG documentaire, navigation web | envisagé | docs/ROADMAP.md |

## Documentation

Racine : `HANDOVER.md` (reprise), `CLAUDE.md` / `AGENTS.md` (règles pour agents).
`docs/` : VISION, ARCHITECTURE, RESEARCH, DECISIONS, SECURITY, LICENSES, BENCHMARKS,
PACKAGES, SYSTEM_CHANGES, ROADMAP, PROGRESS, NEXT_STEPS, ROLLBACK, CHANGELOG, COMMANDS.log.
