# ARCHITECTURE — FYGO OS (état du 2026-11-17, après la mission V0.7)

Cette page décrit le code tel qu'il est. La vue vivante, lue sur le système à chaque chargement, est la page
http://127.0.0.1:8090/dashboard : graphe des modules (imports réels), sous-système RAG vérifié dans le code, services,
modèles, chat, missions et leurs contrôles. En cas d'écart, le dashboard fait foi.

## Principe

Un noyau Python sans dépendance (`fygo/`, bibliothèque standard seulement) qui coordonne des composants open source
éprouvés par des interfaces standard : API compatible OpenAI (llama-server), SQLite (état, journal, bases), Git
(évolution), MCP (outils externes), Agent Skills (`SKILL.md`). Tout écoute sur 127.0.0.1. Les modèles locaux sont le
choix par défaut ; un fournisseur distant ne passe que par le mode d'orchestration, le budget (0 € aujourd'hui) et Guardian.

```
                        Utilisateur
             ┌──────────────┼────────────────────────┐
     Open WebUI :8092   Supervision :8090       CLI python3 -m fygo
     (conteneur Podman)  (fygo/web.py + /dashboard)   (fygo/__main__.py)
             │                 │                        │
     chat/adapter.py :8091 ────┤  (hors noyau : importe FYGO comme une bibliothèque)
       ├ FYGO RAG     → Knowledge.search + passerelle            │
       ├ FYGO Assistant → chat/assistant.py (outils du rôle « chat »)
       └ Sans documents → passerelle compatible OpenAI           │
                               │                                │
                        ┌──────┴──────── System (fygo/system.py) ┴──────────────────────────┐
   Brain ── Budget     Knowledge ── Ingest     Agents (Orchestrator) ── Checks     Pipelines ── Skills
   routage mesuré,     bases cloisonnées,      planificateur, rôles,   contrôles   pré / RAG / exéc. /
   modes, distant      hybride + reranking     parallèle, panel,      indépen-    post / validation
   sous plafonds       renvois vérifiables     relecture, reprise      dants
        │                    │                        │                               │
        └──── Guardian : permissions par rôle, chemins confinés, bwrap, refus, journal des outils ──┘
                 │                 │                    │
           MCP client (bwrap)   Creative (sd.cpp)   Memory (FTS5 + vecteurs)
                 │
   llama-server (mode routeur, :8080) — modèles GGUF à la demande        Store : var/fygo.db (SQLite WAL)
   SearXNG local (:8888) pour la recherche Web des agents                  journal d'événements en ajout seul
```

## Modules du noyau (`fygo/`)

| Module | Rôle |
|---|---|
| `system.py` | assemble les sous-systèmes ; un objet `System` par processus |
| `config.py` | lit `fygo.toml` : chemins, profils, points d'accès, registre de modèles, politique, budgets |
| `store.py` | base SQLite unique (WAL) : journal d'événements, missions, mémoire, mesures, expériences |
| `llm.py` | client HTTP minimal compatible OpenAI (conversation, flux, outils, embeddings, reranking) |
| `compute.py` | pilote llama-server (préréglage du routeur), llama-bench, plan de calcul `autotune` |
| `brain.py` | choisit le modèle par catégorie (score mesuré, sinon a priori ; coût = latence mesurée), modes LOCAL ONLY → CLOUD FIRST, escalade, validation croisée |
| `budget.py` | plafonds et quotas des modèles distants (global, fournisseur, modèle, agent, mission), estimation, réservation atomique, refus |
| `plan.py` | **orchestrateur, volet décision** : explique sans rien exécuter quelles ressources seraient retenues pour une demande (ADR-056) |
| `knowledge.py` | bases de connaissances cloisonnées : ingestion incrémentale, FTS5 + vecteurs, fusion RRF, reranking, contexte, réponse sourcée |
| `ingest.py` | conversion de documents (MarkItDown / pypdf, Docling) et découpage |
| `memory.py` | mémoire persistante hybride (souvenirs, leçons de missions, documents versés) |
| `guardian.py` | outils des agents et permissions par rôle, confinement, exécution isolée (bwrap), contrôle des renvois, refus et audit |
| `agents.py` | rôles, boucle d'appel d'outils, orchestration de missions (plan, étapes parallèles, panel, relecture, reprise) |
| `checks.py` | **contrôles indépendants des livrables** : nom, longueur, rubriques, nombres, renvois réels et fournis, phrases confrontées à leur extrait (ADR-054) |
| `skills.py` | catalogue Agent Skills : validation, versions, activation, sélection, exécution isolée, tests |
| `pipeline.py` | pipelines déclaratifs : entrée → prétraitement → RAG / modèle → post-traitement → validation → sortie |
| `mcp.py` / `mcp_client.py` | serveur MCP de FYGO (stdio) ; client des serveurs MCP externes, isolés et filtrés |
| `creative.py` | génération d'images locale (stable-diffusion.cpp, Vulkan) derrière une interface unique |
| `adaptation.py` | registre des adaptateurs LoRA |
| `evals.py`, `evolution.py`, `discovery.py`, `insight.py`, `doctor.py`, `release.py` | mesures, évolution contrôlée (accord humain), veille, auto-diagnostic, diagnostic, critères de livraison |
| `web.py`, `dashboard.py` | supervision, passerelle compatible OpenAI (`fygo-auto`, `fygo-fast`), dashboard lu sur le système |
| `simprovider.py` | fournisseur distant **simulé** (démonstrations sans dépense) |

