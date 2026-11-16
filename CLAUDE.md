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

## Directive permanente V1.2 (propriétaire, 2026-11-16)

Développement en autonomie continue. La fin d'une étape, d'un rapport ou d'une
expérimentation n'est **pas** la fin de la mission. À chaque fin d'étape :

1. mettre à jour la documentation et les journaux ;
2. sauvegarder et commiter localement ;
3. identifier la prochaine action pertinente (docs/NEXT_STEPS.md) ;
4. l'engager immédiatement, sans attendre le propriétaire.

- Une action qui exige une validation humaine se documente (HANDOVER.md, « En attente du
  propriétaire ») ; les autres travaux continuent.
- Chercher, évaluer et intégrer de l'open source existant avant tout développement spécifique.
- Élargir progressivement les capacités et mener des missions complexes qui testent les
  limites réelles du système.
- Recherche web publique **autorisée**, à condition de ne transmettre aucune donnée
  personnelle, confidentielle ou sensible (ni dans les requêtes, ni dans les URL).
- Restrictions de sécurité V1.1 inchangées ; aucune dépense.
- Rapports réguliers (actions, décisions, résultats, difficultés) sans interrompre le travail.
- Reprise : toujours depuis HANDOVER.md et docs/NEXT_STEPS.md.

Dernière phase, **pas maintenant** (d'abord les capacités fonctionnelles, développées et
validées) : un dashboard architectural interactif alimenté uniquement par les données
réelles du système — cartographie dynamique de l'architecture, inventaire des composants
et dépendances, versions et licences des briques open source, flux entre modules, état
des services / agents / modèles, ressources matérielles, performances et consommation de
jetons, historique des modifications architecturales, incidents et expérimentations,
maturité des composants. Aucune information statique ou simulée.

## Directive V1.3 — convergence vers FYGO OS V0.1 (propriétaire, 2026-11-16)

Objectif : aboutir vite à une première version opérationnelle, stable, documentée et
utilisable — pas à la perfection. Prioritaire sur la poursuite d'optimisations.

- Pas de boucle d'optimisation sans limite : une mesure, une décision, on passe à la suite.
- Terminer les évaluations en cours ; ne pas en lancer de nouvelles sauf pour un critère de V0.1.
- Finaliser l'essentiel ; réutiliser de l'open source existant ; reporter le non bloquant
  dans docs/ROADMAP.md.
- Périmètre, maturité et **critères objectifs de fin** : docs/V0.1.md, vérifiés par
  `python3 -m fygo release-check`.
- Contraintes de sécurité et validations humaines inchangées (V1.1, V1.2).
- Dernière étape : dashboard dynamique de supervision (architecture, composants, dépendances,
  versions, maturité, fonctionnement, performances, évolutions envisagées), alimenté par les
  données réelles — page `/dashboard` de l'interface locale.
- Après la V0.1, la plateforme continue d'évoluer : reprise depuis HANDOVER.md et docs/ROADMAP.md.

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
