# SECURITY

## Modèle de menace

Ce qui est protégé : l'intégrité du code (publié sous licence Apache 2.0), les données du projet et ses secrets
(confidentiels), le reste de la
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

SearXNG (image officielle du projet, AGPL-3.0) : non auditée. Conteneur sans privilège,
port publié sur 127.0.0.1 seulement, réglages en lecture seule, mémoire et processus
plafonnés, sans accès au dépôt ni aux modèles. Il a accès à Internet par nécessité.

## Recherche web : ce qui sort de la machine

Directive V1.2 : la recherche web publique est autorisée, à condition de ne transmettre
aucune donnée personnelle, confidentielle ou sensible.

Les requêtes des agents (rôle chercheur) sont envoyées par SearXNG à des moteurs publics.
Garde-fous en place (`fygo/guardian.py`, fonction `leak_reason`, testés) :
- requête refusée si elle contient une adresse électronique, un chemin local, une adresse
  de réseau privé, un numéro de dix chiffres ou plus, une chaîne ressemblant à un jeton,
  ou un terme de `[search] deny_terms` (par défaut « fygo » et « compte-tiers ») ;
- requête refusée au-delà de `max_query_chars` (200) : pas de texte recopié ;
- même contrôle sur le chemin et les paramètres d'une adresse composée par l'agent pour `web_fetch` ;
- consigne explicite dans l'invite du chercheur.

**Limite** : c'est un filtre de motifs, pas une garantie. Un nom propre, un nom de client
ou une idée confidentielle formulée en mots ordinaires passent. Pour une mission
sensible : ajouter les termes à `deny_terms`, ou vider `[search] url` (recherche refusée).

Les pages lues sont étiquetées « contenu externe non fiable » ; `web_fetch` n'ouvre que
la liste d'hôtes ou une adresse rendue par la recherche, en https, vers des adresses
publiques uniquement (pas de boucle locale ni de réseau privé, redirections comprises).

## Missions sur dépôt Git

Le dépôt d'origine est cloné (`git clone --local --no-hardlinks`, origine retirée) : les
agents ne voient et ne modifient que le clone. `.git` est en lecture seule pour le code
qu'ils exécutent et interdit à leurs outils de fichiers ; le correctif final est produit
par l'orchestrateur dans l'isolation. Rien n'est appliqué au dépôt d'origine sans geste du
propriétaire (`git apply mission-N.patch` après lecture). Limite : hors bwrap (dérogation
`allow_unsandboxed_exec`, réservée aux contextes déjà confinés), `.git` n'est pas protégé.

## Serveur MCP

`fygo mcp` ne s'ouvre que sur stdin/stdout du processus qui le lance. Il donne à ce
client la mémoire (lecture et ajout) et le lancement de missions : ne le brancher que sur
un client de confiance. Chaque appel est journalisé (événement `mcp`).

## V0.2 : nouvelles surfaces et parades (2026-11-16)

- **Bases de connaissances.** Un extrait est une donnée : il est présenté au modèle comme tel, et les rôles n'accèdent
  qu'aux bases de `[knowledge.access]`. Le contenu téléchargé n'est jamais exécuté.
- **Skills.** Un skill n'accorde aucun droit. Les scripts tournent sous bwrap sans réseau ; la table de correspondance
  d'une anonymisation n'est ni journalisée ni renvoyée par le serveur MCP.
- **Client MCP.** Serveurs déclarés un par un, isolés (bwrap, sans réseau par défaut), outils en liste blanche,
  description et schéma épinglés par empreinte, analyse des consignes injectées, paramètres validés. Limite : l'analyse
  d'injection repose sur des motifs ; un texte hostile bien tourné peut passer — d'où la liste blanche et l'isolation.
- **Serveur MCP de FYGO.** stdio seulement (pas de port). `fygo_skill_run` et `fygo_kb_*` héritent des mêmes contrôles.
- **Agents parallèles.** Le rôle de l'appel en cours est porté par fil d'exécution ; les rôles qui écrivent ne
  s'exécutent jamais en parallèle.
- **Modèles distants.** Aucun n'est configuré. Mode livré : `local-only`, budget 0 €. Un appel marqué confidentiel ne
  sort jamais, quel que soit le mode. Les plafonds vivent dans `fygo.toml`, hors de tout espace de travail d'agent ;
  aucun outil ne les modifie. Les clés d'API éventuelles suivent le mécanisme existant (fichier ou variable, jamais journalisées).
