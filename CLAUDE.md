# CLAUDE.md

Les règles du projet sont dans [AGENTS.md](AGENTS.md) ; l'état courant et la marche à
suivre pour reprendre sont dans [HANDOVER.md](HANDOVER.md). Lis les deux avant d'agir.

## Directive d'autonomie renforcée V1.1 (propriétaire, 2026-11-15)

L'administrateur a positionné `allowUnsandboxedCommands` à `true`. Le bac à sable reste
actif par défaut ; une commande hors bac à sable se justifie par un besoin technique
précis et passe toujours par le mécanisme d'autorisation de Claude Code.

Autorisé sans demander : rechercher, télécharger et analyser de l'open source ; installer
dans l'espace utilisateur ; compiler ; exploiter CPU, GPU, RAM et stockage ; télécharger
et comparer des modèles ; créer des conteneurs non privilégiés et des services
utilisateur ; développer, tester, corriger ; réviser l'architecture ; sauvegarder et
commiter localement ; expérimenter et mesurer.

Limites impératives, inchangées : aucun sudo ni privilège administrateur ; aucun accès
aux données de `compte-tiers` ni aux partitions Windows ; aucune modification des protections
système ; aucun contournement des mécanismes d'autorisation ; aucune dépense ; aucune
publication externe ; aucun service exposé sur Internet. En cas de doute sur la
protection des données : demander.

Cycle de travail : recherche → analyse → expérimentation → développement → tests →
mesure → documentation → amélioration, en enchaînant les étapes sans attendre. Un
blocage hors autorisations se documente (docs/SYSTEM_CHANGES.md) et le travail continue.

Traçabilité à tenir à jour : docs/ACTIVITY_LOG.md, INSTALLATIONS.md, SYSTEM_CHANGES.md,
DECISIONS.md, SECURITY.md, BENCHMARKS.md, ROLLBACK.md, PROGRESS.md, NEXT_STEPS.md, et
HANDOVER.md à la racine. Toujours distinguer : testé / simulé / envisagé / non validé.

## Quand sortir du bac à sable (pratique constatée)

Nécessaire pour : le GPU (`/dev/dri`, `/dev/kfd`), `systemctl --user`, Podman, bwrap
imbriqué, et joindre les services locaux (127.0.0.1:8080 et :8090) — donc `fygo autotune`,
`fygo eval`, `fygo mission`, `fygo doctor` quand ils doivent refléter la machine réelle.
Inutile pour : éditer, lancer les tests unitaires, Git, télécharger (déclarer les hôtes).
Avant chaque commande hors bac à sable : vérifier qu'elle ne touche que `~/workspace`,
`~/upstream`, `~/models`, `~/experiments`, `~/backups`, `~/.config/systemd/user`,
le stockage Podman de l'utilisateur, et rien de `/home/compte-tiers`, `/mnt`, `/media`.

## Commandes utiles

- Tests : `python3 -m unittest discover -s tests -t .`
- Diagnostic réel (hors bac à sable) : `python3 -m fygo doctor`
- Dans le bac à sable sans service : `FYGO_PROFILE=cpu FYGO_ALLOW_UNSANDBOXED_EXEC=1 scripts/with-llm.sh <commande>`
- Après modification de `fygo.toml` ou de `fygo/compute.py` : `systemctl --user restart fygo-llm`
- `git worktree` ne fonctionne pas dans le bac à sable ; Evolution utilise des clones locaux.
- Langue : français pour la documentation et les messages.
