# ARCHITECTURE — FYGO OS v0.1

## Principe

Un noyau Python petit, sans dépendance, qui coordonne des composants éprouvés par des
interfaces standard : API compatible OpenAI (modèles), SQLite (état), Git (évolution).
Chaque brique est remplaçable ; aucun modèle particulier n'est requis. Tous les services
écoutent sur 127.0.0.1.

```
                 CLI (python3 -m fygo)        Interface web (fygo/web.py)
                          \                        /
                           +------ System --------+            fygo/system.py
                                     |
   +-----------+----------+----------+-----------+-------------+
   |           |          |          |           |             |
 Agents      Brain     Memory     Guardian   Evolution     Discovery
 rôles,      routeur   FTS5 +     permis-    clone Git,    GitHub / HF,
 boucle      mesuré,   vecteurs   sions,     mesure,       notation
 d'outils    escalade             audit,     accord
   |           |          |       exécution  humain
   |           |          |       isolée        |
   +-----+-----+----------+----------+----------+
         |                           |
   llama-server (routeur)       Store : var/fygo.db
   modèles GGUF à la demande    events, missions, memories,
   fygo/compute.py              model_scores, bench, experiments
```

## Modules

| Fichier | Rôle |
|---|---|
| `config.py` | lit `fygo.toml` : chemins, profils `cpu`/`gpu`, points d'accès, registre de modèles, politique |
| `store.py` | base SQLite unique (WAL) ; journal d'événements en ajout |
| `llm.py` | client HTTP minimal compatible OpenAI (conversation, outils, embeddings) |
| `compute.py` | génère le préréglage du routeur llama-server depuis le registre, lance le serveur, exécute llama-bench, lit RAM/VRAM/disque |
| `brain.py` | choisit le modèle par catégorie de tâche : score mesuré localement, sinon a priori ; chaîne d'escalade par coût ; validation croisée |
| `memory.py` | souvenirs typés ; recherche plein texte et vectorielle fusionnées (RRF) |
| `guardian.py` | outils des agents, permissions par rôle, confinement, exécution isolée, audit |
| `agents.py` | rôles (planificateur, chercheur, développeur, relecteur), boucle d'appel d'outils, orchestration d'une mission |
| `evals.py` | suites question-réponse (`core`, `hard`) et suite agentique à tests cachés (`agentic`) → scores par catégorie |
| `evolution.py` | propose / mesure / promeut (accord humain) / annule une modification du système |
| `discovery.py` | veille open source avec notation heuristique |
| `insight.py` | auto-diagnostic déterministe à partir du journal |
| `doctor.py` | diagnostic de l'environnement |
| `web.py` | interface et API de supervision ; passerelle compatible OpenAI (`/v1/chat/completions`, `fygo-auto`, `fygo-fast`) |

## La boucle qui fait l'intérêt du système

1. `fygo bench` et `fygo eval` mesurent chaque modèle **sur cette machine** et écrivent
   dans `bench` et `model_scores`.
2. Brain route d'après ces mesures : qualité par catégorie d'abord, coût ensuite ;
   l'a priori du registre ne sert qu'en l'absence de mesure.
3. Les missions laissent un journal complet et une leçon en mémoire, rappelée lors des
   missions suivantes.
4. Evolution n'admet une modification du système que si tests et métrique ne régressent
   pas, et seulement après accord humain ; chaque promotion est un commit de fusion
   annulable.

Ainsi un nouveau modèle ou un nouveau moteur s'intègre en trois gestes : une entrée dans
`fygo.toml`, `fygo bench`, `fygo eval`. Le routeur l'adopte s'il est meilleur.

## Sélection automatique des ressources

`fygo autotune` mesure chaque modèle local dans chaque configuration utilisable — CPU,
puis chaque build déclaré dans `[backends]` qui voit un périphérique — avec llama-bench
(génération, invite de 512 et de 4 096 jetons, pics de mémoire résidente et de VRAM). Une
configuration qui plante ou dépasse la mémoire est écartée (c'est la mesure de
stabilité). Le critère de choix est la latence d'un échange type (4 000 jetons d'invite +
400 générés). Le résultat, `var/compute-plan.json`, fixe le build du serveur et, par
modèle, `n-gpu-layers` et `threads`. En profil `auto` : `serve-llm` applique le plan, un
modèle réservé au GPU devient disponible dès qu'il a une configuration validée, et Brain
utilise la latence mesurée comme coût pour ordonner l'escalade et le mode `--prefer speed`.
Sans plan, `auto` retombe sur `gpu` si `/dev/dri` existe, sinon `cpu`.

## Déroulement d'une mission

rappel mémoire → planificateur (plan JSON de 1 à 5 étapes) → pour chaque étape un agent
`researcher` ou `developer` avec ses outils (chaque appel passe par Guardian) → relecture
sur preuves (journal des outils + lecture de l'espace de travail) par un autre modèle si disponible → statut `done` ou `needs_review` → leçon mémorisée.

## Choix de déploiement

- Un seul llama-server en mode routeur : un port, modèles chargés à la demande, au plus
  `models_max = 3` à la fois (la RAM système est la ressource rare, voir ADR-019), marge
  de VRAM, mise en veille après inactivité. Remplace llama-swap et LiteLLM à ce stade.
- Profils : `cpu` (bac à sable, secours) et `gpu` (cible). Un modèle peut être restreint
  à un profil (`profiles = ["gpu"]`).
- Points d'accès distants : même interface (`[endpoints.x]`, clé lue dans
  l'environnement). Prévu, non exercé. C'est aussi l'amorce de FYGO Cluster : une autre
  machine exposant llama-server est un point d'accès de plus.

## Limites structurelles actuelles

- Recherche vectorielle par balayage complet (correct jusqu'à ~10⁴ souvenirs).
- Missions séquentielles, un seul fil ; pas de reprise d'une mission interrompue.
- Pas de diffusion en continu des réponses ; pas de gestion fine du contexte long.
- Évaluation agentique encore petite (10 tâches, un passage) : écarts d'une tâche non significatifs.
- Passerelle sans diffusion progressive réelle.
