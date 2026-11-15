# HANDOVER — FYGO OS

Dernière mise à jour : 2026-11-15, fin de session 2 (Claude Fable 5.2).
Ce fichier suffit pour reprendre le projet. Règles : `AGENTS.md`. Commandes : `README.md`.

## REPRISE IMMÉDIATE — état à l'arrêt (2026-11-15, quota atteint en cours de session)

Dernier commit : passerelle OpenAI (`a2ae837`) + ce fichier. 32 tests verts.

**Validé en réel hors bac à sable depuis la directive V1.1** (détail : docs/BENCHMARKS.md,
docs/ACTIVITY_LOG.md) : GPU Vulkan (76 et 62 t/s), ROCm par conteneur (pas de gain),
services systemd `fygo-llm` et `fygo-ui` actifs, isolation bwrap, Podman rootless,
mission n°3 avec relecture indépendante. Les sections « Jamais exécuté », « GPU : état
exact » et « Actions attendues du propriétaire » plus bas sont donc **périmées** sur ces
points : à réécrire.

**Tâche de fond lancée et non relue** (elle se termine seule) : arrêt du service,
`fygo autotune` sur les 4 modèles (dont gpt-oss-120b 63 Go et Qwen3.8-27B, téléchargés,
empreintes conformes), redémarrage du service, puis `fygo eval <modèle> --suite agentic`
pour les 4. Résultats attendus dans `var/autotune-4.log`, `var/compute-plan.json`,
`var/eval-agentic-<modèle>.json` et la table `model_scores`. À faire en premier :
1. `systemctl --user is-active fygo-llm` (le relancer si la tâche a été interrompue entre
   l'arrêt et le redémarrage) ; `python3 -m fygo doctor` ; `python3 -m fygo status`.
2. Lire ces fichiers ; vérifier pour chaque échec agentique s'il vient du modèle ou du
   banc (un premier passage était faussé par `python -I`, corrigé depuis — les
   résultats antérieurs à ce correctif ont été écrasés par la relance).
3. Reporter les mesures dans docs/BENCHMARKS.md ; ajuster `prior`/`cost` du registre.

**Écrit et testé unitairement seulement, jamais exercé en réel** : la passerelle
`/v1/chat/completions` de l'interface (port 8090, clé `var/llm-api-key`, modèles
`fygo-auto` / `fygo-fast`) — redémarrer `fygo-ui` pour la charger ; la suite agentique
sur gpt-oss-120b et Qwen3.8-27B ; la marge de VRAM sous pression réelle (63 + 22 + 20 + 12 Go
dépassent 96 Gio : c'est le premier vrai test du déchargement automatique).

**Documents pas encore mis à jour pour ces derniers travaux** : README (tableau de
statut, passerelle, suite agentique), ARCHITECTURE, PROGRESS, NEXT_STEPS, CHANGELOG,
INSTALLATIONS (deux nouveaux modèles), DECISIONS (passerelle, `-E -s` au lieu de `-I`).

**En attente du propriétaire** : promotion de l'expérience `discovery-score`
(`python3 -m fygo evolve promote discovery-score --approve`).

## État en une minute

FYGO OS v0.2.0 est un noyau Python sans dépendance (`fygo/`, ≈ 1 500 lignes, 30 tests
verts) qui fonctionne réellement **sur CPU** avec des modèles locaux servis par
llama-server. Vérifié par exécution : question routée, mémoire hybride, évaluation de
modèle, mission multi-agents, veille GitHub, cycle d'évolution jusqu'à la porte d'accord
humain, interface (API), sauvegarde et restauration, sélection automatique des
ressources (`fygo autotune`, branche CPU).

**Jamais exécuté** : l'inférence GPU, les services systemd, Podman, l'isolation bwrap du
code des agents. Raison : le bac à sable de Claude Code ne voit pas `/dev/dri` ni le bus
systemd, et n'autorise pas d'espace de noms imbriqué. Ce ne sont pas des défauts du
code mais des choses à valider depuis un terminal normal (voir « Actions du propriétaire »).

## Actions attendues du propriétaire

Depuis un terminal normal du compte `compte-dev` (pas depuis Claude Code) :

1. `cd ~/workspace/fygo-os && scripts/gpu-check.sh` (10 à 20 min) — lance `fygo autotune` :
   mesure chaque modèle sur CPU et Vulkan (débit, invite courte et longue, mémoire,
   stabilité), choisit la configuration par modèle, écrit `var/compute-plan.json`, puis
   évalue les deux modèles. Le serveur et le routeur appliquent ce plan d'eux-mêmes
   (profil `auto`). Tout est enregistré en base ; rien à transmettre à la main.
2. `scripts/install-services.sh` — services permanents (inférence GPU + interface),
   sans privilège administrateur. Puis ouvrir http://127.0.0.1:8090.
3. Décider de l'expérience en attente : `python3 -m fygo evolve promote discovery-score --approve`
   (améliore le classement de la veille ; mesurée « eligible », 25 tests verts).
4. Facultatif : dire si l'agent doit avoir accès au GPU depuis Claude Code (réglage du
   bac à sable, décision du propriétaire — D-002).

