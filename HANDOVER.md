# HANDOVER — FYGO OS

Dernière mise à jour : 2026-11-15, fin de session 2 (Claude Fable 5.2).
Ce fichier suffit pour reprendre le projet. Règles : `AGENTS.md` et `CLAUDE.md`
(directive d'autonomie V1.1). Commandes : `README.md`.

## État en une minute

FYGO OS v0.3.0 : un noyau Python sans dépendance (`fygo/`, ≈ 1 900 lignes, 33 tests
verts) qui tourne en service sur cette machine, GPU compris.

- Deux services utilisateur actifs : `fygo-llm` (llama-server b12418 en mode routeur,
  Vulkan, 127.0.0.1:8080) et `fygo-ui` (supervision + passerelle OpenAI, 127.0.0.1:8090).
- Trois modèles de conversation et un modèle d'embedding, mesurés et réglés
  automatiquement (`var/compute-plan.json`) :

| Modèle | Génération | Latence type | VRAM | Suite agentique |
|---|---|---|---|---|
| gpt-oss-20b | 76 t/s | 7,0 s | 11,8 Gio | 8/10, 8/10 |
| qwen3.6-35b-a3b | 61 t/s | 9,0 s | 21,3 Gio | 8/10, 9/10 |
| gpt-oss-120b | 55 t/s | 11,0 s | 59,6 Gio | 10/10 (un seul passage) |

- Le routeur envoie le rôle développeur vers le modèle le mieux noté en `agent`
  (gpt-oss-120b) ; `--prefer speed` / `fygo-fast` prend le moins coûteux à qualité proche.
- Tout l'état est dans `var/fygo.db` ; dernière sauvegarde dans `~/backups`.

## Ce qui est vérifié, et comment

Exécuté en réel sur la machine (hors bac à sable pour tout ce qui touche au GPU, à
systemd et à Podman) : inférence Vulkan ; mesures CPU / Vulkan / ROCm ; `autotune` ;
services ; `doctor` entièrement vert ; isolation bwrap du code des agents ; Podman
rootless sans réseau ; missions n°1 et n°3 réussies (n°2 a révélé un défaut, corrigé) ;
relecture indépendante sur preuves ; suites `core`, `hard`, `agentic` ; passerelle
`/v1/chat/completions` (routage, refus sans clé) ; mémoire hybride ; veille GitHub ;
cycle Evolution jusqu'à la porte d'accord humain ; sauvegarde et restauration d'essai.

Couvert par des tests unitaires seulement : promotion et retour arrière d'Evolution sur
le vrai dépôt ; points d'accès distants ; téléchargement web par un agent chercheur ;
diffusion SSE de la passerelle auprès d'un vrai client ; routage du développeur vers
gpt-oss-120b dans une mission complète (les missions réelles datent d'avant son ajout).

Jamais fait : rendu de l'interface dans un navigateur ; redémarrage de la machine pour
vérifier le lancement automatique des services ; charge parallèle ; usage prolongé ;
déchargement d'un modèle sous pression mémoire provoqué à dessein.

## En attente du propriétaire

1. Expérience `discovery-score` (meilleur classement de la veille, mesurée « eligible ») :
   `python3 -m fygo evolve promote discovery-score --approve`, ou la laisser.
   La mesure date d'avant de nombreux commits : la refaire (`evolve measure`) avant de promouvoir.
2. Ouvrir http://127.0.0.1:8090 dans un navigateur et dire si l'interface convient.
3. Facultatif (BIOS) : 96 Gio sont réservés au GPU et 30 Gio au système ; c'est la RAM
   système qui limite le nombre de modèles chargés (ADR-019). Une réservation fixe plus
   faible avec allocation dynamique est à étudier — non testé, décision du propriétaire.

## Pièges connus

- Bac à sable Claude Code : pas de GPU, pas de systemd, pas de Podman, services locaux
  injoignables. Pour ces besoins, commande hors bac à sable (voir CLAUDE.md) ; sinon
  `FYGO_PROFILE=cpu scripts/with-llm.sh <commande>`.
- `-ngl 0` ne suffit pas pour une mesure CPU : il faut `-dev none` (fait par `fygo bench`).
- Charger plus de trois modèles épuise la RAM système (swap entamé) : `models_max = 3`.
- Avant `fygo autotune` avec le modèle de 63 Go : `systemctl --user stop fygo-llm`, puis
  le relancer — sinon la VRAM ne suffit pas pour la mesure et le service ensemble.
- gpt-oss-20b échoue de façon répétée à écrire par outil un fichier contenant des
  docstrings à triples guillemets (appel d'outil mal formé, HTTP 500 du serveur) ; les
  modèles bouclent parfois en raisonnement jusqu'à épuiser `max_tokens`. Les deux cas
  sont rattrapés une fois, puis comptés (`fygo report`).
- La suite agentique fait 10 tâches, un passage : ±1 tâche est du bruit (gpt-oss-20b a
  échoué a5+a8 puis a5+a7). Le 10/10 de gpt-oss-120b n'a pas été répété.
- Modifier `fygo.toml` ou `fygo/` : redémarrer `fygo-llm` et/ou `fygo-ui` pour que les
  services voient le changement.
- `systemctl --user` est en état `degraded` à cause d'une unité snap sans rapport.

## Où sont les choses

| Quoi | Où |
|---|---|
| Dépôt (local uniquement, branche `main`) | `~/workspace/fygo-os` |
| llama.cpp b12418 (Vulkan + CPU) | `~/upstream/llama.cpp-b12418-vulkan/llama-b12418` |
| Modèles GGUF + `SHA256SUMS` | `~/models` (98 Go) |
| Base, plan de calcul, clé d'API locale, espaces de travail | `var/` (non versionné) |
| Unités systemd installées | `~/.config/systemd/user/fygo-{llm,ui}.service` (sources : `deploy/`) |
| Image ROCm pour re-mesurer | stockage Podman utilisateur (docs/INSTALLATIONS.md) |
| Clones d'expériences / sauvegardes | `~/experiments` / `~/backups` |

## Machine

Ubuntu 26.04.1, noyau 7.0.0-43, Ryzen AI MAX+ 395 (16c/32t), Radeon 8060S (RADV, Mesa
26.0.8, Vulkan 1.4.335), 96 Gio de VRAM réservée + 30,5 Gio de RAM système, swap 8 Gio,
≈ 1,6 To libres. Python 3.14.4, git 2.53, Podman 5.7.0. Pas de cmake, node, uv.

## Suite

`docs/NEXT_STEPS.md` (priorités) et `docs/ROADMAP.md` (jalons).
