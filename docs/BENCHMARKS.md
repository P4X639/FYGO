# BENCHMARKS — mesures réellement exécutées

Toutes les mesures ci-dessous ont été exécutées le 2026-11-15 sur cette machine, dans
le bac à sable Claude Code, **sur CPU uniquement** (GPU invisible, voir SYSTEM_CHANGES
D-002). Aucune mesure GPU n'existe encore. Les résultats bruts sont dans la table
`bench` de `var/fygo.db`.

## Débit llama-bench (CPU, llama.cpp b12418, `-ngl 0`, 2 répétitions)

Commande : `python3 -m fygo bench <modèle> --threads N` (invite 512 jetons, génération 128).

| Modèle | Quantification | Taille | Threads | Invite (t/s) | Génération (t/s) |
|---|---|---|---|---|---|
| gpt-oss-20b | MXFP4 | 12,1 Go | 16 | 240,1 | 41,0 |
| gpt-oss-20b | MXFP4 | 12,1 Go | 32 | 213,4 | 23,3 |
| Qwen3.6-35B-A3B | UD-Q4_K_M | 22,1 Go | 16 | 226,1 | 27,4 |
| Qwen3-Embedding-0.6B | Q8_0 | 0,64 Go | 16 | 1 937 | — |

Lecture :
- 16 threads (un par cœur physique) bat nettement 32 en génération : garder 16.
- Qwen3.6-35B tient en CPU mais a fait passer environ 3 Gio en swap (30,5 Gio de RAM
  système) : inadapté à un service permanent en CPU, d'où son profil `gpu` seul.
- Le champ « backend » de llama-bench indique « Vulkan » (nom du build) ; avec `-ngl 0`
  et aucun périphérique visible, le calcul est bien fait par le CPU.

## Évaluation de qualité (suite `evals/core.json`, 14 tâches, température 0)

Commande : `scripts/with-llm.sh python3 -m fygo eval gpt-oss-20b`

| Modèle | Raisonnement (4) | Extraction (3) | Code (4) | Outils (3) | Total | Débit moyen |
|---|---|---|---|---|---|---|
| gpt-oss-20b (CPU) | 4/4 | 3/3 | 4/4 | 3/3 | 14/14 | 40,0 t/s |

Limite : la suite est saturée dès le premier modèle. Elle sert de filet de
non-régression, pas de classement. Qwen3.6-35B n'a pas été évalué (profil GPU).

## Bout en bout

- Question simple (`fygo ask`) : 14,7 s, 39,7 t/s, chargement du modèle compris.
- Mission n°1 (écrire, exécuter et vérifier `premiers.py`) : statut `done`, fichier
  correct, relecture faite par le même modèle (`independent: false`).

## À mesurer dès que le GPU est accessible

`scripts/gpu-check.sh` : Vulkan, contexte court (512) et long (8192), les deux modèles.
Ensuite : build ROCm (`llama-b12418-bin-ubuntu-rocm-10.0-x64.tar.gz`), mêmes mesures,
et choix du backend par modèle. Repères tiers non vérifiés ici : voir RESEARCH.md.