## GPU : état exact

L'administrateur a vérifié hors bac à sable (2026-11-15) : Radeon 8060S (RADV STRIX_HALO),
Mesa 26.0.8, Vulkan 1.4.335, `llama-server --list-devices` → `Vulkan0 (113906 MiB,
111951 MiB free)`, compte dans le groupe `render`. Depuis le bac à sable de Claude Code,
revérifié après coup : `/dev/dri` absent, groupe `render` non transmis, aucun
périphérique. L'agent n'a donc exécuté **aucune** mesure GPU ; le chemin Vulkan de FYGO
(profil auto, `autotune`, préréglage `n-gpu-layers`) est couvert par des tests unitaires
mais n'a jamais tourné sur le GPU réel. ROCm : bibliothèques absentes (D-005).

## Machine (mesuré)

Ubuntu 26.04.1, noyau 7.0.0-43. Ryzen AI MAX+ 395 (16c/32t, AVX-512). RAM système
30,5 Gio (≈ 23 libres), swap 8 Gio. VRAM 96 Gio (réservée par le BIOS), GTT 15,2 Gio.
Disque : 1,7 To libres. Python 3.14.4, git 2.53, gcc 15.2 ; pas de cmake, node, uv.
`loginctl` : linger activé pour compte-dev. Réseau sortant : filtré par mandataire,
GitHub / Hugging Face / PyPI joignables.

## Où sont les choses

| Quoi | Où |
|---|---|
| Dépôt (local uniquement, branche `main`) | `~/workspace/fygo-os` |
| llama.cpp b12418 précompilé (Vulkan + CPU) | `~/upstream/llama.cpp-b12418-vulkan/llama-b12418` |
| Modèles GGUF + `SHA256SUMS` | `~/models` (35 Gio) |
| Base SQLite, journal, clé d'API locale, espace des agents | `var/` (non versionné) |
| Clones d'expériences | `~/experiments` |
| Sauvegardes | `~/backups` |

## Pièges connus

- Bac à sable Claude Code : un serveur lancé dans une commande est injoignable depuis la
  suivante. Utiliser `scripts/with-llm.sh <commande>`.
- 32 threads est plus lent que 16 pour la génération (23 contre 41 t/s) : garder 16.
- Qwen3.6-35B (22 Gio) en CPU fait passer 3 Gio en swap : réservé au profil `gpu`.
- En profil `cpu` un seul modèle de conversation est disponible : la « validation
  croisée » est alors faite par le même modèle (`independent: false`), donc faible.
- `evals/core.json` (14 tâches) est saturée ; `evals/hard.json` (19 tâches) donne 18/19 aux
  deux modèles : toujours insuffisant pour les départager. Le routeur les tient donc pour
  égaux en qualité et choisit au coût (latence mesurée).
- Les deux modèles bouclent parfois en raisonnement à température 0 et rendent une réponse
  vide (`finish_reason=length`). Brain refait un essai à 0,7 ; `fygo report` compte ces cas.
- gpt-oss-20b occupe ≈ 21 Gio de mémoire résidente sous llama-bench en CPU (12 Go sur
  disque) : ne pas charger un second gros modèle en CPU.
- `serve-llm` remplace son processus par llama-server (`execve`) : le journal va sur la
  sortie standard (journald sous systemd, `var/llama-server.log` avec `with-llm.sh`).

## Suite

Voir `docs/NEXT_STEPS.md` (ordre de priorité) et `docs/ROADMAP.md`.