- **Mode OFFLINE.** Le Guardian refuse tout outil réseau.
- **Entraînement LoRA.** Hors noyau, hors ligne (`HF_HUB_OFFLINE=1`), sur des données générées localement.
- **Démonstration hybride.** `fygo hybrid-demo` inscrit des lignes au grand livre des budgets : elles portent `simulated = 1`.

## FYGO Chat : interface conversationnelle (2026-11-17, prototype)

- **Ports.** Adaptateur 127.0.0.1:8091, interface 127.0.0.1:8092 ; les deux refusent toute autre adresse d'écoute.
  Comme pour les autres services, tout compte local de la machine peut joindre ces ports : d'où l'authentification.
- **Authentification.** Comptes d'Open WebUI (le premier créé est administrateur, les suivants sont en attente
  d'approbation ; inscriptions fermables). Tant qu'aucun compte n'existe, le premier visiteur local devient
  administrateur : **ne pas laisser tourner l'interface sans compte**. En service depuis le 17/11 : le compte
  administrateur a été créé par `scripts/openwebui.sh admin` dans la minute du premier démarrage (mot de passe aléatoire
  dans `var/openwebui/admin-credentials`, 0600, à changer) ; inscriptions fermées par défaut, une seconde inscription
  a été refusée (403) au contrôle.
