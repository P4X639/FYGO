# FYGO OS

Plateforme locale d'intelligence autonome : un noyau Python sans dépendance qui route des
modèles locaux d'après des mesures, fait travailler des agents spécialisés sous
permissions, capitalise en mémoire et n'accepte ses propres modifications qu'après mesure
et accord humain. Projet confidentiel, strictement local.

Version 0.5.0 — état détaillé dans [HANDOVER.md](HANDOVER.md).

## Démarrage

Prérequis : Python ≥ 3.11 (aucun paquet à installer), llama.cpp précompilé dans
`~/upstream`, modèles GGUF dans `~/models` (voir [docs/INSTALLATIONS.md](docs/INSTALLATIONS.md)).

```bash
cd ~/workspace/fygo-os
python3 -m unittest discover -s tests -t .      # 33 tests, sans modèle
python3 -m fygo doctor                          # diagnostic de l'environnement
python3 -m fygo status                          # état, modèles, points d'accès

# Services permanents (terminal normal, hors bac à sable Claude Code) :
scripts/gpu-check.sh                            # une fois : mesure et choisit CPU/Vulkan/ROCm par modèle
scripts/install-services.sh                     # llama-server + interface
# ou, à la main, dans deux terminaux :
python3 -m fygo serve-llm                       # profil auto ; FYGO_PROFILE=cpu|gpu pour forcer
python3 -m fygo ui                              # http://127.0.0.1:8090 (missions), /dashboard (architecture),
                                                 # /dashboard/decouvrir (présentation, guide, FAQ — point de départ)
python3 -m fygo release-check                   # critères de fin de la V0.1 (docs/V0.1.md)

# Là où un service ne survit pas d'une commande à l'autre (bac à sable) :
scripts/with-llm.sh python3 -m fygo ask "Bonjour"
```

## Utiliser FYGO depuis un autre outil

Tout client compatible OpenAI peut passer par le routeur :

    URL de base : http://127.0.0.1:8090/v1      clé : contenu de var/llm-api-key
    modèles     : fygo-auto (meilleure qualité mesurée) · fygo-fast (moindre coût à qualité proche)
                  ou un nom du registre (gpt-oss-20b, qwen3.6-35b-a3b, gpt-oss-120b)

### Client MCP (Claude Code, IDE…)

```json
{"mcpServers": {"fygo": {"command": "python3", "args": ["-m", "fygo", "mcp"], "cwd": "/home/compte-dev/workspace/fygo-os"}}}
```
Le serveur ne parle que sur stdin/stdout. Hors du bac à sable de Claude Code, il joint
les services locaux ; dedans, seuls l'état et la mémoire plein texte répondent.

## Commandes