## Hors noyau (`chat/`)

| Fichier | Rôle |
|---|---|
| `chat/adapter.py` | API compatible OpenAI pour Open WebUI : modèles `fygo-rag[:base][/modèle]`, `fygo-assistant[/modèle]`, modèles locaux « sans documents » ; liens d'extraits signés |
| `chat/cle.py`, `scripts/cles-revoquees.py` | contrôle strict des clés locales, création et remplacement explicites, registre des clés révoquées hors de `var/` (ADR-084, `docs/CLES-LOCALES.md`) |
| `chat/assistant.py` | FYGO Assistant : boucle d'outils d'un modèle local avec le rôle `chat` (catalogue, RAG, skills, tests de skills, pipelines, journal, routage, outils MCP, missions sur confirmation humaine) |
| `chat/validate.py`, `chat/validate_assistant.py` | validations reproductibles sur les services réels |
| `chat/backup.py` | sauvegarde de la base d'Open WebUI (conversations) |

## Flux principaux

**Question documentaire** (chat « FYGO RAG » ou `fygo kb ask`) : bases autorisées au rôle → `Knowledge.search`
(BM25 + cosinus → RRF → reranking) → contexte numéroté → modèle local → renvois `[n]` contrôlés → bloc « Sources »
avec un lien signé vers chaque extrait. Le détail, vérifié dans le code à chaque lecture : section RAG du dashboard.

**Demande d'action** (chat « FYGO Assistant ») : le modèle choisit un outil ; l'adaptateur l'exécute avec les droits
du rôle `chat` (Guardian pour la recherche et MCP ; listes blanches pour skills et pipelines) ; chaque appel est
journalisé et listé sous la réponse. Une mission n'est lancée que si l'humain répond « oui » à une proposition
enregistrée côté serveur ; elle tourne alors dans une unité `systemd-run --user` à part (ADR-058).

**Version** : `fygo/__init__.py` (stable, développement) + Git (étiquette, commit), relus à chaque appel par
`fygo/version.py` ; même libellé dans le dashboard, l'API, la CLI, le chat et MCP (ADR-057).

**Mission** : rappel mémoire → planificateur (1 à 5 étapes, rôles spécialisés, étapes parallèles sans écriture) →
agents outillés (chaque appel passe par Guardian) → renvois rétablis ou signalés → **contrôles indépendants des
livrables** → relecture par un modèle qui n'a rien écrit → statut `done` seulement si les contrôles ET le relecteur
l'acceptent, sinon une reprise par le modèle le plus fort, puis `needs_review`.

**Routage** : `Brain.pick` (qualité mesurée par catégorie, coût = latence mesurée) ; distant seulement si le mode
l'autorise, si la donnée n'est pas confidentielle et si le budget l'accepte. `fygo plan "…"` expose la décision.

## Choix de déploiement

- Un seul llama-server en mode routeur (port 8080), modèles chargés à la demande (`models_max = 3`), clé interne.
- Unités `systemd --user` : `fygo-llm`, `fygo-ui`, `fygo-search`, `fygo-chat-adapter`, `fygo-chat`, minuteries
  `fygo-backup` et `fygo-watch`. Aucune ne demande de privilège ; ports sur 127.0.0.1 : 8080, 8090, 8091, 8092, 8888.
- Données : `var/` (non versionné) ; sauvegardes : `~/backups/` (base FYGO et base d'Open WebUI, rotation).

## Limites structurelles actuelles

- Recherche vectorielle par balayage complet (≈ 7 000 extraits : 17 ms ; à revoir au-delà de ~10⁵).
- Missions séquentielles côté chat (une à la fois), chacune dans une unité systemd à part (ADR-058) ; une mission
  interrompue est détectée et sa reprise proposée dans le chat, jamais relancée sans confirmation.
- Contrôles de livrables heuristiques : ce qu'ils ne savent pas lire est « non vérifiable », jamais « réussi ».
- Fournisseurs distants : uniquement simulés ; budget réel 0 €.