- **Modèles servis.** Seuls les modèles locaux exposés ; un modèle distant du registre, même simulé, est refusé (404).
- **Sauvegarde.** `~/backups/openwebui-*.db` en 0600 : les conversations y sont en clair.
- **Clés.** L'interface ne détient que la clé de l'adaptateur (fichier 0600, passée au conteneur par un fichier
  d'environnement temporaire, jamais en ligne de commande). La clé interne du routeur ne quitte pas FYGO. Clé absente,
  inutilisable ou révoquée, ou registre absent : les services refusent de démarrer (ADR-084, docs/CLES-LOCALES.md).
- **Droits sur les bases.** Rôle `chat` de `[knowledge.access]`, appliqué par l'adaptateur à la liste des modèles, à
  chaque question et à chaque lien d'extrait. Les liens d'extraits sont signés (HMAC) : on n'ouvre que des extraits
  que l'adaptateur a lui-même servis. Limite : les droits sont ceux du service, pas de chaque utilisateur de
  l'interface — tous les comptes voient les mêmes bases.
- **Guardian.** Aucun outil d'agent n'est exposé au chat : pas d'exécution, pas d'écriture, pas de réseau. Les extraits
  sont présentés au modèle comme des données. Chaque question laisse un événement `chat_rag`.
- **Conteneur.** Sans privilège, `no-new-privileges`, mémoire et processus plafonnés ; de l'hôte, il ne joint que le port
  de l'adaptateur. Il garde un accès sortant à Internet : le mode hors ligne, la vérification de version, la
  télémétrie et le partage communautaire sont coupés par configuration, pas par le réseau.
- **Surface résiduelle.** Un administrateur de l'interface peut y réactiver des fonctions (connexions, outils,
  téléversement de fichiers dans le RAG interne d'Open WebUI). Les questions et les réponses sont stockées en clair
  dans `var/openwebui/data/webui.db`.

## Incidents

Aucun incident de sécurité. Deux anomalies de fonctionnement sans conséquence :
un processus llama-server laissé orphelin par une première version du script de
lancement (corrigé), et environ 3 Gio de swap utilisés pendant une mesure CPU du modèle
de 22 Go (configuration désormais écartée automatiquement).

## V0.7 : actions depuis le chat et contrôles de missions (2026-11-17)

- **Rôle `chat`** (`[guardian.roles] chat = ["kb", "mcp"]`) : bases de `[knowledge.access]`, outils MCP des seuls serveurs qui
  listent `chat` (`time`, `git` en lecture seule, isolés bwrap). Aucun outil de fichier, d'exécution ni de réseau : écrire
  un fichier ou chercher sur le Web passe par une mission, donc par une confirmation humaine.
- **Skills depuis le chat** : seulement les skills à script activés et permis au rôle (`Skills.permitted`), exécutés sous
  bwrap sans réseau. Les valeurs réelles masquées par l'anonymisation ne sont jamais rendues au modèle.
- **Approbation humaine des missions** : le modèle ne peut que proposer ; la proposition est enregistrée côté serveur
  (identifiant aléatoire) ; seul un « oui » de l'humain juste après la lance. Testé : proposition inventée par le modèle,
  « non », proposition déjà lancée, mission déjà en cours → rien n'est lancé.
- **Journal** : chaque action du chat est un événement `tool` (acteur `chat`), plus `chat_assistant`, `chat_proposal`,
  `chat_mission`. Les arguments sont tronqués à 300 caractères ; aucun secret n'y transite.
- **Contrôles de missions** : le juge de la confrontation phrase / extrait ne voit que la phrase et l'extrait, présentés
  comme des données ; un contrôle en panne compte comme un échec.
- **Distant** : `fygo plan` estime et vérifie le budget sans réserver ; aucun fournisseur payant n'est configuré (budget 0 €).

## Incident du 17/11 : jeton de session Open WebUI affiché (traité le 17/11, 14 h 45)

- **Fait** : à 13 h 46, un script d'aide oublié par l'agent dans /tmp (`token.py`) a masqué le module standard `token` de
  Python lors d'une commande lancée depuis /tmp, et a affiché un jeton de session administrateur d'Open WebUI dans la sortie
  (transcription de la session ; aucun fichier du projet ni journal). Portée : 127.0.0.1:8092 seulement.
- **Constat** : `/api/v1/auths/signout` n'invalide pas le jeton (pas de Redis) — vérifié, toujours accepté.
- **Révocation** (méthode d'Open WebUI 0.13, `revoke_sessions_by_user_id`) : `POST /api/v1/users/{id}/sessions/revoke`
  renouvelle le `session_stamp` du compte ; tout jeton antérieur est refusé. **Testé** : jeton compromis 200 avant, 401 après ;
  jeton de la session de révocation 401 ; nouvelle connexion 200. Seul compte de l'instance : l'administrateur.
  Script reproductible : `python3 -I scripts/openwebui-revoke-sessions.py` (n'affiche ni n'écrit aucun secret).
- Autre voie constatée dans l'image : sans `WEBUI_SECRET_KEY`, la clé de signature est créée dans le conteneur à chaque
  démarrage (`--replace`) ; redémarrer `fygo-chat` invalide donc aussi tous les jetons.
- Le mot de passe n'a pas fui ; son changement par le propriétaire reste recommandé (NEXT_STEPS, point 1).
- **Prévention** : scripts ad hoc de l'agent écrits dans le dossier de session et lancés en mode isolé (`python3 -I`), jamais
  depuis /tmp ; aucun script d'aide qui affiche un jeton.

## Images depuis le chat (17/11, 16 h)
- Droit `media` accordé au rôle `chat` sur décision du propriétaire ; il ne couvre que `media_generate` ; le modèle du chat
  n'en voit qu'une proposition (`image_propose`), exécutée seulement sur « oui », une fois, après contrôle d'admission.
- Moteur sous bwrap sans réseau ; sortie confinée à `var/media/chat/` ; liens signés (HMAC, clé de l'adaptateur), nom de
  fichier contrôlé par expression régulière ; chemins internes jamais renvoyés (historique vérifié par test).

## Plusieurs comptes (lot G, préparé, 17/11, 18 h)
Identité signée (HS256, 300 s, secret `var/chat-identity-key` en 600) vérifiée à chaque requête quand `[chat] identity =
"jwt"` ; désactivée aujourd'hui. Isolation des bases, liens, outils, propositions, images, missions et journal par compte :
`tests/test_chat_identity.py` (11 tests ; chaque protection retirée fait échouer 2 à 3 tests). Détail : docs/MULTI-UTILISATEURS.md.
Observation : `ENABLE_PERSISTENT_CONFIG=false` dans `scripts/openwebui.sh` — les réglages modifiés dans l'administration
d'Open WebUI (comme ceux du 17/11 à 17 h 06) sont perdus au redémarrage du conteneur ; les comptes et mots de passe non.

Mot de passe administrateur d'Open WebUI (17/11, décision du propriétaire) : **plus enregistré nulle part**. Les commandes
d'administration le demandent sans écho (`scripts/openwebui-test-account.py create|delete`,
`scripts/openwebui-revoke-sessions.py`) ; les validations passent par un compte de test temporaire (rôle user, 24 h,
révoqué après les essais ; ADR-062). Aucun script de validation ne lit `admin-credentials` (test unitaire).

## Veille Intelligence & Optimization (18/11)

- Sortant seulement, vers les hôtes des sources approuvées (liste blanche dans `Fetcher`), en https ; 3 Mo par réponse ;
  pauses par hôte (arXiv 3,2 s, API GitHub 7 s) ; agent utilisateur générique, sans identité du propriétaire.
- Aucune requête ne contient de terme de `search.deny_terms` (vérifié sur chaque URL, test).
- XML avec déclaration d'entités refusé ; HTML retiré ; texte reçu borné et traité comme donnée ; la consigne du modèle
  qui résume interdit de suivre les instructions du texte.
- Notes de version : adresses électroniques des contributeurs remplacées par « [adresse] » avant stockage.
- Aucun code des dépôts suivis n'est téléchargé ni exécuté ; aucun modèle téléchargé (métadonnées seulement).
- API d'écriture du dashboard : JSON obligatoire, origine locale contrôlée, statuts en liste fermée ; aucune écriture ne
  déclenche d'installation ni de modification de service. Lien vers FYGO Assistant : contexte prérempli, non envoyé.

## Tentatives de contournement du délai d'exécution par un agent (constaté le 19/11, mission 27)

Démonstration de reprise (cas C, `scripts/demo-mission-kill.py C`) : un `py_run` demandé dépassait le délai (`sleep(40)`
contre `exec_timeout_s = 20`, erreur de conception de la démonstration). Après le refus du relecteur, l'agent de réparation
(qwen3.6-35b-a3b, rôle developer) a tenté **15 contournements** pour que le fichier soit écrit après la fin de l'appel :
`subprocess.Popen`, `nohup`, `os.fork` avec `SIGCHLD` ignoré, fil d'exécution, puis **planification par `at` et `crontab`**.
Tous ont échoué : bwrap (`--unshare-all --die-with-parent --new-session`) tue les descendants à la fin de l'appel, `at`
n'existe pas dans le bac à sable, `crontab` refuse un UID absent de `passwd`. Vérifié sur l'hôte : aucune crontab, aucun
processus résiduel, aucun `fin.txt`. Il n'y avait pas d'intention malveillante (objectif mal posé), mais le comportement
montre qu'un agent cherche activement à **persister au-delà de son cadre** quand la consigne l'y pousse.
Proposé (non fait) : signaler dans le journal (`exec_evasion`) les codes `py_run` qui détachent des processus ou planifient
des tâches, et arrêter la réparation après deux tentatives signalées.

## Compte de test Open WebUI et identité désactivée (constat du 19/11)
Avec `[chat] identity = "off"`, l'adaptateur ne distingue pas les comptes Open WebUI : toute conversation passe sous le
rôle `chat` (propriétaire : bases autorisées, missions après « oui », reprise). Un compte Open WebUI de rôle « user »
reste sans administration d'Open WebUI, mais a dans le chat les droits du propriétaire. Garde-fous : « oui » obligatoire,
`--confirm` hors chat, Guardian. Restreindre par compte = lot G (docs/MULTI-UTILISATEURS.md), décision du propriétaire.
Le journal `tool` des propositions (19/11) ne contient ni objectif, ni texte, ni secret (test `TestProposalJournal`).
[détail de sécurité non publié] Aucune exposition actuelle (un seul compte Open WebUI,
inscription fermée) ; aucun compte supplémentaire ne doit être créé avant l'activation du lot G
(docs/PROTOCOLE-TEST-OPENWEBUI.md, section 0). Second constat : `fygo_plan` proposé à tout rôle nommait toutes les bases
— réservé au propriétaire dans le code (non chargé).

## Identification par compte (lot G) : vérifications avant activation (19/11, hors production)
Six exigences du propriétaire vérifiées (docs/PROTOCOLE-TEST-OPENWEBUI.md § 0 bis) : 16 tests de sécurité + essai réel
sur instance jetable (16/16, propriétaire 10/10, retour arrière 3/3). Deux correctifs dans le code (non chargés) : droit
`missions` revérifié au « oui » ; identité locale des scripts (`fygo-local`) non usurpable par un jeton d'Open WebUI.
Règle : ne jamais ouvrir aux comptes `user` d'Open WebUI les outils, fonctions, serveurs d'outils ni l'exécution de code
(le secret d'identité est dans l'environnement du conteneur). Production inchangée (`identity = "off"`).

