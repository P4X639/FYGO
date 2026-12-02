# DECISIONS — journal des décisions d'architecture

Format : contexte → décision → conséquence. Toutes datées du 2026-11-15.

**ADR-001 — Noyau en bibliothèque standard Python, zéro dépendance.**
Le noyau fait ≈ 1 500 lignes ; LangGraph, LiteLLM ou Mem0 apporteraient plus de surface
(mises à jour, chaîne d'approvisionnement, apprentissage pour les agents repreneurs) que
de fonctions utilisées. Décision : stdlib seule, interfaces étroites pour brancher un
composant externe quand une limite mesurée le justifie. Conséquence : installation
nulle, reprise facile ; certaines fonctions restent simples (vecteurs par balayage).

**ADR-002 — Binaires llama.cpp précompilés (b12418, Vulkan) plutôt que compilation.**
`cmake` est absent et demanderait sudo ; le projet publie des builds Ubuntu Vulkan et
ROCm 10.0. Décision : précompilé. Conséquence : pas de correctif local possible sans
installer la chaîne de compilation (commande prête dans SYSTEM_CHANGES).

**ADR-003 — Mode routeur de llama-server au lieu de llama-swap / Lemonade / LiteLLM.**
Le routeur intégré charge les modèles à la demande derrière un port unique, avec
préréglages INI, limite de modèles et veille. Décision : générer le préréglage depuis
`fygo.toml`. Conséquence : un service de moins ; Lemonade reste une option à comparer
sur GPU.

**ADR-004 — Vulkan par défaut, ROCm à mesurer.**
Les mesures tierces se contredisent (RESEARCH.md). Décision : Vulkan tant que des
mesures locales ne disent pas autre chose. Statut : **en attente de mesures GPU**.

**ADR-005 — Modèles initiaux.**
gpt-oss-20b (12 Go, appels d'outils fiables, tient en RAM CPU) comme modèle de travail ;
Qwen3.6-35B-A3B Q4_K_M (22 Go, MoE 3B actifs) comme second modèle GPU pour l'escalade et
la relecture indépendante ; Qwen3-Embedding-0.6B pour la mémoire. Tous Apache-2.0,
dépôts officiels ou quantificateur reconnu, empreintes vérifiées. Écartés pour
l'instant : variantes « abliterated/uncensored » et distillations tierces (provenance),
modèles ~120B (≈ 80 Go : à tenter une fois le GPU validé).

**ADR-006 — SQLite unique pour tout l'état.**
Journal, missions, mémoire (FTS5 + vecteurs en BLOB), mesures, expériences. Sauvegarde
= un fichier. Qdrant / sqlite-vec seulement si le balayage devient trop lent.

**ADR-007 — Evolution par clones Git locaux, pas par worktrees.**
`.git/worktrees` est en lecture seule dans le bac à sable ; un clone dans
`~/experiments` isole mieux (base de données et `var/` distincts). La promotion est une
fusion `--no-ff` depuis le clone ; aucun dépôt distant réseau n'est créé.

**ADR-008 — L'accord humain est un drapeau que l'agent ne passe pas.**
`evolve promote` exige `--approve` ; AGENTS.md interdit à un agent de le passer seul.
C'est une règle de conduite, pas une barrière technique : à durcir (jeton détenu par le
propriétaire) si des agents locaux moins fiables pilotent Evolution.

**ADR-009 — Clé d'API locale pour llama-server.**
Le serveur avertit lui-même : sans clé, CORS ouvert. Une page web visitée sur la machine
pourrait l'appeler. Décision : clé aléatoire dans `var/llm-api-key`.

**ADR-010 — Séparation des permissions contre l'injection.**
Aucun rôle ne cumule accès réseau et écriture/exécution. Le chercheur lit le web, le
développeur exécute ; ils ne communiquent que par du texte résumé dans la mission.

**ADR-011 — Documentation en français, à la racine le strict nécessaire.**
README, CLAUDE, AGENTS, HANDOVER à la racine ; le reste dans `docs/`.

**ADR-012 — Le choix CPU / Vulkan / ROCm est mesuré par modèle, pas configuré.**
Les comparaisons publiées se contredisent et dépendent du modèle et de la longueur de
contexte. Décision : `fygo autotune` mesure et écrit un plan ; le profil par défaut est
`auto`. Critère : latence d'un échange type, qui pondère le traitement de l'invite longue
(là où les backends divergent le plus) et la génération. Un seul build sert tous les
modèles (un seul serveur) : celui qui est le meilleur pour le plus de modèles.
Remplace ADR-004. Limite : la branche GPU n'a été exercée que par des tests unitaires.

**ADR-013 — Réponse vide par raisonnement tronqué : un second essai, puis signalement.**
Observé sur les deux modèles à température 0. Décision : Brain refait un seul essai à
0,7 ; l'évaluation, elle, n'en refait pas (elle mesure le modèle brut) et compte l'échec.

**ADR-014 — Vulkan retenu, ROCm non déployé (mesuré).**
Sur les deux modèles, Vulkan est devant en génération (+4 % et +9 %) et équivalent sur
l'invite ; ROCm exige un conteneur de 6 Go ou une installation administrateur. Décision :
Vulkan partout ; ROCm reste re-mesurable par conteneur à chaque nouvelle version.
Remet à plat l'hypothèse de RESEARCH.md (« ROCm parfois nettement devant ») : non
confirmée ici pour ces modèles et ce build.

**ADR-015 — La marge de VRAM gouverne le chargement des modèles, pas un nombre maximal.**
96 Gio de VRAM pour des modèles de 1 à 63 Go : un plafond en nombre est soit trop
prudent, soit dangereux. Décision : `models_max = 0`, `memory_margin_mib = 16384` ;
llama-server décharge le modèle le moins récemment utilisé quand la marge est entamée.
Non encore éprouvé sous pression mémoire réelle (34 Gio utilisés au maximum à ce jour).

**ADR-016 — Le relecteur juge sur preuves.**
Constat (mission n°2) : un relecteur indépendant qui ne reçoit que le compte rendu
refuse un travail correct. Décision : le relecteur est un agent en lecture seule qui
reçoit le journal des appels d'outils de la mission et peut lire l'espace de travail.

**ADR-017 — Base CPU mesurée avec `-dev none`.**
Un build GPU délègue des opérations au périphérique même avec `-ngl 0`, ce qui fausse
la comparaison. Toute configuration CPU (mesure et préréglage) fixe `device = none`.

**ADR-018 — Évaluer par des tâches d'agent complètes à tests cachés.**
Les suites question-réponse (`core`, `hard`) donnent 18 ou 19 sur 19 à tous les modèles.
Décision : `evals/agentic.json` — dix tâches menées par l'agent développeur dans un
espace de travail neuf, vérifiées après coup par un test que l'agent ne voit pas ;
chaque tâche est prouvée faisable par une solution de référence et prouvée non
triviale (l'état initial échoue) par `evals/build_agentic.py --verify`. Le score
alimente la catégorie `agent`, qui route désormais le rôle développeur. Limite : dix
tâches, un seul passage par modèle — un écart de une tâche n'est pas significatif.

**ADR-019 — Le plafond de modèles chargés revient, à cause de la RAM système.**
Révise ADR-015. Mesuré : avec quatre modèles chargés (82 Gio de VRAM), il ne restait
que 8,8 Gio de RAM système et 4 Gio de swap étaient entamés ; chaque processus de
modèle garde 2 à 8 Gio de RAM hôte, même en veille. Avec 96 Gio réservés au GPU et
30 Gio au système, c'est la RAM système qui limite. Décision : `models_max = 3`
(deux modèles de conversation + embeddings), marge de VRAM conservée en second garde-fou.
Piste pour le propriétaire (BIOS, hors périmètre de l'agent) : réserver moins de VRAM
fixe et laisser le pilote allouer dynamiquement — à étudier, non testé.

**ADR-020 — Qwen3.8-27B écarté après mesure.**
Modèle dense : 11 t/s en génération (contre 54 à 76 pour les MoE), latence type 46 s,
8/10 sur la suite agentique comme les modèles trois à cinq fois plus rapides. Sur ce
matériel, à qualité voisine, les MoE à faible nombre de paramètres actifs l'emportent.

**ADR-021 — Passerelle compatible OpenAI devant le routeur.**
Plutôt que d'écrire une interface de conversation, exposer le routage sous la forme
attendue par les outils existants : `POST /v1/chat/completions` sur le port de
l'interface, modèles `fygo-auto` (qualité) et `fygo-fast` (coût), même clé que le
serveur d'inférence. Diffusion simulée (un seul fragment) : suffisant pour la
compatibilité, pas pour l'affichage progressif.

**ADR-022 — Le code des agents s'exécute avec `python -E -s`, pas `-I`.**
`-I` retire le dossier courant du chemin d'import : un agent ne pouvait pas importer le
module qu'il venait d'écrire. L'isolation repose sur bwrap, pas sur cette option.

**ADR-023 — Deux rattrapages dans la boucle d'agent, chacun limité à une fois.**
Observés sur la suite agentique : (1) le développeur répond en texte sans rien écrire →
une relance explicite ; (2) le modèle émet un appel d'outil mal formé que le serveur
rejette (HTTP 500) → un second tirage à température 0,7.
*Rectifié par l'ADR-031 : le cas (2) était mal diagnostiqué.*

**ADR-024 — Suite agentique à 23 tâches, deux jeux, score = taux de réussite sur tous les essais.**
Dix tâches en un passage ne départageaient rien (±1 tâche = bruit). La suite passe à 23
tâches : `reglage` (a1–a10, celles qui ont servi à durcir la boucle d'agent) et
`controle` (b1–b14 sauf b4, jamais utilisées pour régler quoi que ce soit). `--repeat N`
rejoue chaque tâche ; une passe restreinte (`--split`, `--only`) n'est jamais enregistrée
comme score. Toute modification de la boucle d'agent se juge sur `controle`.

**ADR-025 — Missions : routage par difficulté et une reprise par le modèle le plus fort.**
Le planificateur étiquette chaque étape (`simple` / `complexe`) : simple → modèle le moins
coûteux à qualité proche ; sinon le mieux noté. Si le relecteur rend KO, le modèle le
mieux noté en `agent` reprend le travail avec la critique, puis nouvelle relecture
(`missions.max_repairs`, 1 par défaut). Une seule reprise : au-delà, la décision revient
au propriétaire (`needs_review`).

**ADR-026 — Serveur MCP en stdio, sans dépendance.**
`python3 -m fygo mcp` : JSON-RPC sur stdin/stdout, aucun port ouvert, sept outils (état,
mémoire, question routée, missions, diagnostic). Le SDK MCP officiel n'est pas utilisé :
le protocole utile tient en 130 lignes et le noyau reste sans dépendance.

**ADR-027 — Recherche web par SearXNG local, service séparé.**
SearXNG (AGPL-3.0) tourne non modifié dans un conteneur Podman sans privilège, lié à
127.0.0.1:8888 (service `fygo-search`). FYGO OS ne lui parle qu'en HTTP : aucun code AGPL
dans `fygo/`. L'outil `web_search` (risque `net`, chercheur seulement) refuse tout moteur
non local. `web_fetch` accepte désormais, en plus de la liste d'hôtes, une adresse
retournée par `web_search` pendant la session, à condition qu'elle soit en https et que
l'hôte ne résolve que vers des adresses publiques ; chaque redirection est revalidée.
Conséquence assumée : les requêtes des agents partent vers des moteurs publics (voir SECURITY.md).

**ADR-028 — Un seul emplacement d'inférence par modèle (`parallel = 1`).**
Mesuré : avec les 4 emplacements par défaut, le contexte est partagé (KV unifié) et les
caches des conversations précédentes le saturent → « Context size has been exceeded »
sur des requêtes légitimes (4 occurrences avant détection, dont une mission du
propriétaire). Un emplacement garantit tout le contexte à chaque requête ; les requêtes
simultanées attendent leur tour. À revoir si un usage multi-utilisateur apparaît.

**ADR-029 — Garde-fous de contexte dans la boucle d'agent.**
Mission n°4 : un agent a lu un CSV entier (≈ 13 900 jetons) dans un contexte de 16 384.
Trois mesures : `fs_read` rend 8 000 caractères par appel (`offset` pour la suite) ; avant
chaque appel, les plus anciennes sorties d'outils sont remplacées par un rappel d'une
ligne au-delà de 55 % du contexte ; sur dépassement signalé par le serveur, compaction
forte et un second essai. Le contexte de gpt-oss-20b passe à 32 768.

**ADR-030 — Un espace de travail par mission.**
`var/workspace/mission-<id>` : les agents ne voient plus les fichiers des missions
précédentes (la mission n°4 commençait par lire des restes sans rapport).

**ADR-031 — Les « appels d'outil mal formés » étaient des appels coupés par `max_tokens`.**
Mission n°5 : deux essais échouent au même caractère (6 204) avec « missing closing
quote ». La limite de génération par défaut (2 048 jetons, raisonnement compris) coupait
l'écriture d'un fichier long ; le serveur ne pouvait pas analyser un JSON inachevé. Ce
n'était donc ni une faiblesse de gpt-oss-20b face aux triples guillemets, ni un hasard
de tirage (ADR-023, HANDOVER v0.3.0 : diagnostics erronés, corrigés). Décisions : limite
des agents à 8 192 jetons (`[agents] max_tokens`, plafonnée à la moitié du contexte) ;
sur ce type d'erreur, second essai à limite doublée ; une étape dont le modèle échoue
est reprise par le modèle le mieux noté, et si elle échoue encore elle est notée en
échec pour le relecteur au lieu de faire tomber la mission. Conséquence : tous les
scores agentiques antérieurs sous-estiment les modèles sur les tâches à gros fichiers
(a5 surtout) et ne sont plus comparables aux nouveaux.

**ADR-032 — Deux modèles chargés au plus (`models_max = 2`), au lieu de trois.**
Après la nuit d'évaluations : trois modèles en veille occupent 15 Gio de RAM système,
swap de 8 Gio plein, 7,9 Gio disponibles (`doctor` en échec sur ce point). Les mesures
ne montrant pas de gain de gpt-oss-120b sur les tâches courantes, le couple routé
(Qwen3.6 en qualité, gpt-oss-20b en vitesse) reste chargé et gpt-oss-120b se charge à la
demande en évinçant le moins récemment utilisé. Révise l'ADR-019. Réversible dans `fygo.toml`.

## ADR-033 — Filtre des données sortantes sur la recherche web (2026-11-16)

Contexte : la directive V1.2 autorise la recherche web publique à condition de ne
transmettre aucune donnée personnelle, confidentielle ou sensible. Jusqu'ici seule une
mise en garde documentaire existait.
Décision : le Guardian refuse une requête (ou une adresse composée par l'agent) qui
contient un motif sensible évident ou un terme réservé (`[search] deny_terms`), et les
requêtes de plus de 200 caractères. Le refus est rendu à l'agent, qui peut reformuler.
Limite assumée : filtre de motifs, pas d'analyse de sens. Statut : testé (unitaire).

## ADR-034 — Suite agentique longue, score séparé `agent_long` (2026-11-16)

Contexte : la suite à 23 tâches plafonne vers 90 % et ne départage pas les modèles.
Décision : une seconde suite, `evals/agentic_long.json` (7 tâches : défauts répartis dans un
interpréteur, évolution d'un projet à plusieurs fichiers, moteur de requêtes d'après une
spécification, analyse de trois gros journaux, correctifs au format unifié, ordonnancement,
optimisation sans changer les résultats). Sources lisibles dans `evals/long/<id>/` ; chaque
corrigé est prouvé et chaque état initial échoue (`evals/build_long.py --verify`). 40 appels
d'outils permis. Score enregistré sous `agent_long`, distinct de `agent`, pour ne pas
mélanger deux bancs. Statut : banc testé en réel (c4, gpt-oss-20b) ; passes complètes en cours.

## ADR-035 — Extraction des pages web par trafilatura, hors du noyau (2026-11-16)

Contexte : `web_fetch` nettoyait le HTML par expressions régulières (menus et pieds de page
compris). Directive V1.2 : intégrer de l'open source existant avant d'écrire du spécifique.
Mesure sur deux pages réelles : texte utile 7,6 ko au lieu de 15,2 ko (Wikipédia), titres et
listes conservés, 0,15 s.
Décision : trafilatura (Apache-2.0) dans un environnement virtuel à part, appelé en processus
séparé sous bwrap sans réseau (le HTML est une donnée non fiable) ; repli automatique sur
l'ancien nettoyage si l'extracteur manque ou échoue. Le noyau reste sans dépendance.
Écarté : extracteur maison sur `html.parser` (développement spécifique inutile).
Statut : testé en réel (bwrap actif) ; repli couvert par un test.

## ADR-036 — Ingestion de documents : MarkItDown et pypdf, hors du noyau (2026-11-16)

Contexte : la mémoire ne contenait que des notes ; aucun moyen d'y verser un document.
Options : Docling (MIT, mise en page et tableaux par modèles, plusieurs Go avec torch) ;
MarkItDown (MIT, léger, PDF/DOCX/XLSX/PPTX/HTML) ; pypdf (BSD-3, PDF seul).
Mesure sur un PDF de référence (37 000 caractères) : MarkItDown (pdfminer) rend le texte
**sans aucune espace** ; pypdf et pypdfium2 le rendent correctement (0,2 s).
Décision : MarkItDown pour les formats bureautiques, pypdf pour les PDF, tous deux dans
`~/upstream/venv-tools`, en processus séparé sous bwrap sans réseau, fichier en lecture
seule. Découpage par titres et paragraphes (1 500 caractères), source et rang du morceau
conservés ; un extrait rendu à un agent porte `[doc · fichier #n/N]`. Ré-ingestion
idempotente par empreinte. pypdfium2 écarté (binaires embarqués à licences multiples).
Docling reste à évaluer pour les PDF à tableaux et les documents numérisés (non testé).
Statut : testé en réel (PDF, XLSX, PPTX) ; DOCX non essayé ; aucun PDF numérisé essayé.

## ADR-037 — Veille et sauvegarde planifiées par minuteries systemd utilisateur (2026-11-16)

Contexte : la veille et les sauvegardes n'avaient lieu que lorsqu'un agent y pensait.
Décision : `fygo watch` (versions publiées des briques suivies, dépôts et modèles vus pour
la première fois, rapport daté `var/reports/veille-AAAA-MM-JJ.md`) et `fygo backup` avec
rotation (`[backup] keep = 14`), lancés chaque jour par `fygo-watch.timer` (06 h 15) et
`fygo-backup.timer` (03 h 30). La veille n'installe et ne modifie rien : elle signale.
Requêtes génériques fixées dans `fygo.toml` (aucune donnée du projet ne sort).
Statut : testé en réel (veille lancée par systemd, rapport écrit) ; la rotation est
écrite mais non exercée (moins de 14 sauvegardes) ; déclenchement à l'heure non encore observé.

## ADR-038 — Missions sur dépôt Git : clone, tests comme critère d'arrêt, correctif (2026-11-16)

Contexte : les missions partaient toujours d'un espace vide ; impossible de confier une
évolution d'un projet existant.
Décision : `fygo mission "…" --repo CHEMIN [--tests "commande"]` clone le dépôt en local
(sans lien vers l'origine), donne au développeur `fs_grep` et `tests_run`, et lance la
suite de tests avant chaque relecture : des tests en échec valent refus et déclenchent la
reprise par le modèle le plus fort. Le résultat est un fichier `mission-N.patch` ; le
dépôt d'origine n'est jamais modifié — c'est le propriétaire qui applique le correctif.
Sécurité : `.git` est monté en lecture seule pour tout code exécuté par les agents et
refusé aux outils de fichiers (pas de crochet ni de configuration piégée) ; la commande
de tests est fixée par l'orchestrateur, jamais par l'agent ; tout tourne sous bwrap sans réseau.
Statut : boucle complète testée avec un faux modèle ; isolation, tests et correctif
vérifiés en réel sous bwrap ; **aucune mission réelle avec un vrai modèle pour l'instant**.

## ADR-039 — Evolution : développement d'une expérience par une mission, tests des candidats isolés (2026-11-16)

Contexte : les expériences d'Evolution étaient écrites à la main par l'agent de session.
Les missions sur dépôt (ADR-038) permettent de confier ce développement aux modèles locaux.
Décision : `fygo evolve develop NOM` lance une mission sur un clone de l'expérience ; le
correctif n'est appliqué et commité dans l'expérience que si la suite de tests réussit.
`evolve measure` puis `evolve promote --approve` restent inchangés : **la promotion vers
`main` exige toujours l'accord explicite du propriétaire**, qui lit le correctif.
Conséquence de sécurité : un candidat peut désormais contenir du code écrit par un modèle ;
`evolve measure` lance donc les tests (base et candidat) dans l'isolation du Guardian
(bwrap, sans réseau) dès qu'elle est disponible. Vérifié en réel : la suite complète du
projet (49 tests) réussit dans cette isolation en 26 s.
Limite : un agent pourrait affaiblir un test pour le faire passer ; garde-fous actuels :
consigne, refus d'un candidat ayant moins de tests, relecture humaine avant promotion.
Statut : boucle testée avec un faux modèle ; **jamais exercée avec un vrai modèle**.

## ADR-040 — Docling pour les PDF à tableaux, en option (2026-11-16)

Mesure sur un article public de 15 pages (arXiv 1706.03762), CPU seul :

| Convertisseur | Durée | Mémoire | Titres | Tableaux |
|---|---|---|---|---|
| pypdf 7.1.0 | 0,3 s | négligeable | perdus | lignes de texte à plat |
| Docling 2.150.1 | 27 à 30 s | 2,4 Gio | 28 sections | tableaux Markdown, en-têtes fusionnés restitués |

Décision : pypdf reste le défaut (rapide) ; `fygo ingest --quality` passe les PDF par
Docling (MIT), installé à part (`~/upstream/venv-docling`, 1,8 Go, torch CPU ; modèles
dans `~/models/docling/hf`, 0,5 Go), exécuté sous bwrap sans réseau et hors ligne.
Les titres restitués améliorent le découpage (chaque morceau porte sa section).
Non testé : PDF numérisé (reconnaissance de caractères), accélération par GPU.
Piège : au premier lancement Docling télécharge ses modèles (huggingface.co, modelscope.cn) ;
un téléchargement incomplet donne un document **tronqué sans erreur** (vu : 17 000 caractères
au lieu de 49 000). Vérifier la longueur du premier résultat.

## ADR-041 — Réflexion bornée et rattrapages de la boucle d'agent (2026-11-16)

Constat (suite longue, journal des appels) : Qwen3.6 consommait ses 8 192 jetons de génération
en réflexion, deux fois de suite (second essai du routeur compris), puis la tâche se terminait
sans aucun fichier — 143 s perdues par appel. C'est la première cause de ses échecs sur c3 et c5.
Décisions :
- `[llm_server] reasoning_budget = 3072` (option `--reasoning-budget` de llama-server, avec un
  message de fin de budget invitant à agir) pour tous les modèles de conversation ;
- dans la boucle d'agent : relance explicite quand une réponse est vide pour cause de limite
  atteinte (2 fois au plus) ; rattrapage d'un appel d'outil coupé (consigne d'écrire en morceaux,
  `fs_write` avec `append`) ; outil `fs_edit` ; refus d'un texte de correctif écrit à la place du code.
Vérification réelle (Qwen3.6, c3 et c5, un essai) : plus aucune réponse tronquée (52 appels,
3 693 jetons générés au plus), 23 et 33 appels d'outils au lieu de 4 et 2, fichiers écrits et
testés — **mais les deux tâches échouent encore**, cette fois sur le fond (cas de la
spécification non couverts). Le comportement est corrigé ; le gain de score reste à mesurer
sur la suite complète.
Risque : un budget trop court peut dégrader les tâches de pur raisonnement (suites `core` et
`hard` à repasser). Statut : comportement vérifié en réel ; effet sur les scores non mesuré.

## ADR-042 — Appel d'outil invalide : c'est l'historique qui empoisonnait les requêtes suivantes (2026-11-16)

Constat : sur la seconde passe longue, les erreurs « Failed to parse tool call arguments »
arrivent par six **à la même seconde et à la même colonne**. Le serveur ne génère donc rien :
il rejette la requête en relisant l'historique, où notre boucle avait laissé un appel d'outil
aux arguments coupés. Toutes les relances (limite doublée d'ADR-031, consigne de découper
d'ADR-041) étaient vouées à l'échec, puisqu'elles renvoyaient le même historique.
Décision : un appel dont les arguments ne sont pas du JSON valide est neutralisé dans
l'historique (`{}`) et le modèle reçoit l'explication et la consigne de faire plus court.
Portée : cela complète ADR-031 (la limite de génération reste la cause première de la coupure)
et corrige ADR-041 sur ce point. Statut : testé avec un faux modèle ; effet réel à mesurer.

## ADR-043 — Dashboard architectural : tout est relu sur le système à chaque appel (2026-11-16)

Exigence du propriétaire : aucune information statique ou simulée. Décision : `fygo/dashboard.py`
ne garde aucun inventaire ; chaque appel de `/api/dashboard` relit le code (modules et imports par
`ast`), la configuration, le journal SQLite, systemd, /proc et /sys, les métadonnées des paquets
installés, Podman, Git et les documents (DECISIONS, ROADMAP, V0.1, LICENSES). La seule chose
écrite en dur est la mise en page. La maturité affichée vient de docs/V0.1.md et est mise en
regard de l'usage compté dans le journal, pour qu'une déclaration sans usage se voie.
Pas de bibliothèque graphique : SVG et CSS écrits à la main, cohérent avec ADR-001 et sans
chargement externe (la page fonctionne hors ligne). Coût mesuré : 0,16 s par appel.
Limites : pas d'historique des ressources (valeurs instantanées) ; une licence absente de
docs/LICENSES.md s'affiche « non consignée » plutôt que d'être devinée.
Statut : données vérifiées en réel ; rendu vérifié par capture dans Firefox sans affichage ;
jamais regardé par un humain.

## ADR-044 — Bases de connaissances : RAG hybride dans SQLite, reclassement local (2026-11-16)

**Contexte.** La V0.2 demande un vrai RAG : bases multiples cloisonnées, citations exactes, mise à jour incrémentale.
**Décision.** `fygo/knowledge.py` : FTS5 (BM25) + embeddings locaux normalisés (Qwen3-Embedding-0.6B), fusion RRF,
reclassement par Qwen3-Reranker-0.6B servi par llama-server (`/v1/rerank`). Doublons écartés par empreinte du texte,
documents remplacés quand leur sha256 change, renvois `[base · document #n/N]` contrôlés dans la réponse. L'accès des
agents passe par l'outil `kb_search` du Guardian, avec une liste de bases par rôle (`[knowledge.access]`).
**Mesure.** 31 questions, 3 bases, 6 273 extraits : rappel au premier rang 0,86 (lexical), 1,0 (sémantique),
0,93 (hybride), 0,96 (hybride + reclassement) ; réponses exactes 12/28 sans RAG, 26/28 avec ; 0 citation invalide.
**Limites.** La métrique au niveau du document est facile (le sémantique seul la sature) ; le reclassement coûte
0,7 s par requête. sqlite-vec mesuré (4,5 ms contre 40,7 ms) et **non retenu** à cette échelle : le reclassement domine.

## ADR-045 — Skills au format ouvert Agent Skills, exécutés isolés (2026-11-16)

**Décision.** Un skill est un dossier `skills/<nom>/SKILL.md` au format Agent Skills ; les extensions de FYGO vivent
dans `metadata` (version, étapes pre / post / validate, rôles, mots-clés). Les scripts lisent du JSON sur l'entrée
standard et tournent sous bwrap sans réseau. Sélection automatique : similarité d'embedding + mots-clés, plancher 0,6
(mesuré : la similarité de fond entre deux textes sans rapport vaut 0,52 à 0,63). Un skill n'accorde **jamais** de droit :
il ajoute des consignes ou transforme un texte ; les droits restent ceux du rôle.
**Conséquence.** Dix skills livrés, chacun avec ses cas de test (`fygo skills test`).

## ADR-046 — Pipelines déclaratifs autour de l'inférence (2026-11-16)

**Décision.** `pipelines/*.toml` : prétraitement → RAG → exécution (conversation, mission ou aucune) → post-traitement →
validation, une reprise si la validation trouve des défauts. La table de correspondance d'une anonymisation reste en
mémoire du processus (champ `private`, jamais journalisé) et sert à restaurer les valeurs dans la réponse.
**Vérifié en réel.** `confidentiel` : le modèle n'a vu que des jetons ; `reponse-sourcee` : citations validées.
**Limite.** L'anonymisation ne reconnaît pas un nom propre qu'on ne lui fournit pas.

## ADR-047 — Client MCP sous contrôle du Guardian (2026-11-16)

**Décision.** `fygo/mcp_client.py` (stdio, protocole 2025-06-18) : chaque serveur externe est déclaré dans
`[mcp.servers.*]`, lancé sous bwrap (sans réseau par défaut), avec liste d'outils autorisés et liste de rôles.
La description et le schéma de chaque outil sont épinglés par empreinte : un changement bloque l'outil jusqu'à
`fygo mcp-client pin` (parade au « rug pull »). Descriptions et résultats sont analysés pour des consignes injectées ;
les paramètres sont validés contre le schéma avant l'appel. Les résultats sont présentés au modèle comme des données.
**Vérifié en réel** avec les serveurs de référence `time` et `git` : appel autorisé, outil refusé, paramètre invalide.

## ADR-048 — Agents dynamiques : rôles spécialisés, parallélisme, délibération (2026-11-16)

**Décision.** Huit rôles s'ajoutent (documentaliste, analyste, expert, testeur, vérificateur, sécurité, superviseur,
évolution), chacun avec ses droits dans `[guardian.roles]`. Le planificateur choisit parmi les rôles déclarés. Des
étapes de collecte consécutives marquées `parallel` s'exécutent ensemble sur des modèles **différents** (chaque modèle
chargé a son emplacement d'inférence). `Orchestrator.panel` : deux modèles répondent, se critiquent, un troisième
arbitre et consigne les désaccords. Le rôle de l'appel en cours est porté par fil d'exécution dans le Guardian.
**Constaté.** Mission n°12 : deux étapes en parallèle en 105 s sur deux modèles. Elle a aussi révélé que le Guardian
propre à une mission n'héritait ni des bases, ni des skills, ni du registre MCP — corrigé (`Guardian.child`).

## ADR-049 — Orchestration hybride et budgets : distant simulé, budget zéro (2026-11-16)

**Décision.** `[brain] mode` : offline, local-only (défaut), local-first, hybrid, cloud-first. Un modèle distant n'est
jamais choisi par le routage ordinaire : il n'intervient que par escalade ou pour les rôles listés, jamais sur un appel
marqué confidentiel, et toujours après réservation au gestionnaire de budgets (`fygo/budget.py`). Réservation atomique
(verrou + transaction), plafonds en euros, jetons et requêtes par jour / semaine / mois, globaux et par fournisseur,
modèle, agent, mission. Refus = repli sur le local. Les plafonds ne se lisent que dans `fygo.toml`, hors de portée des
agents. Budget livré : **0 €**, donc tout appel payant est refusé.
**Simulé.** Aucun fournisseur réel n'est branché. `fygo/simprovider.py` est un faux service local dont les réponses
commencent par « [SIMULATION] » et dont les prix sont fictifs ; il sert aux tests et aux démonstrations.

## ADR-050 — Adaptation : LoRA par PEFT sur CPU, hors noyau (2026-11-16)

**Contexte.** Unsloth et QLoRA (bitsandbytes) supposent CUDA ; aucune roue PyTorch ROCm n'est validée pour ce GPU.
**Décision.** Chaîne hors noyau dans `~/upstream/venv-lora` (PyTorch CPU, Transformers, PEFT), scripts dans `adapt/`,
registre dans `fygo/adaptation.py` (modèle de base, jeu de données, licence, mesures, empreinte du GGUF, état).
Un adaptateur s'inscrit désactivé. Mesures : docs/BENCHMARKS.md.

## ADR-051 — FYGO Creative : stable-diffusion.cpp sur Vulkan comme premier moteur (2026-11-17)

**Contexte.** Extension secondaire de la V1.4. ComfyUI, Diffusers et InvokeAI passent par PyTorch, donc par ROCm, dont la
stabilité sur ce GPU n'est pas vérifiée ici. stable-diffusion.cpp partage la pile ggml / Vulkan déjà validée pour les LLM
et publie un binaire pour Ubuntu 26.04.
**Décision.** Un module `fygo/creative.py` à interface unique (`generate(task, …)`), des moteurs déclarés comme des
programmes locaux lancés isolés, des modèles déclarés avec tâches, licence et fichiers. Premier moteur : sd.cpp Vulkan.
Poids sous Apache-2.0 seulement ; HunyuanVideo et les variantes non commerciales de FLUX écartés. Aucun fournisseur distant.
**Mesuré.** Image 1024² en 34,5 s (Z-Image Turbo) ; vidéo de 33 images en 102 s (Wan 2.1 1.3B), qualité limitée.
**Limites.** Pas d'arbitrage de mémoire GPU avec llama-server ; un seul moteur ; une seule exécution par mesure.
ComfyUI reste la voie à étudier pour les workflows complexes et la vidéo de qualité (service séparé, GPL-3.0).

## ADR-052 — Interface de chat : Open WebUI derrière un adaptateur, RAG du noyau inchangé (2026-11-17)

**Contexte.** Directive complémentaire : une interface conversationnelle open source sur les quatre bases existantes, sans
seconde plateforme RAG, sans modifier le noyau. Open WebUI, LibreChat et quatre alternatives comparés (docs/CHAT.md).
**Décision.** Open WebUI v0.13.3 (image « slim » épinglée) en conteneur Podman sans privilège, toutes ses fonctions
propres (RAG, Ollama, recherche web, images, code, mémoires) désactivées. Entre lui et FYGO, un adaptateur
compatible OpenAI (`chat/adapter.py`, hors du paquet `fygo/`) qui appelle `Knowledge.search`, la passerelle et
`Guardian.kb_allowed("chat")`. Une base = une entrée du sélecteur de modèles ; plusieurs bases par `@base`.
Les sources sont des liens signés vers l'extrait exact. L'interface ne reçoit que la clé de l'adaptateur.
**Écarté.** LibreChat (MongoDB, Meilisearch, pgvector, cinq services ; son RAG ferait doublon) ; AnythingLLM (plateforme
RAG à part entière) ; écrire une interface maison (contraire à la directive).
**Limites.** Licence d'Open WebUI à clause de marque (pas de renommage au-delà de 50 utilisateurs). La consigne de réponse
est recopiée de `Knowledge.answer` (le noyau ne l'exporte pas) : à tenir alignée. Un administrateur de l'interface peut
réactiver ses fonctions propres depuis ses réglages. Le conteneur garde un accès réseau sortant (mode hors ligne et
télémétrie coupés par configuration, pas par le réseau). Mise en service : faite le 17/11 à la demande du propriétaire
(« finaliser l'intégration »), inscriptions fermées et compte administrateur créé d'emblée.

## ADR-053 — Sous-système RAG rendu visible dans le dashboard, à partir du code (2026-11-17)

**Contexte.** Consigne du propriétaire : le RAG n'apparaît pas comme tel dans le graphe d'architecture. Il est réparti entre
`knowledge` et `ingest`, et ses liens avec `brain`, `store`, `guardian` passent par des objets injectés : le graphe des
imports ne les montre pas (`knowledge` n'importe que `ingest`).
**Décision.** Pas de nouveau module ni de réécriture du moteur. `fygo/dashboard.py` gagne `rag(system)` : huit étapes
(sources → ingestion → indexation → recherche → reranking → contexte → LLM → réponse sourcée) dont **seuls l'ordre et
l'intitulé sont écrits** ; chaque étape nomme les fonctions qui la réalisent et les appels qui la relient, et `rag()`
vérifie à chaque lecture, par `ast`, que ces fonctions existent et s'appellent bien (sinon « écart » affiché en rouge).
Composants lus dans la configuration et le code (modèles d'embedding et de reranking disponibles, tokeniseur FTS5,
constante RRF, budget de contexte, plafond de jetons), usage lu dans le journal (`chat_rag`, `kb_add`, `kb_search`),
mesures lues dans `var/rag-eval.json` et `var/chat-validation.json`, état déclaré lu dans docs/V0.2.md. Les appelants
(`guardian`, `mcp`, `pipeline`, CLI, chat) sont repérés dans le code ; les liens par injection sont tracés en
pointillés. Dans le graphe : bouton « Mettre en évidence le RAG » et « Regrouper le RAG » (nœud dépliable au clic).
**Écarté.** Un schéma statique (contraire à la directive : rien de non lu sur le système) ; ajouter des imports artificiels
pour faire apparaître les liens.
**Limites.** La correspondance étape → fonctions reste une liste écrite à la main : elle est vérifiée, pas déduite. Les
évaluations affichées sont les dernières enregistrées, pas une mesure en direct.

## ADR-054 — Contrôles indépendants des livrables : le relecteur ne valide plus seul (2026-11-17)

**Contexte.** Missions n°18 et 19 : le relecteur LLM a validé un renvoi Web à la place d'un extrait exigé et un contresens
(« fonctions pures comme time() »), et n'a pas repéré un fichier mal nommé. Consigne V0.7 : « un rapport ne doit jamais être
déclaré valide uniquement parce qu'un autre agent affirme qu'il l'est ».
**Décision.** `fygo/checks.py`, appelé par l'orchestrateur avant la relecture : exigences lues dans la consigne sans modèle
(fichiers à produire, longueur, rubriques, nombres, bases nommées, renvois exigés, chiffres sourcés), vérifiées dans les
fichiers ; renvois résolus dans la base (et, pendant la mission, parmi ceux que kb_search a réellement fournis) ; chaque
phrase citée confrontée au texte de son extrait par un modèle qui n'a rien écrit (ÉTAYÉE / NON ÉTAYÉE / CONTREDITE). Un échec
bloquant interdit `done` quel que soit le relecteur, et nourrit la reprise. `fygo mission --verify ID` rejoue les contrôles
a posteriori. Un contrôle qui ne sait pas lire rend « non vérifiable », jamais « réussi » ; un contrôle en panne vaut échec.
**Écarté.** Un second relecteur LLM (même faiblesse) ; une bibliothèque de vérification de faits (dépendance lourde, modèles
anglais) ; un format de livrable imposé (les consignes sont libres).
**Limites.** Lecture heuristique des consignes françaises (formes reconnues : tests de non-régression) ; la confrontation
phrase / extrait dépend du jugement d'un modèle local (8 phrases au plus par mission) ; une consigne impossible (trois
commits demandés, un seul dans le dépôt : mission n°14) est signalée comme un échec, à trancher par un humain.

## ADR-055 — FYGO Assistant : les actions du chat passent par FYGO, pas par les outils d'Open WebUI (2026-11-17)

**Contexte.** Consigne V0.7 : depuis le chat, demander l'exécution d'un agent, d'un skill ou d'un outil autorisé, sans
connaître les commandes. Open WebUI sait exécuter des outils (fonctions Python de son espace de travail, serveurs d'outils
OpenAPI, MCP).
**Décision.** Un modèle de plus dans l'adaptateur, `fygo-assistant[/modèle]` (`chat/assistant.py`) : boucle d'outils courte
d'un modèle local, outils de FYGO exécutés côté FYGO avec le rôle `chat` (`[guardian.roles] chat = ["kb", "mcp"]`, listes
blanches pour skills et pipelines), journalisés comme ceux des agents, listés sous chaque réponse. Les missions ne sont que
**proposées** ; l'adaptateur les lance sur un « oui » de l'humain qui suit une proposition enregistrée côté serveur.
**Écarté.** Les outils d'Open WebUI : leur exécution se ferait dans l'interface (un administrateur de l'interface peut
les modifier), hors du journal et des refus de Guardian, et il faudrait ouvrir au conteneur l'accès à un autre port.
Le serveur MCP de FYGO branché sur Open WebUI : même objection, et transport stdio seulement.
**Limites.** Le choix d'outil dépend du modèle (9/10 puis 10/10 après précision de la consigne) ; il ne peut pas dépasser les
droits du rôle. Les missions lancées depuis le chat tournent dans le processus de l'adaptateur.

## ADR-056 — Orchestrateur unifié : la décision expliquée avant d'être prise (`fygo plan`) (2026-11-17)

**Contexte.** Consigne V0.7 : un orchestrateur qui connaît modèles, fournisseurs, agents, skills, MCP, pipelines et ressources
et route selon qualité, latence, ressources et coût, le local par défaut. Ces règles existaient, éparses : `Brain.pick`,
`Brain.remote_allowed`, `Budget`, `Skills.select`, `Pipelines.auto`, `Guardian.tools_for`.
**Décision.** Pas de second routeur : `fygo/plan.py` appelle ces règles et rend, sans rien exécuter, la forme d'exécution
(conversation, RAG, pipeline confidentiel, recherche, mission), le modèle retenu et pourquoi (qualité mesurée, coût = latence
mesurée), les bases pertinentes (recherche réelle), skills, rôles et leurs outils, ressources libres, et pour chaque modèle
distant : autorisé par le mode ? refusé par le budget ? (estimation, sans réservation). CLI `fygo plan`, outil `fygo_plan` de
l'assistant.
**Écarté.** LiteLLM ou un routeur sémantique (doublon de Brain et du budget, dépendance) ; laisser un LLM choisir les
ressources (non reproductible).
**Limites.** La forme d'exécution est déduite d'indices lexicaux (repli : conversation) ; elle conseille, elle ne lance rien.

## ADR-057 — Une seule source de version, relue à chaque appel ; stable et développement distingués (2026-11-17)

**Constat.** Le dashboard affichait « Version 0.6.0 » après les livraisons de la V0.7 : le numéro venait de
`fygo/__init__.py` (`__version__`), importé une fois au démarrage du processus ; aucune étiquette Git ne portait ce numéro
(la 0.6.0 était étiquetée `fygo-os-v0.2-pre`) ; rien ne distinguait le stable du développement.
**Décision.** `fygo/__init__.py` reste le seul endroit où l'on écrit les numéros : `__version__` (stable publiée) et
`__development__` (en cours). `fygo/version.py` les relit à chaque appel, avec Git : étiquette `v<stable>` (ou l'ancienne
étiquette équivalente), commits non publiés depuis, arbre modifié, commit et date. Canal « stable » seulement sur le commit
étiqueté, arbre propre ; sinon « développement ». Libellé unique utilisé par le dashboard, `/api/version` et
`/api/status`, la CLI `fygo version`, l'adaptateur du chat (`/version`, catalogue de l'assistant), le serveur MCP
(`0.6.0+dev0.7.<commit>`), et contrôlé par `fygo release-check` (critère 11 : étiquette présente, sections du CHANGELOG).
Étiquette `v0.6.0` posée sur le commit déjà publié de `fygo-os-v0.2-pre` (rien d'autre ne bouge).
**Publier une version** : mettre `__version__` au nouveau numéro et `__development__` à la suivante (ou ""), titrer la
section du CHANGELOG, commiter, `git tag -a v<numéro>`. L'affichage suit sans redémarrage ni autre fichier à modifier.
**Écarté.** `setuptools-scm` ou `versioneer` (dépendance et empaquetage inutiles ici) ; un fichier `VERSION` de plus.

## ADR-058 — Missions du chat dans une unité systemd à part ; interruption détectée, reprise sur confirmation (2026-11-17)

**Constat.** Une mission lancée depuis le chat tournait dans un fil de l'adaptateur : tout redémarrage de l'adaptateur la
tuait, et elle restait `running` pour toujours, ce qui bloquait ensuite tout lancement depuis le chat. Par ailleurs
`fygo-chat.service` déclarait `Requires=fygo-chat-adapter.service` : redémarrer l'adaptateur redémarrait Open WebUI
(coupure de 3 s, observée le 17/11 à 13 h 39).
**Décision.** (1) Sur « oui », l'adaptateur lance `python3 -m fygo mission …` dans une unité transitoire
`systemd-run --user` (`fygo-mission-p-…`, sans privilège, `--collect`) ; repli sur le fil d'exécution sans systemd ;
les tests forcent le fil (`FYGO_CHAT_MISSIONS=thread`). (2) Une mission `running` est « interrompue » si son unité
n'est plus active, ou, sans unité connue, sans événement depuis 30 min ; elle ne bloque plus les lancements.
(3) Outil `mission_resume` : la reprise (`Orchestrator.resume`, existante) est **proposée**, lancée seulement sur « oui ».
(4) Une erreur du modèle pendant une réponse est dite à l'utilisateur, avec la liste des actions déjà faites ; journal
`chat_error`. (5) `fygo-chat.service` : `Wants=` au lieu de `Requires=`.
**Écarté.** Une file de travaux (Celery, RQ…) : dépendance et service de plus pour une mission à la fois.

## ADR-059 — Images depuis le chat : droit Guardian, confirmation, admission GPU au moment de générer (2026-11-17)

**Décision.** Pas de nouvelle voie d'exécution : le chat appelle l'outil Guardian existant `media_generate` sous le rôle
`chat` ; sans le droit `media` (état actuel), l'outil n'est ni proposé ni exécuté. La génération n'a lieu qu'au « oui »
de l'utilisateur, sur une proposition enregistrée côté serveur (même mécanisme que les missions, ADR-055). Contrôle
d'admission en lecture seule (`Creative.admission`) au moment de générer : mémoire GPU et RAM ≥ besoin + marge, pas de
mesure en cours, pas d'autre génération ; refus motivé sinon. Les missions gardent leur comportement (pas d'admission
imposée à `generate`, pour ne rien régresser).
**Écarté.** Décharger d'office les modèles du LLM pour faire de la place : utile quand la mémoire manque, mais
interromprait les conversations ; à mesurer en V0.8 (docs/V0.8.md, lot 3) si l'admission refuse souvent.
Mise à jour (17/11, 16 h) : activé par le propriétaire (`chat = ["kb", "mcp", "media"]`) ; format, cadrage, résolution et
modèle au choix, contrôlés avant la confirmation ; outil Guardian `media_generate` : paramètre `model` facultatif ajouté.

## ADR-060 — Plusieurs comptes dans FYGO Chat : identité signée d'Open WebUI, rôle Guardian par compte (2026-11-17)

**Contexte.** Lot G de la V0.8. Open WebUI isole déjà les conversations et filtre les modèles par droits ; FYGO doit
isoler ce qu'il sert lui-même : bases, extraits, outils, propositions, images, missions, journal.
**Décision.** Open WebUI transmet l'utilisateur dans un jeton HS256 signé (`FORWARD_USER_INFO_HEADER_JWT_SECRET`, 300 s)
— pas dans de simples en-têtes, falsifiables par quiconque détient la clé de l'adaptateur. L'adaptateur le vérifie
(bibliothèque standard), associe le courriel à un **rôle Guardian de chat** (`[chat.users]`) et applique les droits
existants (`[guardian.roles]`, `[knowledge.access]`) : pas de second système de droits. Garde-fous dans le code : rôle
préfixé `chat`, risques de chat seulement, `[knowledge.access]` explicite. Outils non proposés = non exécutables.
Propositions liées au compte ; liens d'extraits signés avec le rôle. Désactivé par défaut (`identity = "off"`).
**Écarté.** En-têtes `X-OpenWebUI-User-*` non signés ; une instance d'adaptateur par compte (lourd, ne passe pas à
l'échelle) ; les groupes d'Open WebUI comme source des droits FYGO (absents du jeton ; une seule source : fygo.toml).

## ADR-061 — FYGO s'explique lui-même : base fygo-docs, documentation fournie d'office à l'assistant (2026-11-17)

**Contexte.** Le chat ne savait pas expliquer FYGO (documentation non indexée, procédures non écrites) ; l'assistant
inventait une procédure plausible. **Décision.** Pas de nouveau composant : une base RAG de plus (`fygo-docs`), construite
depuis une liste explicite de fichiers vérifiés, avec contrôle de secrets bloquant ; un guide d'administration dont les
commandes sont exécutées par un vérificateur ; une référence générée depuis le code. Dans l'assistant : extraits de
fygo-docs fournis d'office quand le reclassement les juge pertinents (≥ 0,5), et consigne « documentation seulement ».
Mesuré : 11 / 12 contre 10 / 12 (consigne seule) ; renvois 12 / 12 contre 11 / 12 ; témoins intacts ; RAG inchangé
sur les 28 questions de référence. **Écarté.** Indexer tout `docs/` (journaux et notes de travail : bruit, informations
internes) ; une règle de mots-clés pour détecter « question sur FYGO » (fragile) — le seuil de reclassement en tient lieu.
**Droits.** fygo-docs suit `[knowledge.access]` comme toute base (lot G : à déclarer explicitement par rôle).

## ADR-062 — Valider par Open WebUI avec un compte technique temporaire, sans mot de passe enregistré (2026-11-17)

**Contexte.** Le propriétaire refuse d'enregistrer son mot de passe administrateur en clair ; les validations réelles en
dépendaient (`admin-credentials`). **Décision.** Un compte de test temporaire, rôle « user », lecture des seules fiches
FYGO, mot de passe aléatoire en 600, 24 h. L'autorité d'administrateur n'intervient qu'à la création et à la suppression,
par saisie sans écho dans le terminal du propriétaire. La révocation se fait sans droit d'administrateur : un changement
de mot de passe vers une valeur jetée renouvelle le `session_stamp` (Open WebUI 0.13.3) et invalide tous les jetons du
compte. **Écarté.** Créer le compte en écrivant directement dans la base d'Open WebUI (contournement de son contrôle
d'accès) ; l'authentification par en-tête de confiance (n'importe quel processus local pourrait se faire passer pour
l'administrateur) ; un jeton d'API permanent (secret durable). **Limite.** Le compte de test n'a pas d'identité FYGO propre
(lot G non activé) : côté FYGO, il a le rôle `chat`, comme l'interface aujourd'hui.

## ADR-063 — FYGO Intelligence & Optimization : module du noyau, base séparée, aucune action automatique (2026-11-18)

**Contexte.** Le propriétaire veut une veille quotidienne (actualité IA, innovations, versions, modèles, publications) et
des recommandations d'optimisation explicables, consultables depuis le dashboard. **Décision.** Un paquet `fygo/intel/`
sans dépendance nouvelle (bibliothèque standard : urllib, ElementTree, sqlite3) ; base `var/intel.db` séparée de
`var/fygo.db` et des bases RAG privées ; pages servies par `fygo-ui` (aucun nouveau service réseau) ; deux minuteries
utilisateur (6 h 15 sans GPU, 7 h et 9 h avec résumés si le modèle est libre). Chaque critère du score porte sa nature de
preuve ; inconnu = 0 avec couverture affichée ; un gain n'est « confirmé » que par une mesure locale (banc lot D). Les
décisions du propriétaire (adopter, rejeter, reporter) sont mémorisées et **n'exécutent rien**. **Écarté.** Un agrégateur
existant (FreshRSS, Miniflux : un service et une base de plus pour 14 flux ; à reconsidérer si les flux se multiplient) ;
l'API GitHub pour les versions (quota de 60 requêtes / h sans jeton, alors que les flux Atom des versions n'en ont pas) ;
une base RAG `veille-ia` dès maintenant (elle entrerait dans la sélection automatique du chat ; exclusion à faire d'abord
dans l'adaptateur, service stable). **Sécurité.** Hôtes en liste blanche, https, 3 Mo par réponse, XML à entités refusé,
texte reçu nettoyé et traité comme donnée (consigne explicite au modèle des résumés), `search.deny_terms` vérifié sur
chaque URL, aucun code des dépôts suivis téléchargé ni exécuté ; écritures de l'API en JSON avec contrôle d'origine.

## ADR-064 — Base veille-ia hors choix automatique ; décider des mises à jour sur des écarts au-delà du bruit (2026-11-18)

**Contexte.** La veille collecte du contenu public non vérifié. Le propriétaire veut une base RAG qui le conserve avec
sources et dates, sans mélange avec les bases documentaires privées, et des décisions fondées sur des mesures fiables.

**Décision.**
1. La base `veille-ia` est une base FYGO Knowledge ordinaire (aucune seconde plateforme RAG), alimentée par une phase
   « base » de la veille, un document par élément avec sa provenance. `[knowledge] auto_exclude` la retire de tout
   choix automatique (chat, kb_search, MCP) : elle ne sert que nommée. Le versement est refusé si l'exclusion manque.
2. Un banc « complet » (consignes avec long contexte, 33 questions de qualité, 43 questions RAG, 5 répétitions,
   statistiques avec intervalle de confiance) et une comparaison qui ne déclare un gain ou une perte qu'avec des
   intervalles disjoints et un écart ≥ 3 % ; qualité et RAG : test exact de McNemar sur les questions appariées, p < 0,05 (amendé le 18/11 :
   la règle initiale « plus d'une question d'écart » déclarait une perte entre deux exécutions du même binaire).
3. Nouvelle version de llama.cpp : référence et candidat mesurés dans le **même cadre** (instance d'essai, même commande
   que fygo-llm, port 8085), jamais à la place de la production.

**Conséquences.** Une mise à jour n'est proposée que sur un verdict mesuré ; les notes de version restent des
« affirmations des auteurs ». Un essai coûte environ 30 min de GPU par modèle.

## ADR-065 — Page « Découvrir FYGO » : présentation et aide lues aux sources, sans rien inventer (2026-11-18)

**Contexte.** Le propriétaire veut une page permanente pour un nouvel arrivant : fiche d'identité, présentation,
objectifs, histoire, architecture, guide, développement et open source, feuille de route, aide. Exigence : données
réelles, aucun statut planifié présenté comme opérationnel, aucun dépôt distant ni licence inventés, aucun secret.

**Décision.**
1. Page `/dashboard/decouvrir` du service d'interface existant (aucun nouveau service), deux sources : `/api/dashboard`
   (modules, modèles, bases, composants et licences, maturité, feuille de route — déjà vérifiés) et `/api/discover`
   (`fygo/discover.py`) : version (`fygo/version.py`), Git en lecture seule (branche, commits, étiquettes, commits par jour,
   commits cosignés par l'assistant), versions de docs/CHANGELOG.md, directives datées de CLAUDE.md, docs/GUIDE.md et
   docs/FAQ.md découpés par titres, état des fonctions de docs/V0.2.md.
2. Dépôt distant et licence de FYGO : `[project] git_remote` et `[project] license`, vides par défaut → « Non renseigné »,
   « Non définie ». Ce sont des informations : aucune commande de publication n'existe ni n'est prévue.
3. Documents consultables et recherche : la base `fygo-docs` seulement (filtrée contre les secrets à l'indexation par
   `scripts/kb-fygo-docs.py`) ; tout autre nom est refusé (404). Rendu Markdown par nœuds DOM, jamais de HTML injecté.
4. « Demander à FYGO » : ouvre FYGO Assistant avec la rubrique en contexte et la consigne de répondre par `kb_search`
   dans `fygo-docs` en citant ; la question part seulement quand l'utilisateur l'envoie.
5. Commandes du guide vérifiées par exécution (`scripts/check-admin-guide.py docs/GUIDE.md`) ; page vérifiée dans
   Firefox (`scripts/verify-discover-page.py`, 27 contrôles, bureau et 390 px).

**Conséquences.** La page vieillit avec le système sans retouche ; le texte de présentation (sections 1, 2, 4) est
rédigé et doit être relu par le propriétaire. Retour arrière : retirer les routes de `fygo/web.py`.


## ADR-066 — Requête bilingue (double requête FR + EN) : composant expérimental, adoption soumise au propriétaire (2026-11-18)

**Contexte.** Les pertes de récupération sur v2 viennent surtout de questions françaises posées sur des documents
anglais. Doubler la requête par sa traduction anglaise fait passer recall@6 de 95 à 106 sur 120 (p = 0,003), sans
régression sur v1. Le propriétaire a demandé d'en mesurer le coût, la robustesse et l'effet sur les réponses avant toute
adoption.

**Décision.**
1. **Double requête plutôt qu'anglais seul.** Le rappel est équivalent, mais l'anglais seul déclasse la base française
   fygo-docs au rang 1 (−7 premières places contre −1) et produit moins de citations porteuses.
2. **Composant expérimental hors production** (`evals/bilingual.py`) :
   - détection de langue sans dépendance, le doute étant traité comme du français ;
   - cache SQLite persistant ;
   - gpt-oss-20b (le modèle de réponse du chat, donc aucun modèle en plus) en effort « low » ;
   - délai maximal ;
   - repli automatique sur la recherche de production, aux résultats identiques.
3. **Production inchangée.** Proposition au propriétaire : une option désactivée par défaut dans `knowledge.search`,
   avec un délai de 2 s, puis les mêmes bancs refaits avant toute activation par défaut.

**Conséquences.**
- Coût : +0,8 s par question nouvelle et +60 à 110 ms quand la traduction est en cache.
- Quand le modèle est occupé, la pénalité est égale au délai maximal.
- Les citations s'améliorent de façon démontrée sur v2. Le gain en réponses strictement correctes n'est pas démontré
  (bruit de génération).
- Retour arrière : désactiver l'option, ou supprimer le cache.

## ADR-067 — Requête bilingue intégrée à `knowledge.search`, option expérimentale désactivée (2026-11-18)

**Contexte.** ADR-066 : la double requête FR + EN améliore la récupération (v2 +10/−1) et les citations. Le
propriétaire valide son intégration comme option désactivée par défaut, avec des garanties : comportement inchangé,
délai de 2 s, cache versionné, français seulement, journal sans contenu, tests de concurrence et de modèle occupé.

**Décision.**
1. **Module `fygo/bilingual.py`**, appelé par `knowledge.search(..., bilingual=None|True|False)`. `None` lit
   `[knowledge.bilingual] enabled`, qui vaut false. Désactivée, la fonction suit le chemin d'avant.
2. **Délai unique de 2 s** pour l'opération complète. Avant d'envoyer la traduction :
   - `GET /models` : un modèle qui n'est pas chargé n'est jamais chargé pour traduire ;
   - `GET /slots` : un modèle occupé déclenche un repli immédiat.
   La génération se fait en flux et la connexion est fermée à l'échéance, ce qui arrête le serveur. Une seule traduction
   à la fois par processus.
3. **Cache SQLite 0600 hors sauvegarde**, à clé versionnée, qui ne stocke pas la question. Il s'invalide par
   `cache_version`, `fygo kb bilingual purge` ou `clear`.
4. **Journal `kb_bilingual`** : activation, résultat, motif, durées, empreinte courte, longueur.
5. **Les réponses justes sans renvoi** (oubli sporadique du modèle) sont traitées à part : correctif proposé, non
   appliqué.

**Conséquences.**
- Aucun effet tant que l'option n'est pas activée.
- Activée, la recherche coûte +0,8 s par question nouvelle et +60 ms une fois la question en cache. En cas d'échec, le
  repli donne la recherche de production.
- L'activation reste une décision du propriétaire, prise sur les conditions de docs/BENCHMARKS.md. Le retour arrière se
  fait par `enabled = false` et le redémarrage des services du RAG.


## ADR-068 — Corrections P1–P4 de l'audit RAG / FYGO Assistant : module expérimental désactivé, non mis en production (2026-11-18)

**Contexte.** L'audit du 18/11 (docs/AUDIT-RAG.md) établit quatre causes racines. Le propriétaire valide des corrections
**exclusivement hors production**, mesurées avant/après :
- P1 : pas de conclusion forcée ;
- P2 : bases non décrites ;
- P3 : renvois non vérifiés ;
- P4 : consigne binaire face aux prémisses fausses.

**Décision.**
1. Code dans `chat/experimental.py` (`AssistantExp`, `rag_stream`) et `chat/claims.py` (vérification affirmation ↔
   extrait cité). Actif seulement avec `FYGO_CHAT_EXPERIMENTAL=1`. Sans cette variable, `chat/adapter.py` garde
   `Assistant`, `SYSTEM` et `MAX_STEPS = 6` (tests `TestProductionUnchanged`).
2. Mesures sur le jeu de validation indépendant (35 questions, figé avant développement), l'audit, v1, v2, 48 questions
   sans réponse et 10 scénarios agentiques. Détail : docs/CORRECTIONS-P1-P4.md.
   - **Assistant** : 13 → 23 bonnes réponses sur 35 (p = 0,006) ; 0 non conclue ; renvois porteurs v2 6 → 41.
   - **RAG** : 27 → 29 (p = 0,63) ; une hallucination nouvelle (fausse correction de prémisse) ; +2,5 s de latence
     médiane ; affichage progressif perdu.
3. **Pas de mise en production.** Quatre défauts sont à corriger d'abord, puis à mesurer sur un nouveau jeu
   indépendant :
   - vérification appliquée aux outils non documentaires ;
   - sigles courts reconnus comme sous-chaînes ;
   - renvois mal formés non reconnus ;
   - garde contre les fausses contradictions.

**Conséquences.**
- Production V0.7 inchangée.
- La décision appartient au propriétaire. Option recommandée : P1 + P2 seules pour l'Assistant, après une mesure
  séparée.
- Le jeu `evals/validation_set.json` est désormais consulté : il ne peut plus servir de validation propre.

## ADR-069 — Missions persistantes : extension du moteur existant, garde de reprise sur effets de bord (2026-11-18)

Contexte : la mission nocturne demande des missions reprenables (identifiant, états, étapes, points de reprise, reprise,
protection contre la réexécution non idempotente, journal, annulation, historique) sans second orchestrateur.
Décision : étendre `Orchestrator` (fygo/agents.py). États journalisés par l'événement `mission_status` (en attente,
en cours, suspendue, terminée, à relire, échouée, annulée). `step_begin` ouvre chaque étape ; `step` reste le point de
reprise. À la reprise, toute action d'effet de bord (risque Guardian write, exec, net, media, mcp, ou memory_save)
journalisée après le dernier point de reprise met la mission en **suspendue** (`resume_blocked`) : la rejouer exige
`--confirm` (événement `resume_confirmed`, décision humaine). Annulation : immédiate si la mission est arrêtée, sinon
appliquée avant l'étape suivante (jamais au milieu d'une action). Reclassement limité aux missions finies.
Conséquences : 5 tests d'interruption brutale (arrêt simulé non rattrapable) ; l'outil d'Assistant `mission_resume`
hérite de la garde. Limite : une action interrompue AVANT sa journalisation n'est pas visible (fenêtre de quelques ms
entre l'exécution de l'outil et l'écriture de l'événement) — la garde couvre les actions journalisées.

## ADR-070 — Routage explicable par profil de tâche, décision seulement (2026-11-18)

Contexte : choisir un modèle par profil (conversation, raisonnement, code, extraction, synthèse, embeddings, créatif)
selon qualité, latence, mémoire GPU, disponibilité, contexte et file, avec un mode manuel, sans chargement coûteux ni
changement du modèle de production. Décision : module `fygo/route.py` (`fygo route`), lectures seules (registre,
scores mesurés, plan de calcul, `GET /models` et `/slots`, mémoire GPU) ; politique décrite dans docs/ROUTAGE.md ;
`Brain.pick` reste la règle des appels réels. Conséquences : 17 scénarios reproductibles écrits avant exécution
(17/17 après alignement du code sur la règle « pas de chargement sans gain de qualité », premier passage 16/17) ;
intégration éventuelle au chemin réel soumise au propriétaire.

## ADR-071 — Corrections P1–P4 : P1 et P2 seuls ne suffisent pas ; seule la combinaison complète est significative (2026-11-19)

Contexte : ADR-068 recommandait « P1 + P2 d'abord » pour l'Assistant, sans mesure séparée. Mesure de la nuit sur le jeu
indépendant n° 2 (35 questions figées avant les corrections, 245 réponses relues à la main) : production 9, P1 11 (p = 0,77),
P2 15 (p = 0,11), P1 + P2 14 (p = 0,23), complet 22 (p = 0,002). Décision : retirer la recommandation « P1 + P2 d'abord » ;
seule la combinaison complète est proposée au propriétaire pour l'Assistant, en expérimentation surveillée, après
correction de la collision de renvois ; RAG expérimental non proposé. Conséquences : jeu n° 2 désormais consulté ;
toute nouvelle mesure de validation exige un jeu n° 3.

## ADR-072 — Espace documentaire contrôlé : périmètre par racines, aucun code du dossier exécuté (2026-11-19)

Décision : `fygo/docspace.py` (docs/DOCSPACE.md) réutilise les convertisseurs isolés de `fygo.ingest` et
`Guardian.run_python` ; seuls des dossiers sous `[docspace] roots` sont lus, les liens symboliques ignorés ou refusés, le
code Python du dossier n'est jamais exécuté (analyse `ast`), toute analyse est un code approuvé, tracé par empreintes.
Expérimental, non branché à l'Assistant.

## ADR-073 — Renvois non ambigus : libellé par chemin minimal, résolution stricte (2026-11-19)

Contexte : 10 documents `SKILL.md` dans fygo-docs (et 4 noms doublés dans python-docs) ; le renvoi « [fygo-docs · SKILL.md
#2/2] » était résolu vers le premier extrait trouvé (7653) : 11 réponses justes comptées sans preuve sur le jeu n° 2, et un
lien de source trompeur dans le chat. Décision : (1) résolveur commun `fygo.knowledge.find_chunk` — un nom ambigu n'est
retenu que si (n, of) désigne un seul extrait, sinon aucun lien (jamais un extrait au hasard) ; actif partout dès le
redémarrage ; (2) libellé unique par base, le plus court suffixe de chemin qui distingue les homonymes
(« analyse-csv/SKILL.md ») ; les noms uniques ne changent pas ; émis seulement avec `[knowledge] cite_labels = true` ou
`FYGO_CITE_LABELS=1`. Pas de changement de schéma ni de réindexation : le libellé est calculé depuis `kb_docs.source`.
Conséquences : mesure sur les jeux n° 2 (développement) et n° 3 (validation, strate « homonyme »), docs/CORRECTIONS-P1-P4.md
section 9 ; activation soumise au propriétaire (docs/MISE-EN-SERVICE.md, palier 4).
Mesures (relues à la main) : jeu n° 3, P1–P4 + libellés 32 / 35 contre 22 / 35 sans libellés (+11 / −1, p = 0,006) ;
homonymes 9 / 9 contre 2 / 9 ; libellés seuls sur la production : aucun effet (10 → 10). Le résolveur normalise les traits
d'union typographiques (U+2010–U+2013) et les espaces insécables écrits par les modèles (0d0e6f8). Les libellés ne
s'activent donc qu'avec P1–P4.

## ADR-074 — Reprise de mission : intention avant action, verrou d'exécution (2026-11-19)

Contexte : limite notée à l'ADR-069 — l'événement « tool » est écrit APRÈS l'action ; un arrêt pendant une écriture ou un
`py_run` ne laissait aucune trace et la reprise rejouait l'action sans confirmation (test qui échouait sur l'ancien code).
Une mission « en cours » ne distinguait pas un processus vivant d'un processus tué : deux reprises simultanées étaient
possibles. Décision : (1) `Guardian.call` journalise `tool_intent` avant toute action à effet dans une mission ; une
intention sans événement « tool » correspondant compte comme action **interrompue** ; (2) verrou `flock` par mission
(`var/workspace/.locks/`, hors de l'espace de travail des agents), tenu pendant l'exécution, libéré par le noyau même après
SIGKILL : reprise refusée tant qu'il est tenu ; état vivante / arrêtée / inconnue (missions antérieures, sans verrou) ;
(3) la reprise suspendue liste les fichiers modifiés depuis le point de reprise. Conséquences : SIGKILL réel pendant un
`py_run` (mission 27) détecté et suspendu ; `fygo mission --active` et le tableau de bord montrent l'état du processus.
Limites restantes : une action externe (réseau, MCP) n'est pas annulable, la confirmation reste humaine ; une écriture en
ajout rejouée après `--confirm` est doublée si l'humain ne l'a pas vérifiée ; les missions lancées par un service non
redémarré tournent avec l'ancien moteur.

## ADR-075 — Registre d'outils de FYGO Assistant ; suivi et annulation des missions depuis le chat (2026-11-19, branche v08)

Contexte : chaque outil du chat demandait de modifier ensemble `Assistant.tools`, `Assistant.execute` et la consigne. Les
fonctions de suivi des missions (`--history`, `--cancel`, `--active`) n'existaient qu'en ligne de commande
(docs/AUDIT-CHAT-CLI.md). Rien n'empêchait le modèle de répéter un appel identique, et aucun outil n'avait de délai.

Décision :
1. **Registre** (`chat/tools.py`). Un outil = une entrée : schéma, condition d'accès (droits du compte), fonction, et les
   propriétés `read_only`, `proposes`, `timeout`, `hint`.
   - La consigne d'un outil n'est ajoutée que s'il est proposé au compte.
   - Un outil absent de la liste du compte n'est jamais exécuté.
2. **Nouveaux outils** :
   - `missions_list` et `mission_history`, en lecture ; un compte qui n'est pas propriétaire ne voit que ses missions ;
   - `mission_cancel`, proposé puis appliqué au « oui » par `Orchestrator.cancel`, avec visibilité et droit revérifiés au
     « oui » ;
   - `docspace_inventory`, en lecture, propriétaire seul, racines autorisées seulement.
3. **Boucle** :
   - un appel identique n'est pas réexécuté dans une même réponse ;
   - un même outil est exécuté 4 fois au plus ;
   - chaque outil a un délai propre. L'identité de la requête (locale au fil d'exécution) est propagée au fil qui exécute
     l'outil. Sans cette propagation, l'appel s'exécutait en ANONYME, donc avec le rôle du propriétaire : faille trouvée
     par les tests avant le commit.

Conséquences :
- Les schémas des 11 outils historiques sont **identiques octet pour octet** pour les quatre comptes du banc.
- `--confirm` (reprise d'une mission suspendue) reste hors du chat : c'est une décision humaine après vérification.
- Les tests ne détectent pas un outil lent qui continue en arrière-plan après son délai : le fil n'est pas tué. Seuls des
  outils en lecture et les pipelines ont des délais longs.

## ADR-076 — Import documentaire en deux temps (2026-11-19, branche v08, expérimental)

Décision : une boîte de dépôt par base (`var/kb-inbox/<base>/`).
- `fygo kb import BASE` analyse sans rien indexer. Verdicts possibles : prêt, doublon, déjà indexé, homonyme, suspect
  (motifs d'injection), refusé.
- `--apply` indexe les seuls fichiers prêts, plus les homonymes et les suspects si l'humain les accepte nommément.
- Les fichiers indexés sont **déplacés** dans `var/kb-files/<base>/`, qui devient leur emplacement stable. Rien n'est
  supprimé.

Raisons : l'homonymie est la première cause de renvois ambigus (ADR-073). Une injection déposée dans une base
deviendrait un « extrait vérifié ».

Reste à faire : l'interface de dépôt dans fygo-ui. Elle demande une authentification du navigateur, que fygo-ui n'a pas
aujourd'hui pour ses pages.

## ADR-077 — Plafond de mémoire du code exécuté (2026-11-19, branche v08)

Décision : `RLIMIT_AS` posé avant bwrap (hérité par tous les enfants) pour `run_python` et `run_cmd`.
- Valeur : `[guardian] exec_memory_mb`, 4096 par défaut ; 0 désactive le plafond.
- Mesuré en réel : une allocation de 6 Gio échoue en MemoryError, 512 Mio passent. La suite complète des tests passe sous
  ce plafond.

Raison : la mémoire est partagée avec les modèles (128 Go unifiés). Un code d'agent qui alloue sans fin pouvait faire
décharger un modèle ou remplir l'échange.

## ADR-078 — Portail FYGO OS : registre déclaratif des services et point d'entrée unique (19/11/2026, proposé)

**Contexte.** Les fonctions de FYGO sont dispersées :
- tableau de bord ;
- six pages de veille et d'optimisation ;
- « Découvrir FYGO » ;
- supervision des missions à `/` ;
- Open WebUI ;
- SearXNG ;
- une trentaine de commandes.

Le propriétaire demande une adresse unique, qui évolue sans qu'on retouche l'interface à chaque nouveau module.

**Décision.**
- **Registre** : `fygo/services.toml`, plus `fygo/services.d/*.toml`, en TOML lu par la bibliothèque standard. Chaque
  entrée déclare : identifiant, nom, description, catégorie, maturité, accès, adresse, vue, commande, sonde, version et
  document.
- **Module `fygo/portal.py`** : il valide chaque entrée et écarte les invalides en les signalant, mesure l'état par les
  sondes déclarées seulement, et garde le résultat en cache 30 s.
- **Page `fygo/portal.html`** : servie à `/`.
- L'ancienne page d'accueil passe à `/supervision`, sans modification. « Découvrir FYGO » est réutilisée comme
  « À propos de FYGO » (`/a-propos`).

**Alternatives écartées.**
- Découverte automatique des ports ou des unités : c'est un balayage, et on ne peut pas faire confiance à ce qu'un
  service annonce de lui-même.
- Portail séparé, sur un nouveau port, avec un nouveau service : un service de plus à maintenir, sans gain.
- Registre en base de données : un fichier versionné dans Git se relit et se retire mieux.

**Conséquences.**
- Un module ajoute sa carte en ajoutant un fichier.
- Une déclaration ne peut ni pointer hors de la boucle locale, ni injecter de HTML, ni faire exécuter une commande.
- La disponibilité affichée ne vaut pas autorisation : l'accès reste contrôlé par chaque service.
- Limites :
  - Open WebUI ne reçoit pas de lien de retour, car son interface n'est pas contrôlée par le projet ;
  - les favoris restent dans le navigateur ;
  - `/` ne montre plus directement la supervision des missions.

**Mesures.** 9 tests, dont 24 déclarations malveillantes ou mal formées refusées. Contrôle réel dans Firefox (bureau et
mobile). Réponse en cache : 5 ms. Détail : docs/PORTAIL.md.

## ADR-079 — Périmètre de la V1.0 (27/11/2026, décidé par le propriétaire)

**Contexte.** Audit de convergence V0.27 (`docs/V027-CONVERGENCE-V1.0.md`).
**Décision.** V1.0 = assistant à deux modes (Rapide inchangé sans preuve ; Approfondi orienté qualité, mesurés séparément),
identité par compte et cloisonnement activés après essais réels, livrables avec graphiques Excel / PowerPoint et documents
structurés, outils de données sous réserve d'une dernière tentative à 95 % sur jeu neuf, campagne exploratoire puis
campagne officielle de 14 jours. Priorité : finalisation, qualité, expérience utilisateur ; pas de nouvelle fonction
expérimentale.
**Conséquences.** J5 obligatoire ; beta portée à 4–5 missions ; V1.0 au plus tôt fin décembre. Prochaine mission :
V0.28 (`docs/V028-MISSION-ALPHA.md`), préparée, non lancée.

## ADR-080 — Orientations du propriétaire après M7 (27/11/2026) — principe validé, NON mis en œuvre

- Sauvegarde externe **chiffrée** retenue dans son principe ; aucune solution avant validation du support et de la procédure.
- **Aucun dépôt distant** pour le moment.
- Documentation de reprise **à plusieurs niveaux** ; **`AGENTS.md`** référentiel commun des agents ; spécificités de chaque
  agent dans ses propres fichiers ; **`ETAT.md`** synthétique de 150 lignes au plus.
- Les six documents de traçabilité obsolètes ou redondants sont **consolidés** ; l'historique est conservé dans des
  archives, sans perte.
- Les conditions garantissant l'absence de double exécution doivent être réunies **avant** toute utilisation simultanée de
  plusieurs agents (conditions : `docs/SYNTHESE-AUDITS-M1-M8.md` § 3).

Mise en œuvre : sur instruction du propriétaire (lots L0, L6, L7 de la synthèse).

## ADR-081 — Clôture des audits M1–M8 : décisions du propriétaire (27/11/2026)

Phase d'audits **close** ; **pas de mission M9**. Registre consolidé L0–L9 validé (`docs/SYNTHESE-AUDITS-M1-M8.md`).
Priorités : les corrections, la finalisation, la sécurité, la fiabilité et l'expérience utilisateur. Aucun élargissement
fonctionnel de la V1.0 sans décision explicite.

- **D1 — sauvegarde hors machine :**
  - support externe chiffré, LUKS de préférence ;
  - hebdomadaire, et avant chaque changement majeur de version ;
  - intégrité vérifiée ; restauration testée ; points importants conservés ;
  - aucune propagation de suppression ou de corruption ; support déconnecté après usage ;
  - modèles publics exclus si version, source et empreinte complète permettent leur récupération ; modèles personnalisés
    et données non reproductibles sauvegardés ;
  - aucun dépôt distant ; **aucune mise en œuvre avant validation du support et de la procédure.**
- **D2 — organisation des missions :** L0 avant le développement de V0.28. RC1 préparée pendant les bancs GPU de la bêta
  si les travaux sont indépendants et ne perturbent pas les mesures, sans exécution concurrente non maîtrisée entre agents.
- **D3 — consolidation documentaire :**

  | Document | Décision |
  |---|---|
  | `ACTIVITY_LOG` | archivé |
  | `PROGRESS` | remplacé par `ETAT.md` |
  | `SYSTEM_CHANGES` | fusionné dans `INSTALLATIONS` |
  | `ROADMAP` | remplacée par la feuille de route V1.0 |
  | `SECURITY` | réécrit |
  | `BENCHMARKS` | conservé |

  Historique intégral conservé ; références de `CLAUDE.md` et d'`AGENTS.md` actualisées ; pas de duplication.
- **D4 — documentation intégrée :**
  - une base d'aide pour les utilisateurs, une base d'administration pour les comptes autorisés, à J5 ;
  - contrôle côté serveur ;
  - contournements testés : chat, RAG, API, outils, citations ;
  - seuls les documents actifs, validés et adaptés sont indexés ; jamais de secret.
- **D5 — identité visuelle :**
  - FYGO OS a sa propre identité ; Open WebUI est un composant ;
  - obligations de licence et de marque vérifiées avant toute personnalisation ;
  - mentions obligatoires conservées, aucune restriction contournée.
- **D6 — smartphone :**
  - objectif de la V1.1, par un accès sécurisé depuis le réseau local ;
  - jamais d'exposition sur Internet ;
  - aucun changement réseau autorisé actuellement.
- **D7 — indépendance et concurrence :**
  - FYGO doit être maintenable sans Claude Code **dès la V1.0** : règles, procédures et outils de reprise versionnés et
    utilisables par tout agent ou un humain ;
  - plusieurs agents modifiant le projet en même temps : **interdit** avant validation des mécanismes de concurrence ;
    reporté en V1.1 si nécessaire.

Prochaine mission : **L0** (`docs/L0-MISSION-SOCLE-REPRISE.md`), préparée, lancée sur instruction du propriétaire.

## ADR-082 — Mission L0 : socle de reprise (27/11/2026, accord du propriétaire)

- **Critère 10 de `release-check` :** il porte sur `ETAT.md`, et non plus sur `HANDOVER.md` (fonction
  `release.etat_ok`) :
  - présent ;
  - modifié depuis moins de 24 h ;
  - non vide ;
  - 150 lignes au plus ;
  - sections obligatoires présentes : Production, Fonctions, Mission en cours, En attente du propriétaire, Prochaine
    action autorisée.

  C'est un changement de document de référence, **pas un assouplissement**. Cas négatifs testés
  (`tests/test_release_etat.py`). `HANDOVER.md` reste exigé, comme entrée.
- **Documentation de reprise à niveaux :** `AGENTS.md` (commun à tous les agents), `ETAT.md` (état courant), `CLAUDE.md`
  (directives du propriétaire et propre à Claude Code).
- **Archives :** historique déplacé par `git mv` dans `docs/archives/`, sans perte (contrôle ligne à ligne).
- **Outils de reprise versionnés** dans `outils/dev/`. Le canal ntfy est hors dépôt (`~/.local/share/claude-ntfy/config`,
  droits 600).
- Rapport : `docs/L0-RAPPORT.md`.

## ADR-083 — Intégration de V0.28 et M1-C en production (28/11/2026, accord du propriétaire)

- **Décision du propriétaire** (mission « Intégration V0.28 et M1-C ») : fusionner V0.28 puis M1-C sur `main`, activer
  le sélecteur simplifié et le bandeau, **conserver** le budget temporel actuel du mode approfondi (facteur 1 :
  `FYGO_CHAT_APPROFONDI_FACTEUR` absent ; le ×2,5 avait été mesuré et non retenu). Bêta **non lancée**.
- **Décision technique de l'agent, dans ce cadre :** le profil versionné `chat/profil.py` égale l'unité réelle ; il
  passe donc à 11 variables (`FYGO_CHAT_MODELES=simple`), sans quoi le critère 3 de `release-check` signalait une dérive.
  Ce n'est **pas un assouplissement** : le contrôle de dérive est inchangé et vérifie désormais aussi cette variable. Le
  test de liste des modèles est scindé (liste servie simple, liste complète demandée explicitement) : rien n'est retiré.
- Points de restauration : `prod-avant-v028`, `prod-avant-m1c` ; sauvegardes vérifiées 14/14 ; drop-ins d'avant dans
  `~/backups/units-avant-v028/`. Détail : `docs/INTEGRATION-V028-M1C.md`.

## ADR-084 — Clés locales : refus de démarrer, provisionnement explicite, clés révoquées (01/12/2026, accord du propriétaire)

- **Décision du propriétaire :** FYGO Chat refuse de démarrer si une clé nécessaire est absente, vide, invalide ou
  illisible. La création et le remplacement passent par une commande explicite. La clé en service n'est pas remplacée.
  Une clé révoquée ne doit pas revenir par une restauration.
- **Mise en œuvre :** `chat/cle.py` ; registre d'empreintes hors de `var/`, exigé par les unités ; code 78 sans relance.
  `remplacer` révoque l'ancienne clé avant d'en créer une. `extraire` restaure les données sans les clés de l'adaptateur.
- **Choix technique de l'agent :** registre déclaré mais absent, vide ou mal formé = refus. C'est plus sûr, mais une panne du
  registre bloque le chat : sa copie hors machine est nécessaire. Nouvelle installation : `cles-revoquees.py initialiser`.
- **État :** développé, testé, fusionné (4ba92fa, puis bb666c8) et **activé le 01/12 à 15 h 29**. Suite complète : 1 312 tests, 0
  échec. Trois anciennes sauvegardes restaurées en isolation : 18/18 pour chacune ; les 28 anciennes clés sont bloquées. Vraie
  unité systemd isolée : clé absente, code 78, aucune relance.
- **Défaut trouvé et corrigé :** un test écrivait l'empreinte d'une clé jetable dans le registre réel, alors non installé.
  Fichier retiré avant l'installation, test isolé, absence d'écriture vérifiée.
- **Second défaut, trouvé après l'activation par `release-check` (10/11) et corrigé (e4632e9) :** la commande `revoquer` ne
  pouvait pas recréer un registre perdu si une clé était en service. La protection des services n'était pas touchée. Les clones
  n'ont pas de clé et masquaient ce cas ; un test le reproduit désormais.
  Second passage, sur 5db93d7 : **11/11, 1 313 tests, 0 échec, 0 ignoré**.
- **Limites :** un ancien code ignore le registre ; pas de test dans un navigateur après l'activation. Autre dette de
  sécurité : registre privé, hors du dépôt. Procédures : `docs/CLES-LOCALES.md`. Retour : `prod-avant-cles-locales`.

## ADR-085 — Licence Apache 2.0 pour FYGO OS (02/12/2026, décision du propriétaire)

- **Décision du propriétaire :** FYGO OS est distribué sous licence Apache 2.0 (SPDX `Apache-2.0`), © 2026 Norbert COLIN,
  dans la limite des droits qu'il détient effectivement. Comparée à MIT, GPL v3 et AGPL v3 : compatible avec tous les
  composants, licence de brevet explicite, aucun droit sur le nom (section 6), adoption large ; AGPL v3 écartée (adoption,
  contributions, réciprocité difficile à faire valoir sur du code largement rédigé par IA).
- **Périmètre :** code, tests, scripts, configurations et documentation propres à FYGO OS. **Exclus :** logiciels,
  bibliothèques et modèles d'IA de tiers (`docs/LICENSES.md`), extraits de tiers (`LICENCES-TIERS.md`), contenus non
  publiés dont les droits ne sont pas établis.
- **Mise en œuvre :** `LICENSE` (texte officiel d'apache.org, identique octet pour octet aux copies de PyTorch et
  setuptools), `NOTICE`, README, `docs/LICENSES.md`, FAQ, SECURITY, `fygo.toml`, contrôle de la page Découvrir. Mêmes
  changements dans la production et dans la copie publique, chacune dans son propre historique. Historique, versions
  antérieures et preuves d'évaluation inchangés (la question `x-abs-03` attendra désormais une autre réponse).
- **Limites :** une grande partie du code a été rédigée par l'assistant Claude ; les droits du titulaire sur ces parties
  dépendent du droit applicable aux contenus produits avec une IA. Marque « FYGO » non vérifiée. Base `fygo-docs` non
  réindexée : le Chat citera l'ancienne mention jusqu'à une réindexation autorisée.
