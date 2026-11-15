# HANDOVER — FYGO OS

Dernière mise à jour : 2026-11-15, fin de session 2 (Claude Fable 5.2).
Ce fichier suffit pour reprendre le projet. Règles : `AGENTS.md`. Commandes : `README.md`.

## État en une minute

FYGO OS v0.1.0 est un noyau Python sans dépendance (`fygo/`, ≈ 1 500 lignes, 26 tests
verts) qui fonctionne réellement **sur CPU** avec des modèles locaux servis par
llama-server. Vérifié par exécution : question routée, mémoire hybride, évaluation de
modèle, mission multi-agents, veille GitHub, cycle d'évolution jusqu'à la porte d'accord
humain, interface (API), sauvegarde.

**Jamais exécuté** : l'inférence GPU, les services systemd, Podman, l'isolation bwrap du
code des agents. Raison : le bac à sable de Claude Code ne voit pas `/dev/dri` ni le bus
systemd, et n'autorise pas d'espace de noms imbriqué. Ce ne sont pas des défauts du
code mais des choses à valider depuis un terminal normal (voir « Actions du propriétaire »).

## Actions attendues du propriétaire

Depuis un terminal normal du compte `compte-dev` (pas depuis Claude Code) :

1. `cd ~/workspace/fygo-os && scripts/gpu-check.sh` — vérifie le GPU, mesure Vulkan pour
   les deux modèles (contexte court et long) et les évalue. Communiquer la sortie au
   prochain agent, ou la laisser dans la base (elle y est enregistrée).
2. `scripts/install-services.sh` — services permanents (inférence GPU + interface),
   sans privilège administrateur. Puis ouvrir http://127.0.0.1:8090.
3. Décider de l'expérience en attente : `python3 -m fygo evolve promote discovery-score --approve`
   (améliore le classement de la veille ; mesurée « eligible », 25 tests verts).
4. Facultatif : dire si l'agent doit avoir accès au GPU depuis Claude Code (réglage du
   bac à sable, décision du propriétaire — D-002).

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
- La suite `evals/core.json` (14 tâches) est saturée par gpt-oss-20b (14/14) : elle
  détecte les régressions, elle ne départage pas de bons modèles. À durcir.
- `serve-llm` remplace son processus par llama-server (`execve`) : le journal va sur la
  sortie standard (journald sous systemd, `var/llama-server.log` avec `with-llm.sh`).

## Suite

Voir `docs/NEXT_STEPS.md` (ordre de priorité) et `docs/ROADMAP.md`.