| Commande | Rôle |
|---|---|
| `fygo status` | mémoire, VRAM, modèles disponibles, scores mesurés |
| `fygo serve-llm [--profile cpu\|gpu]` | llama-server en mode routeur (modèles à la demande) |
| `fygo autotune [MODELE…]` | mesure CPU / Vulkan / ROCm par modèle et écrit le plan de calcul appliqué ensuite automatiquement |
| `fygo bench MODELE [--ngl N]` | mesure llama-bench isolée, enregistrée en base |
| `fygo eval MODELE [--suite core\|hard\|agentic] [--repeat N] [--split reglage\|controle] [--only a1,b3]` | évalue (questions ou 23 tâches d'agent à tests cachés), alimente le routeur |
| `fygo ask "…" [--prefer speed] [--check]` | question routée, validation croisée facultative |
| `fygo mission "…"` | mission multi-agents (plan → étapes → revue → leçon) |
| `fygo memory add\|search "…"` | mémoire persistante hybride |
| `fygo discover "…" [--models]` | veille GitHub / Hugging Face |
| `fygo evolve propose\|develop\|sync\|measure\|promote\|rollback\|list` | expérimentation contrôlée (`--metric "python3 evals/metric.py MODELE"` pour une métrique agentique) |
| `fygo mission "…" --repo CHEMIN` | mission sur un clone d'un dépôt Git : tests comme critère d'arrêt, correctif en sortie |
| `fygo mission --resume N` | reprend une mission interrompue ou en échec |
| `fygo ingest FICHIER…` | verse des documents (texte, PDF, DOCX, XLSX, PPTX) dans la mémoire, source citée |
| `fygo mcp` | serveur MCP sur stdio : état, mémoire, question routée, missions |
| `scripts/searxng.sh start\|stop\|status` | recherche web locale (service `fygo-search`, 127.0.0.1:8888) |
| `scripts/eval-all.sh ETIQUETTE N MODELE…` | passes agentiques en série ; détachable avec `systemd-run --user` |
| `fygo report` | auto-diagnostic à partir du journal (échecs, refus, modèles non évalués) |
| `fygo doctor` | vérifie moteur, modèles, GPU, isolation, Podman, services |
| `fygo ui` | interface de supervision locale + passerelle OpenAI (`/v1/chat/completions`) |
| `fygo backup` | sauvegarde de la base et de la configuration |
| `fygo data profile\|groupby\|report\|verify FICHIER` | EXPÉRIMENTAL (branche `donnees`) : analyse de CSV / JSON / XLSX sous les racines autorisées, résultats vérifiables (docs/DONNEES.md) |

(`fygo` = `python3 -m fygo`, depuis la racine du dépôt.)

## Ce qui est opérationnel, expérimental, envisagé

| Capacité | Statut | Preuve |
|---|---|---|
| Inférence GPU Vulkan en service (routeur, 3 modèles + embeddings) | opérationnel | mesuré, docs/BENCHMARKS.md |
| Sélection automatique CPU / Vulkan par modèle (`autotune`, profil `auto`) | opérationnel | exécution réelle, 4 modèles |
| ROCm | mesuré par conteneur, non retenu (pas de gain) | BENCHMARKS.md, ADR-014 |
| Routage par mesures, escalade, validation croisée | opérationnel | tests + exécution réelle |
| Agents avec outils, missions multi-agents, relecture indépendante sur preuves | opérationnel | missions n°1 et n°3 |
| Isolation du code des agents (bwrap, sans réseau) | opérationnel | exécution réelle |
| Mémoire persistante hybride FTS5 + vecteurs | opérationnel | tests + exécution réelle |
| Guardian : permissions, confinement, audit | opérationnel | tests |
| Assistant d'analyse de données (`fygo data`) | expérimental (branche `donnees`, non fusionné) | 57 tests + démonstration recoupée par awk / SQLite, docs/DONNEES.md |
| Évaluation : suites `core`, `hard`, `agentic` (tests cachés) | opérationnel ; agentique encore petite | BENCHMARKS.md |
| Evolution : propose / mesure / promotion sur accord humain / retour arrière | opérationnel jusqu'à la mesure ; promotion réelle jamais faite | tests + expérience `discovery-score` |
| Services systemd utilisateur | opérationnel ; relance au redémarrage non vérifiée | `fygo doctor` |
| Interface de supervision | API opérationnelle ; rendu navigateur non vérifié | curl |
| Passerelle compatible OpenAI (`fygo-auto`, `fygo-fast`) | opérationnel hors diffusion progressive | exécution réelle |
| Auto-diagnostic (`report`), diagnostic d'environnement (`doctor`) | opérationnel | exécution réelle |
| Sauvegarde et restauration | opérationnel (restauration répétée une fois) | docs/ROLLBACK.md |
| Podman rootless | validé (conteneurs sans réseau) ; aucun composant FYGO n'en dépend encore | exécution réelle |
| Veille open source | expérimental (classement heuristique grossier) | 2 requêtes réelles |
| Observatoire IA (V0.13 : GitHub émergents, évolutions des IA, classements, tarifs) | expérimental, branche `v013-observatoire`, non planifié | 2 collectes réelles (21/11), 22 tests ciblés |
| Gestionnaire de ressources GPU (`fygo resources`, `/api/ressources`) | expérimental (branche `v012-gpu`), lecture seule, propositions jamais exécutées | inventaire réel testé ; stratégies comparées par simulation, docs/V012-RESSOURCES.md |
| Recherche web (SearXNG), RAG documentaire, modèles distants, MCP, cluster | envisagé | docs/ROADMAP.md |

## Documentation

Pour commencer : la page « Découvrir FYGO » (http://127.0.0.1:8090/dashboard/decouvrir), docs/GUIDE.md et docs/FAQ.md.
Racine : `HANDOVER.md` (reprise), `CLAUDE.md` / `AGENTS.md` (règles pour agents).
`docs/` : VISION, ARCHITECTURE, RESEARCH, DECISIONS, SECURITY, LICENSES, BENCHMARKS,
PACKAGES, SYSTEM_CHANGES, ROADMAP, PROGRESS, NEXT_STEPS, ROLLBACK, CHANGELOG, COMMANDS.log.
