# SECURITY

## Modèle de menace

Ce qui est protégé : le code et les données du projet (confidentiels), le reste de la
machine (compte `compte-tiers`, SSD Windows), la stabilité du système. Sources de risque :
un modèle local qui se trompe ou qui obéit à un contenu web piégé (injection), un
logiciel tiers malveillant, une page web ouverte sur la machine qui appelle les
services locaux, une modification du système par lui-même qui le dégrade.

## Mesures en place

| Risque | Mesure | Vérifié |
|---|---|---|
| Un agent sort de son dossier | chemins résolus puis confinés à `var/workspace` | tests |
| Un agent utilise un outil hors de son rôle | permission par risque (`read`, `write`, `exec`, `net`, `memory`) et par rôle, dans `fygo.toml` | tests |
| Exfiltration ou injection par le web | `web_fetch` : HTTPS seulement, liste d'hôtes autorisés ; contenu préfixé « non fiable » ; le chercheur n'a pas `write` ni `exec` | tests (refus) ; le téléchargement réel par un agent n'a pas été exercé |
| Code généré dangereux | exécution par bwrap : sans réseau, système en lecture seule, seul l'espace de travail inscriptible ; sinon refus | exécuté en réel : réseau injoignable, `/usr` en lecture seule, `/home` invisible, racine réduite à bin, dev, lib, lib64, proc, tmp, usr, work |
| Agent qui boucle | budget d'appels d'outils par exécution, délai d'exécution, sortie tronquée | tests |
| Page web locale appelant llama-server (pas de clé, CORS ouvert par défaut) | clé d'API aléatoire dans `var/llm-api-key` (mode 600), passée par `--api-key-file` | exécution réelle avec clé |
| Requête inter-sites vers l'interface | `POST /api/missions` exige `Content-Type: application/json` ; écoute refusée hors boucle locale | tests |
| Auto-modification nuisible | Evolution : clone isolé, tests + métrique, verdict, accord humain obligatoire, candidat figé après mesure, retour arrière | tests + expérience réelle |
| Fuite de secrets | aucune clé dans le dépôt ; clés distantes lues dans l'environnement ; `var/` ignoré par Git | revue |
| Chaîne d'approvisionnement | aucune dépendance Python ; binaires llama.cpp de la publication officielle ; empreintes des modèles comparées à Hugging Face | oui pour les modèles |
| Traçabilité | tout appel de modèle et d'outil, accepté ou refusé, est journalisé (`events`) | tests |

## Limites connues

- `FYGO_ALLOW_UNSANDBOXED_EXEC=1` (ou `allow_unsandboxed_exec = true`) fait exécuter le
  code des agents sans isolation. Réservé aux contextes déjà confinés. Ne pas l'activer
  dans les services permanents.
- L'interface de supervision n'a pas d'authentification : toute personne ayant une
  session sur la machine peut lancer une mission. Acceptable sur un poste mono-utilisateur,
  à corriger avant tout usage partagé.
- Le journal est une table SQLite ordinaire : il n'est pas inviolable.
- La défense contre l'injection repose sur la séparation des permissions, pas sur la
  capacité du modèle à résister. Un rôle cumulant `net` et `exec` serait dangereux : ne
  pas en créer.
- Binaires précompilés de llama.cpp : confiance accordée au projet amont, sans audit.

## Règles d'exploitation

Voir AGENTS.md. Tout logiciel tiers non vérifié s'essaie en conteneur rootless ou dans
un clone isolé, après lecture de ses scripts.

## Commandes hors bac à sable (directive V1.1)

L'agent constructeur peut exécuter une commande hors du bac à sable de Claude Code quand
le besoin est technique et précis (GPU, systemd utilisateur, Podman, services locaux).
Chaque commande reste soumise à l'autorisation de Claude Code. Périmètre vérifié avant
chaque appel ; liste des usages dans ACTIVITY_LOG.md. Aucune de ces commandes n'a touché
à `/home/compte-tiers`, `/mnt`, `/media`, à sudo ou à une protection système.

## Logiciel tiers exécuté

Image `kyuz0/amd-strix-halo-toolboxes:rocm-10.0` : non auditée. Exécutée sans réseau,
avec les seuls périphériques GPU, les modèles en lecture seule, profil seccomp par
défaut conservé, identité non privilégiée. Elle n'a pas accès au dépôt du projet.

## Incidents

Aucun incident de sécurité. Deux anomalies de fonctionnement sans conséquence :
un processus llama-server laissé orphelin par une première version du script de
lancement (corrigé), et environ 3 Gio de swap utilisés pendant une mesure CPU du modèle
de 22 Go (configuration désormais écartée automatiquement).
