# SYSTEM_CHANGES — modifications système

## Modifications effectuées

Aucune. (2026-11-15)

## Demandes en attente d'une décision du propriétaire

### D-001 — Bac à sable Bash de Claude Code inutilisable (bloquant)

**Symptôme.** Toute commande Bash échoue :
`apply-seccomp: write /proc/self/setgroups (nested userns is capability-restricted; caller must provide CAP_SYS_ADMIN): Permission denied`

**Cause.** `kernel.apparmor_restrict_unprivileged_userns=1` + profil
`/etc/apparmor.d/bwrap-userns-restrict` : les enfants de `/usr/bin/bwrap` sont confinés
par `unpriv_bwrap` (`audit deny capability`), ce qui interdit l'espace de noms imbriqué
dont `apply-seccomp` a besoin.

**Diagnostic à confirmer (root, lecture seule) :**

    sudo dmesg | grep -i 'apparmor.*DENIED' | tail -20
    sudo aa-status | grep -i bwrap

**Options, de la plus ciblée à la plus large.** Toutes touchent à un mécanisme de
sécurité ; aucune n'a été testée ici ; le choix appartient au propriétaire.

1. Vérifier d'abord s'il existe une version plus récente de Claude Code ou un réglage
   documenté du bac à sable qui évite l'espace de noms imbriqué (problème connu et signalé
   en amont sur Ubuntu 24.04+ ; pas de correctif confirmé trouvé lors de la recherche).
2. Dérogation AppArmor ciblée sur le seul binaire `apply-seccomp` de Claude Code, via
   `/etc/apparmor.d/local/unpriv_bwrap` ou un profil dédié. Le fichier du profil avertit
   explicitement de ne pas utiliser ces inclusions locales sans comprendre la restriction.
   Le chemin exact du binaire et la règle sont à établir à partir des lignes `DENIED`.
3. `sysctl kernel.apparmor_restrict_unprivileged_userns=0` : lève la protection pour
   toute la machine. Déconseillé.
4. Modifier la configuration du bac à sable de la session Claude Code (réglage géré par
   le propriétaire dans les paramètres ; l'agent n'y a pas accès en écriture).

**Effet attendu.** Rétablit git, compilation, conteneurs, tests et mesures pour l'agent.
Sans cela, le projet ne peut avancer que sur la documentation et la recherche.
