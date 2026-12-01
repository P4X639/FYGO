# FYGO Chat — interface conversationnelle sur le RAG existant

Directive complémentaire du 2026-11-17 (priorité secondaire). État : **expérimental, en service** depuis le 17/11 à
10 h 25 (services utilisateur `fygo-chat-adapter` et `fygo-chat`, inscriptions fermées, compte administrateur créé),
à la demande du propriétaire de « finaliser l'intégration ». Validé en réel sur le service (section 6) ; jamais utilisé
par un humain à ce jour.
Ce qui est écrit « mesuré » a été exécuté sur cette machine le 17/11 ; le reste est signalé comme lu ou prévu.

## 1. Comparaison des solutions

Relevé du 17/11 sur l'API publique GitHub (étoiles, licence, dernier dépôt de code, dernière version) et lecture des
dépôts. Seul Open WebUI a été installé et essayé ici ; les autres lignes viennent de leur documentation.

| Projet | Licence | Étoiles | Activité | Pile à faire tourner | RAG | Brancher un RAG externe | Avis pour FYGO |
|---|---|---|---|---|---|---|---|
| **Open WebUI** v0.13.3 | « Open WebUI License » : BSD-3 + interdiction de retirer la marque au-delà de 50 utilisateurs | 159 k | code poussé le jour même ; 30 versions depuis mars | **un seul conteneur** (Python + SQLite), image « slim » de 627 Mo | intégré, **désactivable** | tout point d'accès compatible OpenAI ; affiche nativement les sources reçues en annotations ; fonctions, MCP | **retenu** |
| LibreChat | MIT | 47 k | code poussé le jour même ; pas de version étiquetée récente renvoyée par l'API, images « dev » dans le fichier compose | **cinq à six conteneurs** : API Node, MongoDB, Meilisearch, pgvector, `rag_api`, panneau d'administration | par `rag_api` + pgvector (une seconde base vectorielle) | points d'accès personnalisés (`librechat.yaml`), MCP ; pas d'affichage natif de sources venues d'un point d'accès | écarté : pile lourde, MongoDB obligatoire, son RAG ferait doublon |
| AnythingLLM v1.19.0 | MIT | 68 k | actif | un conteneur (Node, LanceDB) | **c'est son cœur** : espaces de travail, ingestion, base vectorielle propres | mal adapté : il veut ingérer lui-même les documents | écarté : plateforme RAG concurrente, contraire au critère essentiel |
| Hugging Face chat-ui | Apache-2.0 | 11 k | actif | Node + MongoDB | recherche web surtout | point d'accès OpenAI | écarté : MongoDB, pas de comptes ni de droits fins |
| Chainlit | Apache-2.0 | 12,5 k | **dépôt archivé** | bibliothèque Python | à écrire soi-même | — | écarté : non maintenu, et reviendrait à développer une interface |
| Interface intégrée de llama-server | MIT | — | suit llama.cpp | déjà là (port 8080) | aucun | non | écarté : exige la clé interne du routeur, pas d'historique côté serveur, pas de comptes |
| Page FYGO maison | — | — | — | — | — | — | écarté par la directive tant qu'un projet mûr convient |

Lobe Chat et text-generation-webui n'ont pas été relevés (dépôts déplacés, API sans réponse) : non évalués.

### Open WebUI contre LibreChat, critère par critère

| Critère | Open WebUI | LibreChat |
|---|---|---|
| Ergonomie | interface soignée, français, clair / sombre, mobile, historique avec recherche, dossiers, sélecteur de modèles — **vu ici** (captures) | comparable d'après sa documentation ; non essayé |
| Maturité, maintenance | très actif, versions fréquentes (risque : changements rapides, épingler la version) | actif ; distribution par images « dev » |
| Licence | pas une licence libre au sens strict (clause de marque) ; sans effet pour un usage interne sous 50 utilisateurs, **à connaître avant toute distribution** | MIT, plus simple |
| Ressources | mesurées ici : voir section 6 | cinq à six services ; non mesuré |
| Dépendances | un conteneur, SQLite | MongoDB, Meilisearch, pgvector |
| Sécurité | comptes, rôles, premier compte administrateur, inscriptions fermables ; beaucoup de fonctions à désactiver (fait dans `scripts/openwebui.sh`) | comptes, rôles ; surface plus large (six services) |
| Intégration à FYGO | un point d'accès OpenAI et une clé suffisent ; sources affichées nativement | faisable, sources en texte seulement |

## 2. Recommandation

**Open WebUI, version épinglée, en conteneur Podman sans privilège, RAG interne désactivé, branché sur un adaptateur
léger.** Raisons : un seul service à exploiter ; il sait n'être qu'une interface (son RAG se coupe) ; il affiche les
sources que l'adaptateur lui transmet ; comptes et rôles intégrés. Réserve : sa licence à clause de marque — on ne
renomme pas l'interface au-delà de 50 utilisateurs, et on ne la redistribue pas sans l'avoir relue.
LibreChat reste l'alternative si une licence MIT stricte devenait une exigence, au prix de MongoDB et de cinq services.

## 3. Architecture

```
navigateur ──► Open WebUI (conteneur, 127.0.0.1:8092)        comptes, conversations, historique  → var/openwebui/data
                  │  clé de l'adaptateur (pas celle du routeur)
                  ▼
              adaptateur chat/adapter.py (127.0.0.1:8091)     aucun stockage ; importe FYGO comme une bibliothèque
                  │  Guardian.kb_allowed("chat")  → bases visibles
                  │  Knowledge.search            → recherche hybride + reclassement existants (aucune réindexation)
                  │  passerelle FYGO (routeur)   → modèle local, jetons comptés, événement `chat_rag`
                  ▼
              llama-server (127.0.0.1:8080)      SQLite var/fygo.db (les 7 352 extraits, inchangés)
```

- **Le noyau n'est pas réécrit** : `chat/` est un dossier à part. Deux corrections du noyau ont été faites à cause
  de défauts vus dans le chat et présents aussi dans le noyau (17/11 après-midi) : plafond de jetons du RAG porté de
  1 200 à 4 096, et consigne de renvoi sans gabarit `[n]` (section 6).
- **Une seule source de vérité** : l'interface ne stocke aucun document et aucun vecteur. Son RAG interne, Ollama, la
  recherche web, la génération d'images, l'interpréteur de code, les mémoires, les connexions directes et la
  vérification de mise à jour sont désactivés par configuration.
- **Choix des bases** : le sélecteur de modèles propose « FYGO RAG · toutes les bases » et une entrée par base
  autorisée ; pour interroger plusieurs bases précises, commencer la question par `@base1 @base2`.
- **Choix du modèle** : par défaut, le routeur de FYGO choisit le modèle local. Le sélecteur propose aussi
  « FYGO RAG · <modèle> » (toutes les bases, ce modèle) pour chaque modèle local, et `@<modèle>` en tête de question fonctionne
  avec n'importe quelle entrée RAG (ex. `@gpt-oss-120b @python-docs …`). Open WebUI refuse un identifiant qu'il n'a pas
  listé : la combinaison base + modèle passe donc par `@`. Les modèles locaux sont aussi proposés « sans documents ».
  Coût : `gpt-oss-120b` occupe environ 60 Go de mémoire GPU une fois chargé ; son premier appel prend environ 30 s.
- **Relances** : une question sans `@` garde les bases et le modèle choisis plus tôt dans la conversation ; la
  recherche tient compte de la question précédente (« et comment vider ce cache ? »).
- **Seuls les modèles exposés sont servis** : un modèle distant du registre (même simulé, comme `sim-expert`) est
  refusé (404), même demandé directement à l'API de l'adaptateur.
- **Sources** : seuls les extraits réellement cités par le modèle sont listés ; chaque source est un lien vers la page
  de l'extrait exact (texte indexé, base, document, origine, licence, extraits voisins). Un renvoi vers un extrait
  qui n'a pas été fourni est signalé, jamais lié.
- **Droits** : les bases visibles sont celles du rôle `chat` dans `[knowledge.access]` de `fygo.toml` (absent :
  toutes). Exemple pour n'ouvrir que deux bases : `chat = ["python-docs", "inference-locale"]`. Une base non
  autorisée disparaît du sélecteur, est refusée (403) si on la nomme, et ses liens d'extraits cessent de répondre.
- **Réseau** : les deux services n'écoutent que sur 127.0.0.1. Le conteneur ne voit de l'hôte que le port de
  l'adaptateur (`pasta -T`).

## 4. Exploitation

**Première connexion** : http://127.0.0.1:8092, avec les identifiants de `var/openwebui/admin-credentials` (fichier
0600, compte `proprietaire@fygo.local`). Changer le mot de passe dans Réglages › Compte, puis supprimer ce fichier.

```bash
# état, arrêt, redémarrage (hors bac à sable)
systemctl --user status fygo-chat-adapter fygo-chat
systemctl --user restart fygo-chat-adapter fygo-chat
# installation telle qu'elle a été faite le 17/11
cp deploy/fygo-chat-adapter.service deploy/fygo-chat.service ~/.config/systemd/user/
mkdir -p ~/.config/systemd/user/fygo-backup.service.d && cp deploy/fygo-backup.service.d/chat.conf ~/.config/systemd/user/fygo-backup.service.d/
systemctl --user daemon-reload && systemctl --user enable --now fygo-chat-adapter fygo-chat
scripts/openwebui.sh admin          # IMMÉDIATEMENT : le premier compte créé devient administrateur, même inscriptions fermées
# ouvrir les inscriptions (comptes « en attente » à approuver par l'administrateur), le temps d'en créer
FYGO_OPENWEBUI_SIGNUP=true scripts/openwebui.sh start      # hors service ; ou Environment= dans l'unité
# validation et captures (jeton : connexion à /api/v1/auths/signin)
OWUI_TOKEN=… python3 -m chat.validate > var/chat-validation.json
OWUI_TOKEN=… ~/upstream/venv-tools/bin/python chat/screenshots.py docs/img/chat
```

Réglages : `FYGO_CHAT_MAX_TOKENS` (adaptateur, 4 096 par défaut) ; suggestions d'accueil et fonctions désactivées dans
`scripts/openwebui.sh`. Comme `ENABLE_PERSISTENT_CONFIG=false`, ces variables l'emportent sur les réglages faits dans
l'interface à chaque redémarrage.

Sauvegardes : `fygo backup` couvre la base FYGO ; la minuterie quotidienne appelle ensuite `python3 -m chat.backup`
(complément `fygo-backup.service.d/chat.conf`), qui copie `var/openwebui/data/webui.db` (comptes, conversations) dans
`~/backups/openwebui-*.db` (0600, intégrité vérifiée, rotation `[backup] keep`).

## 5. Retour arrière et désinstallation

```bash
scripts/openwebui.sh stop                       # arrête et retire le conteneur
systemctl --user stop fygo-chat-adapter         # arrête l'adaptateur
scripts/openwebui.sh purge                      # efface comptes et conversations de l'interface (pas les bases FYGO)
podman rmi ghcr.io/open-webui/open-webui:v0.13.3-slim
# désinstallation seulement ; pour remplacer la clé : docs/CLES-LOCALES.md (ne pas effacer le registre des clés révoquées)
rm -f var/chat-adapter-key
systemctl --user disable --now fygo-chat fygo-chat-adapter
rm ~/.config/systemd/user/fygo-chat*.service ~/.config/systemd/user/fygo-backup.service.d/chat.conf
systemctl --user daemon-reload
```

`purge` efface définitivement comptes et conversations : à ne faire qu'après une sauvegarde (`python3 -m chat.backup`).
Ni `fygo.toml`, ni les services `fygo-llm`, `fygo-ui`, `fygo-search`, ni la base FYGO ne dépendent du chat.

## 6. Rapport de tests et de performances (mesuré le 17/11, 8 h 05 à 11 h 00)

Protocole : `python3 -m chat.validate`. Les 31 questions du jeu RAG existant (`evals/rag_demo.json` : 28 avec réponse dans
le corpus, 3 sans) sont posées **à travers l'API d'Open WebUI**, en flux, sur la base de leur document ; puis la même
question est posée directement au RAG du noyau (`Knowledge.answer`). Chaque lien de source est ouvert et comparé à
l'extrait en base. Trois passages : le premier a révélé deux défauts d'affichage des renvois, corrigés ; les captures
d'écran en ont révélé deux autres, corrigés ; le troisième porte sur le code livré.

| Mesure | Passage 1 | Passage 2 | **Passage 3 (code livré)** |
|---|---|---|---|
| Réponses exactes par l'interface (sur 28) | 25 | 26 | **26** |
| Réponses exactes par le RAG du noyau, même passage | 27 | 27 | **25** |
| Même verdict interface / noyau (sur 31) | 29 | 30 | **30** |
| Abstentions correctes sur les 3 questions sans réponse | 3 | 3 | **3** |
| Document attendu parmi les sources citées (sur 28) | 26 | 28 | **27** |
| Liens de source ouverts : texte identique à l'extrait en base | 44 / 44 | 47 / 47 | **47 / 47** |
| Réponses contenant un renvoi sans extrait correspondant | 0 | 0 | **0** |
| Cloisonnement — 6 questions posées dans une autre base : sources venues d'ailleurs | 0 | 0 | **0** |
| … dont abstentions (« les sources ne permettent pas de répondre ») | 5 | 5 | **6** |
| Deux bases dans une question (`@a @b`), 3 essais : réponse exacte, sources hors des deux bases | 3, 0 | 3, 0 | **3, 0** |
| Délai du premier fragment de réponse, médiane | 3,7 s | 3,1 s | **3,7 s** |
| Durée totale d'une réponse, médiane (maximum) | 4,3 s (13,2 s) | 3,7 s (9,1 s) | **4,2 s (8,4 s)** |
| Durée par le RAG du noyau, médiane | 3,3 s | 3,2 s | **3,9 s** |
| Mémoire du conteneur Open WebUI, maximum | 401 Mo | 400 Mo | **350 Mo** |
| Processeur du conteneur, maximum (un cœur = 100 %) | 8 % | 3 % | **1,4 %** |
| Mémoire de l'adaptateur, maximum | 328 Mo | 328 Mo | **336 Mo** |
| Mémoire GPU utilisée (dashboard), avant → maximum | 16,6 → 16,7 Go | 16,7 → 16,7 Go | **16,7 → 16,7 Go** |
| RAM disponible, minimum | 15,4 Go | 15,2 Go | **15,2 Go** |

Lecture :

- **Parité avec le RAG existant.** L'interface et le noyau donnent le même verdict 30 fois sur 31 ; l'écart d'un passage
  à l'autre (25 à 27) est celui du modèle (gpt-oss-20b des deux côtés), pas de l'interface. Erreurs constantes : le port
  par défaut de llama-server (les deux répondent 9931, valeur d'un document de mesures locales) ; une graphie
  (« Wikipédia » pour « Wikipedia ») comptée fausse par le contrôle automatique au passage 2 alors que la réponse est juste.
- **Fidélité des renvois.** Tous les liens servis renvoient le texte exact indexé. Au passage 3, une réponse juste ne
  portait aucun renvoi exploitable : l'interface l'a signalé (« réponse sans renvoi vérifiable ») et a listé les extraits fournis.
- **Cloisonnement.** Aucune source d'une autre base dans aucun des 27 essais croisés ou multi-bases des trois passages. La base
  `defi-inference` n'a pas de question propre dans le jeu : elle n'est testée que comme base d'accueil et en multi-bases.
- **Droits.** Vérifiés par test automatique (`tests/test_chat_adapter.py`, 11 tests) : base retirée du sélecteur, refus
  403, lien d'extrait qui cesse de répondre, clé exigée, clé distincte de celle du routeur. Non rejoué en réel avec un
  `fygo.toml` restreint.
- **Coût.** L'interface n'ajoute pas de charge GPU : elle n'appelle que les modèles déjà chargés. Elle ajoute environ
  0,4 Go de RAM pour le conteneur et 0,3 Go pour l'adaptateur.
- **Services FYGO.** `fygo-llm`, `fygo-ui` et `fygo-search` sont restés actifs ; `fygo release-check` est vert après commit.
- **Ce qui n'a pas été testé** : plusieurs utilisateurs simultanés ; une conversation de plus de deux tours ; un
  redémarrage de la machine ; un usage par un humain.

### Validation sur le service en place (17/11, 10 h 25 à 11 h 00)

Mêmes 31 questions, posées au service installé (compte administrateur), plus trois contrôles : modèle choisi (F),
relance sans `@` (G), et le jeu d'évaluation corrigé (le port par défaut de llama-server b12418 est 9931, vérifié sur le
binaire : l'ancienne clé « 8080 » était fausse, le modèle avait raison).

| Mesure | Passage 4 | **Passage 5 (code livré)** |
|---|---|---|
| Réponses exactes, interface / noyau (sur 28) | 27 / 27 | **27 / 28** |
| Document attendu parmi les sources citées, interface (sur 28) | 27 | **28** |
| Liens de source fidèles à l'extrait en base | 48 / 48 | **40 / 40** |
| Réponses sans renvoi exploitable / avec gabarit `[n]` recopié | 1 / 0 | **0 / 0** |
| Cloisonnement : sources venues d'une autre base (6 essais) ; abstentions | 0 ; 5 | **0 ; 6** |
| Deux bases dans une question : réponse exacte, sources étrangères (3 essais) | 3, 0 | **3, 0** |
| Modèle demandé = modèle servi (gpt-oss-20b, Qwen3.6, gpt-oss-120b) ; réponse exacte | 3 ; 2 | **3 ; 3** |
| Relance « Et comment vider ce cache ? » : reste sur python-docs, cite `cache_clear()` | oui | **oui** |
| Durée médiane d'une réponse (premier fragment) | 3,6 s (3,1 s) | **4,1 s (3,4 s)** |
| Mémoire : conteneur / adaptateur | 328 / 328 Mo | **328 / 328 Mo** |

Défauts trouvés et corrigés pendant ces passages :

1. **Réponse vide avec Qwen3.6** (passage 4) : la réflexion du modèle consommait tout le plafond de 1 200 jetons (il en
   fallait 1 451). Le même plafond coupait la réponse du RAG du noyau en plein milieu, sans renvoi. Plafond porté à
   4 096 dans l'adaptateur et dans `Knowledge.answer` ; message explicite si une réponse reste vide.
2. **Renvois en note de bas de page** (`[^1]`) non reconnus : réponse marquée « sans renvoi vérifiable ». Reconnus.
3. **Gabarit `[n]` recopié tel quel** par le modèle (1 réponse sur 31 dans deux passages, et dans le pipeline
   `reponse-sourcee`) : les consignes du chat, du noyau et du pipeline donnent désormais des exemples (`[1]`, `[2]`).
4. **Modèles non exposés** : l'adaptateur servait, par son API, n'importe quel modèle du registre, y compris le
   fournisseur distant simulé. Refusés désormais (404).
5. **Libellés tronqués** dans le sélecteur pour les entrées « base + modèle » : raccourcis (capture 04).

Écart restant au passage 5 : Mixture-of-Agents sur AlpacaEval 2.0, 65,8 % au lieu de 65,1 % — l'article donne les deux
chiffres (deux variantes) ; le noyau a répondu juste sur le même passage. Variation du modèle, pas de l'interface.

Coût d'un choix de modèle : demander `gpt-oss-120b` le charge (mémoire GPU de 37,6 à 85,7 Go pendant le passage 5) ;
le premier appel à Qwen3.6 ou gpt-oss-120b prend environ 27 s (chargement).

### Captures de l'interface réelle (`docs/img/chat/`, prises par `chat/screenshots.py`, regardées une à une)

| Fichier | Ce qu'on y voit |
|---|---|
| `01-connexion.png` | page de connexion |
| `02-reponse-sourcee-clair.png`, `03-sources-clair.png` | réponse sur `python-docs`, pastilles de source dans le texte, bloc « Sources citées », thème clair |
| `04-choix-base-et-modele.png` | sélecteur : toutes les bases, chaque base, puis les modèles locaux « sans documents » |
| `05-extrait-verifiable.png` | page de l'extrait exact ouverte depuis une source (base, renvoi, origine, licence) |
| `06-deux-bases-sombre.png` | question sur deux bases (`@inference-locale @defi-inference`), thème sombre |
| `07-historique-sombre.png` | recherche dans l'historique des conversations (titres générés par le modèle rapide local) |
| `08-mobile.png` | largeur de téléphone (420 px) |
| `09-assistant-actions.png` | FYGO Assistant : catalogue des skills puis test d'un skill sur ses quatre cas, liste « Actions exécutées » |
| `10-assistant-proposition.png` | FYGO Assistant : mission proposée, rien de lancé avant « oui » |

Défauts vus sur les captures : quelques libellés d'Open WebUI restent en anglais (« Search workspace… ») ; l'en-tête
indique « 6 Sources » car l'interface compte tous les extraits fournis au modèle, le bloc « Sources citées » ne
listant que ceux qu'il a cités.

## 7. État par rapport à la directive, et ce qui reste à décider

| Attendu | État |
|---|---|
| Questions en langage naturel, réponses avec sources exactes et vérifiables, extraits affichés | **fait, mesuré** |
| Choisir une ou plusieurs bases autorisées | **fait** : une base ou toutes par le sélecteur ; plusieurs par `@base` (pas de cases à cocher) |
| Historique conservé et recherchable | **fait** (fonction d'Open WebUI, vue sur capture) |
| Choix entre modèles locaux | **fait, mesuré** : routeur par défaut, ou modèle choisi (sélecteur ou `@modèle`), en RAG comme sans documents |
| Responsive, français, clair et sombre | **fait** (captures) ; traduction française d'Open WebUI incomplète par endroits |
| Ajout ultérieur de documents sous validation | **prévu, non fait** : l'ingestion reste `fygo kb add` ; rien n'est téléversé par l'interface |
| Agents, skills, pipelines, outils MCP depuis le chat | **fait, mesuré (V0.7)** : modèle « FYGO Assistant », section 8 |
| Recherche Web et FYGO Creative depuis le chat | **non fait** : par une mission (rôles `researcher`, `creator`), pas encore en direct |
| Service indépendant, réversible, isolé, noyau non modifié, local seulement | **fait** |
| Mise en service | **faite le 17/11 à 10 h 25** : services utilisateur actifs au démarrage, inscriptions fermées, compte administrateur créé, conversations sauvegardées chaque nuit |

**À faire par le propriétaire** : se connecter avec `var/openwebui/admin-credentials`, changer le mot de passe, supprimer
ce fichier. Les conversations d'essai créées par `chat/screenshots.py` figurent dans l'historique de ce compte
(« Compréhension de liste », « llama-server… », « Transformer BLEU ») : à garder comme exemples ou à supprimer.

## 8. FYGO Assistant — demander à FYGO d'agir (mission V0.7, ADR-055)

**État : expérimental, en service** depuis le 17/11 à 12 h 20 (redémarrage de `fygo-chat-adapter`), validé en réel.
Dans le sélecteur d'Open WebUI : « FYGO Assistant · skills, pipelines, outils, missions » (modèle choisi par le
routeur) ou « FYGO Assistant · <modèle local> ». L'utilisateur parle normalement ; un modèle local choisit les outils.

| Outil | Ce qu'il fait réellement | Contrôle |
|---|---|---|
| `fygo_catalogue` | modèles locaux, bases, skills exécutables, pipelines, outils MCP, rôles d'agents — lus sur le système | lecture seule |
| `kb_search` | recherche hybride + reranking dans les bases | `Guardian.call("chat", …)` ; bases de `[knowledge.access] chat` |
| `skill_run`, `skill_test` | applique un skill à un texte ; rejoue ses cas de test | skills à script, activés, permis au rôle `chat` ; exécution bwrap sans réseau ; valeurs masquées par l'anonymisation jamais rendues au modèle |
| `pipeline_run` | exécute un pipeline de `pipelines/` de bout en bout | pipelines valides seulement |
| `fygo_journal` | dernières exécutions (skills, pipelines, MCP, missions, chat, refus de budget) | lecture seule |
| `fygo_plan` | explique quel modèle et quelles ressources seraient retenus, et si un distant serait permis (`fygo plan`) | rien n'est exécuté |
| `mcp__time__*`, `mcp__git__*` | outils MCP externes autorisés | serveurs qui listent `chat`, isolés bwrap, liste blanche d'outils |
| `mission_propose`, `mission_status` | propose une mission ; donne son statut, ses contrôles et le verdict du relecteur | **la mission n'est lancée que si l'humain répond « oui »** juste après une proposition enregistrée côté serveur ; une proposition inventée par le modèle, déjà lancée, ou une mission déjà en cours : rien n'est lancé |

Les outils d'agent (`fs_*`, `py_run`, `web_*`) ne sont **pas** donnés au chat : le rôle `chat` n'a que `kb` et `mcp`.
Chaque réponse se termine par « Actions exécutées » (outil, verdict, modèle, durée) ou par « Réponse générale du
modèle …, sans outil ni document consulté » : réponses fondées et réponses générales sont distinguées. Chaque appel est
journalisé (`tool`, acteur `chat` ; `chat_assistant`, `chat_proposal`, `chat_mission`) et compté dans le dashboard
(section « Chat »).

**Validation réelle** (`python3 -m chat.validate_assistant`, service en place, gpt-oss-20b) : 10/10 scénarios, deux
passages consécutifs à 12 h 25 — catalogue, anonymisation (aucune fuite des valeurs), pipeline `extraction-json`, heure
MCP, question documentaire (renvoi `[python-docs · functools.txt #8/27]` vérifié dans la base), test de skill (4/4 cas),
journal, routage expliqué, refus d'écrire un fichier (rien n'est écrit), proposition de mission (rien de lancé). Avant
la précision de la consigne, 9/10 : le modèle cherchait lui-même au lieu de proposer la mission. Durées : 2 à 13 s.
Avec `--mission` (12 h 15) : proposition → « oui » → mission n° 21 → `done`. **Mais** les contrôles de cette exécution
n'avaient pas reconnu le livrable (« Créer un fichier cache.md ») et n'avaient donc rien vérifié ; défaut corrigé, la
vérification a posteriori (`fygo mission --verify 21`) trouve une phrase non étayée par l'extrait cité : avec les
contrôles corrigés, la mission aurait fini en `needs_review`. La validation n'accepte plus un contrôle vide.

**Limites** : une mission à la fois depuis le chat ; le modèle peut choisir un mauvais outil (mesuré : 1 fois sur 10
avant correction de la consigne) — il ne peut jamais dépasser les droits du rôle `chat` ; les missions tournent dans
le processus de l'adaptateur (un redémarrage de `fygo-chat-adapter` les interrompt : `fygo mission --resume ID`) ;
pas de recherche Web ni de génération d'image en direct depuis le chat.

## 9. Robustesse : interruption, redémarrage, erreurs (17/11, ADR-058)

| Situation | Comportement | Preuve |
|---|---|---|
| Redémarrage de l'adaptateur pendant une mission lancée du chat | la mission continue (unité `fygo-mission-p-…` à part) | mission n°22, `done` |
| Redémarrage de l'adaptateur | Open WebUI n'est plus redémarré (`Wants=` au lieu de `Requires=`) | horodatage de démarrage de `fygo-chat` inchangé |
| Processus de mission arrêté (panne, `systemctl --user stop`) | « interrompue » dans `mission_status` ; ne bloque plus les lancements ; reprise **proposée**, lancée sur « oui », étapes terminées conservées | mission n°23, `done` après reprise |
| Serveur de modèles indisponible au milieu d'une réponse | message d'échec explicite, actions déjà faites listées, événement `chat_error` ; rien d'inventé | test unitaire seulement |
| Outil en erreur ou refusé | verdict « erreur » / « refusé » montré au modèle et à l'utilisateur | tests unitaires ; en réel, refus d'un pipeline inexistant |
| Redémarrage d'Open WebUI | conversations conservées (base d'Open WebUI, sauvegarde nocturne) | 8 conversations relues par l'API après deux redémarrages |

Exploitation : missions du chat en cours `systemctl --user list-units 'fygo-mission-*'` ; arrêter une mission
`systemctl --user stop fygo-mission-p-…` ; reprendre en ligne de commande `python3 -m fygo mission --resume N`.
Validation reproductible : `python3 -m chat.validate_resilience` (hors bac à sable ; redémarre l'adaptateur ; deux
missions courtes) → `var/resilience-validation.json`.

## 10. Diagnostic du 17/11 après-midi : « Les sources ne permettent pas de répondre » (premiers essais du propriétaire)

Questions posées à 13 h 43 et 13 h 44 avec « FYGO RAG · toutes les bases », retrouvées dans le journal (`chat_rag`) avec les
extraits réellement transmis. Moteur RAG **sain** : 4 bases, 148 documents, 7 352 extraits, droits du rôle `chat`
corrects ; validation complète par Open WebUI 28/28 exactes, 47/47 liens fidèles, 0 fuite (14 h 07).

| Constat | Cause démontrée | Correction |
|---|---|---|
| « Quels documents sont disponibles dans mes bases RAG ? » → abstention ; reformulée → « un dump Wikipedia de 21 millions de documents » (le corpus décrit dans l'article RAG indexé) | question d'**inventaire** : la recherche porte sur le texte des extraits, aucun ne liste les documents ; aucun chemin catalogue dans FYGO RAG ; l'outil catalogue de l'assistant ne donnait que le nombre de documents | FYGO RAG reconnaît les questions d'inventaire (7/7 formulations, 0 faux positif sur 34 questions de contenu) et répond par la **liste réelle lue dans l'index, sans modèle**, avec la façon de choisir bases et modèle ; FYGO Assistant : `fygo_catalogue(section="documents", base=…)` |
| 3 extraits distincts sur 6 transmis pour la question 1 | 20 documents sur 128 présents dans plusieurs bases : 19 extraits sur 192 en double (10 %), 8 questions sur 32 touchées | recherche élargie puis textes identiques écartés : 0 doublon sur 192 |
| Une réponse juste mais sans source listée | forme de renvoi `[#1]` non reconnue | reconnue |
| « Quelles sont les caractéristiques des modèles IA présents dans ma base documentaire ? Compare-les et cite précisément les sources utilisées. » → abstention (2/2, reproductible) | la consigne de fin entre dans la requête de recherche : extraits de la spécification GGUF et de l'API `/v1/models`, qui ne décrivent pas de modèles ; sans la consigne, réponse sourcée (BENCHMARKS.md). Question aussi très large (des dizaines de modèles dans 148 documents, 6 extraits) | corrigé le 17/11 à 15 h à la demande du propriétaire : consignes de forme retirées de la seule requête de recherche ; 0/3 → 3/3 réponses sourcées, jeu de référence équivalent (BENCHMARKS) |

Non reproduit comme défaut : « port 9931 » de llama-server — c'est la valeur écrite dans la copie indexée de server-README.md.
Tests ajoutés : `tests/test_chat_adapter.py` (TestInventoryAndDuplicates, TestCitationForms), `tests/test_chat_assistant.py`
(TestDocumentsCatalogue). Pour une question large : choisir la base (`@ia-recherche …`) ou FYGO Assistant (plusieurs recherches).

## 11. Ergonomie : choisir les bases, lire les sources (17/11, 15 h 20)

Constaté sur l'interface réelle avant modification : sélecteur à 17 entrées dont « FYGO RAG · gpt-oss-20b » sans dire les
bases ; pastille « 6 Sources » d'Open WebUI à côté de « Sources citées » qui en listait 3 ; inventaire en bloc dense.

| Ajout | Où | Preuve |
|---|---|---|
| `aide` (ou `/aide`, `?`) : choix actuel, tableau des bases avec la syntaxe `@base` à copier, modèles locaux, exemples — immédiat, sans modèle | FYGO RAG | capture `docs/img/chat/11-aide.png` ; test `TestHelpAndSelection` |
| Inventaire : tableau des bases d'abord, documents en sections repliables (dépliées pour une seule base) | FYGO RAG | `12-inventaire.png` |
| Bloc Sources : « n extraits cités sur m fournis au modèle » (la pastille d'Open WebUI compte les m extraits : elle en a besoin pour ses renvois [n]) | FYGO RAG | `13-sources.png` |
| Sélecteur : « FYGO RAG · toutes les bases · modèle », « FYGO Assistant · modèle … » | adaptateur | test |

Non fait : cases à cocher de bases dans l'interface (demanderait de modifier Open WebUI) ; renumérotation des renvois pour ne
transmettre que les extraits cités (impossible en flux : les renvois sont déjà affichés quand la liste arrive).

## 12. Images depuis le chat — **activées le 17/11 à 16 h** à la demande du propriétaire (ADR-059)

- Outil `image_propose` de FYGO Assistant, proposé **seulement si** le rôle `chat` a le droit `media` (`fygo.toml`,
  `[guardian.roles] chat`) — aujourd'hui non : décision du propriétaire.
- Proposition enregistrée (« Proposition d'image `P-…` »), **rien n'est généré sans « oui »** ; une proposition ne sert qu'une fois.
- Au « oui » : contrôle d'admission revérifié (`Creative.admission`) — mémoire GPU libre et RAM disponible ≥ besoin du
  modèle + marge (`[creative] gpu_margin_gb`, 4 Gio), aucune unité `fygo-eval*`, `fygo-autotune*`, `fygo-bench*` active,
  aucune autre génération (verrou) ; sinon refus motivé, rien n'est lancé. Mesure illisible = refus.
- Génération par Guardian (`media_generate`, rôle `chat`, journalisée), sous bwrap, dans `var/media/chat/` ; image affichée
  par un lien signé de l'adaptateur (`/media/P-….png?s=…`, nom contrôlé, 404 sinon) ; provenance : modèle, licence, graine,
  durée, empreinte, mémoire libre avant.
- **Essai réel** (droit accordé en mémoire seulement, dans un processus d'essai) : proposition par gpt-oss-20b en 3,9 s ;
  « oui » → z-image-turbo, 1024 × 768, 25,9 s ; mémoire GPU libre avant : 79,2 Gio ; image servie par l'adaptateur en
  service (200, 1,5 Mo), fausse signature et chemin hors dossier refusés (404). Tests : `TestImagesFromChat`, `TestAdmission`.
- Activé : `[guardian.roles] chat = ["kb", "mcp", "media"]` (« media » ne couvre que `media_generate`). Désactiver : retirer
  `"media"` puis `systemctl --user restart fygo-chat-adapter`.
- Choix de l'utilisateur : format PNG, JPEG ou WebP ; cadrage carré (1024 × 1024), paysage (1216 × 832), portrait
  (832 × 1216) ou résolution précise (multiples de 16, 256 au moins, 1536 × 1536 au plus), vérifiée **avant** la
  confirmation ; modèle parmi les modèles d'image prêts. Lien « Télécharger » (`&dl=1`). Historique : « montre l'historique
  de mes images » (dates, descriptions, modèles, liens ; aucun chemin interne).
- Validation réelle par Open WebUI : 7 / 7 (`python3 -I chat/validate_images.py`) ; affichage dans la conversation vérifié
  dans Firefox (captures 14 et 15). Détail : docs/RAPPORT-VALIDATION-V0.7.md.

## 13. V0.8, lots A et B — choix des bases et du modèle, documents et citations (17/11, 17 h 30 ; en développement)

**Choix automatique des bases, mesuré avant d'être décidé** (`python3 -m chat.eval_autobase` → `var/autobase-eval.json`, 28
questions à document connu, recherche réelle sur les 4 bases) : la base du bon document est en tête 27 fois sur 28. Une
règle qui **restreint** la recherche aux bases les plus pertinentes a été essayée et **écartée** : 27 / 28 questions avec
un extrait du bon document transmis au modèle, contre 28 / 28 sans restriction (« Sur quel port llama-server écoute-t-il
par défaut ? » : python-docs l'emporte, les deux bons extraits disparaissent). Le choix automatique reste donc le
classement fusionné de toutes les bases ; ce qui change, c'est qu'il est **montré**.

Sous chaque réponse de FYGO RAG (bloc Sources, ou bloc « Recherche » en cas d'abstention) :
- **Documents utilisés** : chaque document cité, sa base, le nombre d'extraits cités ;
- **Choix des bases** : « automatique — retenues d'après la pertinence des extraits : defi-inference (4 extraits,
  pertinence 1,00), ia-recherche (2…) ; non retenues : … », ou « par vous, dans ce message », « plus tôt dans la
  conversation », « par le sélecteur » ; la sélection manuelle (`@base`, plusieurs possibles) est inchangée ;
- **Modèle** : celui qui a répondu, comment il a été choisi, et les `@modèle` pour changer.

FYGO Assistant : les renvois `[base · document #n/m]` deviennent des liens vers l'extrait exact (seulement s'ils
désignent un extrait réel d'une base autorisée) ; les extraits consultés par `kb_search` mais non recopiés par le modèle
sont listés quand même, signalés. `mission_status` donne la progression (« étape 2 / 4 en cours », « contrôles
automatiques », « relecture »), lue dans le journal de la mission.

Sélecteur (lot A) : `scripts/openwebui-models.py` — fiches de modèle d'Open WebUI (nom, description, étiquettes,
suggestions d'accueil) et variantes masquées (`meta.hidden`, toujours utilisables par `@modèle`) : 7 entrées visibles au
lieu de 17. Réversible : `--reset`. **Pas encore appliqué** (voir plus bas).

Essai réel par l'adaptateur, **sans Open WebUI** (`python3 -m chat.validate_choice`, vrais modèles et vraies bases) : 7 / 7
— choix automatique expliqué, `@python-docs`, deux bases, modèle choisi, relance, abstention, renvois de l'assistant ;
tous les liens ouverts et fidèles. La validation par Open WebUI attend le nouveau mot de passe administrateur (changé
par le propriétaire le 17/11 à 17 h 07 ; `var/openwebui/admin-credentials` n'est plus à jour).

## 14. FYGO s'explique lui-même — base « fygo-docs » (17/11, 18 h 45 ; V0.8, lots A et B)

**Constat du propriétaire, reproduit** : « Comment ajouter une nouvelle base documentaire pour le RAG ? » → « Les sources
ne permettent pas de répondre ». Cause vérifiée : la documentation de FYGO n'était indexée nulle part (seul BENCHMARKS.md,
dans `defi-inference`) ; la recherche allait vers `ia-recherche` (articles sur le RAG). Et la procédure n'était écrite
nulle part : seules des mentions de `fygo kb add`.

**Fait** :
- docs/ADMINISTRATION.md — procédures (bases RAG, modèles, skills, MCP, pipelines, sauvegardes, comptes, version,
  images) ; chaque bloc `sh` est **exécuté tel quel** par `scripts/check-admin-guide.py` (`var/admin-guide-check.json`) ;
  affirmations vérifiées dans le code (formats lus, remplacement d'un document modifié, approbation des outils MCP).
- docs/REFERENCE-CLI.md — générée depuis l'aide réelle des 29 commandes (`scripts/cli-reference.py`).
- Base **fygo-docs** (`scripts/kb-fygo-docs.py`) : 31 fichiers d'une liste explicite (procédures, référence, architecture,
  décisions, chat, sécurité, `fygo.toml`, skills, pipelines) ; journaux, notes de travail, `var/` exclus ; contrôle de
  secrets avant indexation (motifs : jetons, clés, mots de passe, longues valeurs hexadécimales hors empreintes, courriels
  réels ; **et** comparaison aux valeurs des secrets locaux réels, en mémoire) : 0 fichier écarté ; mise à jour
  incrémentale (un fichier modifié est réindexé, les autres non). 31 documents, 323 extraits, 6,5 s.
- FYGO Assistant, point d'entrée : consigne « pour FYGO lui-même, la documentation seulement, commandes recopiées et
  citées, ne jamais inventer ; commande documentée d'abord » ; extraits pertinents de fygo-docs **fournis d'office**
  (reclassement ≥ 0,5), montrés dans les sources. Modèle par défaut et premier du sélecteur : `scripts/openwebui-models.py`
  et `DEFAULT_MODELS=fygo-assistant` (pris au prochain redémarrage d'Open WebUI). Choix manuel (`@base`, `@modèle`,
  FYGO RAG) inchangé.

**Mesures** (`python3 -m chat.eval_fygo_docs`, 12 questions d'administration + 2 témoins, par l'adaptateur, sans Open WebUI) :

| Mode | Réponse juste (commandes attendues + renvoi fygo-docs + bon document) | Renvoi | Témoins | Durée médiane |
|---|---|---|---|---|
| Assistant, avant (pas de base fygo-docs) | question exacte : procédure **inventée** (interface, S3, SharePoint) | — | — | 9,3 s |
| Assistant, consigne seule | 10 / 12 | 11 / 12 | — | 8.3 s |
| Assistant, consigne + documentation fournie d'office (**retenu**) | 11 / 12 | 12 / 12 | 2/2 | 7.1 s |
| FYGO RAG, choix automatique des bases | 12 / 12 | 12 / 12 | 2/2 | 5.8 s |

Échec restant de l'assistant : « Comment vérifier qu'un skill fonctionne ? » — il décrit son outil `skill_test` (vrai) au
lieu de la commande `fygo skills test`. Non-régression RAG : les 28 questions de référence donnent exactement les mêmes
résultats (152 extraits du bon document, 28 / 28 couvertes).

Défaut trouvé et corrigé en chemin : l'exemple du guide finissait par `kb drop` (nettoyage de l'essai) et l'assistant le
recopiait dans la procédure ; création et suppression sont maintenant deux blocs distincts, la suppression signalée
irréversible ; l'assistant ne la présente plus que comme une option.

**Reste à faire** : la question exacte et le banc par Open WebUI (identifiants à jour nécessaires, HANDOVER point 13).

## 15. Valider par Open WebUI sans le mot de passe du propriétaire ; échec restant corrigé (17/11, 19 h 15)

**Décision du propriétaire** : son mot de passe administrateur n'est plus enregistré en clair. Les validations passent
par un **compte technique de test** (`scripts/openwebui-test-account.py`, docs/ADMINISTRATION.md section 7) :
- `create` (propriétaire) : mot de passe administrateur saisi sans écho, jamais écrit ; compte `essai-…@fygo.local`,
  rôle Open WebUI « user », mot de passe aléatoire (`var/openwebui/test-account`, 600, 24 h), droit de lecture sur les
  seules fiches FYGO ; applique le sélecteur (FYGO Assistant par défaut et premier).
- `close` (agent, sans administration) : conversations supprimées, mot de passe remplacé par une valeur jetée — Open
  WebUI renouvelle alors le `session_stamp` du compte, ce qui invalide tous ses jetons (vérifié dans son code) —, refus
  vérifiés, fichier effacé. `delete` (propriétaire) : suppression définitive et nettoyage des droits.
- Les validations (`chat.validate`, `chat.validate_images`, `chat.validate_v08`, captures) prennent la session dans
  `chat/owui_session.py` : `OWUI_TOKEN` ou le compte de test, **jamais** `admin-credentials` (test unitaire).
  `scripts/openwebui-revoke-sessions.py` demande désormais le mot de passe sans écho.
- **Essai complet sur une instance Open WebUI jetable** (conteneur séparé, port 8093, données temporaires, supprimés
  ensuite ; l'instance réelle n'a pas été touchée) : création OK ; le compte voit 8 entrées, FYGO Assistant par défaut et
  en tête, administration refusée (401) ; la question exacte posée par cette instance reçoit `kb create` et un renvoi
  fygo-docs ; `close` 5 / 5 ; `delete` : compte supprimé, 0 droit restant.

**Échec restant sur les 12 questions** : « Comment vérifier qu'un skill fonctionne ? » — l'assistant décrivait son
outil `skill_test` au lieu de la commande ; sans la documentation, il inventait même « fygo skill_test ». Cause : confusion
entre noms d'outils du chat et commandes. Correction : (1) le guide dit explicitement « Vérifier qu'un skill fonctionne :
`python3 -m fygo skills test NOM` » (sortie vérifiée : 4 / 4 cas réussis pour `anonymisation`) ; seule, cette précision
ne suffisait pas (11 / 12) ; (2) consigne générale : les noms d'outils ne sont pas des commandes, une commande FYGO
commence par `python3 -m fygo` ; « comment faire » → commandes des extraits d'abord. Mesure après correction :

| Mode | Juste (critère strict : bon document cité) | Commandes attendues | Renvoi fygo-docs | Témoins |
|---|---|---|---|---|
| Assistant, documentation fournie d'office (**retenu**) | **12 / 12** | 12 / 12 | 12 / 12 | 2/2 |
| Assistant, consigne seule | 11 / 12 | 12 / 12 | 12 / 12 | — |
| FYGO RAG, bases automatiques | 11 / 12 | 12 / 12 | 12 / 12 | 2/2 |

Les deux « faux » restants (consigne seule : version ; RAG : révocation des sessions) donnent la bonne commande avec un
renvoi fygo-docs, mais citent un autre document que celui attendu (DECISIONS.md, SECURITY.md) : critère strict, réponses
justes. Le RAG n'a pas changé de code ; ses résultats varient d'une exécution à l'autre (12 puis 11 / 12 sur ce critère).

**Reste** : le passage par l'instance réelle d'Open WebUI (`python3 -m chat.validate_v08` et non-régression) dès que le
propriétaire a lancé `create`.

## 16. Validation réelle par Open WebUI — V0.8 lots A et B (17/11, 20 h 30 → 21 h 50)

Compte technique de test `essai-5e87d5@fygo.local` (rôle user, créé par le propriétaire avec `openwebui-test-account.py
create`), instance réelle (127.0.0.1:8092) ; le mot de passe du propriétaire n'a été ni lu ni enregistré.

| Contrôle (`chat.validate_v08`, passage final) | Résultat |
|---|---|
| Point d'entrée : modèle par défaut, premier de la liste, entrées visibles du compte | FYGO Assistant, FYGO Assistant, 8 entrées FYGO ; administration refusée |
| « Comment ajouter une nouvelle base documentaire pour le RAG ? » — assistant / RAG | réussi / réussi : `kb create`, `kb add`, `kb docs`, aucune suppression dans la procédure ; liens d'extraits fidèles 5/5 et 4/4 |
| 12 questions d'administration — assistant / RAG | **12 / 12** / **12 / 12** (durées médianes 8.3 s / 6.9 s) |
| Choix des bases (3 automatiques, 2 manuels) | 5 / 5 |
| Assistant, tâches existantes (recherche, skill, catalogue) | 3 / 3 |

Non-régression : RAG par l'interface (`chat.validate`, 31 questions) — 28/28 citent le bon document, 40/40 liens fidèles,
cloisonnement 0 source étrangère, 3 abstentions attendues, `@modèle` 3/3, deux bases 3/3 ; « exactes » 26/28 (référence
16 h 32 : 28 ; passages antérieurs 25 à 28) : les deux écarts sont des réponses justes refusées par le correcteur
(« Wikipédia » accentué ; β écrit `0{,}9` en LaTeX), sur `ia-recherche` seule, sans lien avec fygo-docs. Images par
l'interface 7 / 7. Assistant par l'adaptateur 10 / 10. Skills : 7 skills à cas de test, 25 / 25 cas ; 3 skills sans cas de
test (inchangé). Captures : `docs/img/chat/11` à `15`.

**Anomalies trouvées et corrigées pendant la validation**
1. Question « vérifier un skill » : réussie hors interface (12/12), échouée par l'interface (« utilisez l'outil
   skill_test ») : la consigne seule ne suffit pas face à la variabilité du modèle. Correction déterministe :
   `documented_commands` — à une question « comment faire » dont la réponse n'a aucune commande, FYGO ajoute les commandes
   de l'extrait de documentation le plus pertinent, recopiées et citées ; rien sans commande dans l'extrait (tests
   unitaires). Sur les réponses réelles, il ne se déclenche que pour skills et MCP.
2. L'assistant ajoutait « redémarrer l'adaptateur » et « déclarer la base dans fygo.toml » à la procédure : le guide
   mêlait la restriction d'accès (facultative) à la création. Vérifié dans le code : les bases sont relues à chaque
   requête. Guide restructuré (sous-section « Facultatif — restreindre ») ; sur 3 essais, le redémarrage n'apparaît plus
   que comme option de restriction.
3. `scripts/openwebui-models.py` seul lisait encore le mot de passe enregistré : saisie sans écho.
4. Critère de choix des bases trop étroit (même document `server-README.md` dans deux bases) : réponse juste ; noté.

**Compte de test** : `close` 5 / 5 (conversations supprimées, mot de passe jeté, ancien mot de passe et jeton refusés,
fichier effacé). Le compte existe encore, inutilisable, avec ses 15 droits de lecture : sa suppression exige
l'administrateur — `python3 -I scripts/openwebui-test-account.py delete` (propriétaire).

### 16 bis. Suppression du compte de test : défaut de nettoyage des droits, corrigé (17/11, 22 h 20 → 22 h 45)

Le propriétaire a supprimé `essai-5e87d5@fygo.local` (`delete`, 22 h 19) : compte absent, connexion refusée. Mais **15
droits de lecture orphelins** sont restés (ils désignent l'identifiant du compte supprimé : inertes, aucun compte ne les
porte). Causes, vérifiées dans le code d'Open WebUI 0.13.3 et sur instance jetable : `/models/export` renvoie une liste
**vide** à l'administrateur dans cette configuration, et `/model/update` ignore les droits. Corrections
(`scripts/openwebui-models.py`) : fiches et droits lus une à une (`GET /model?id=`), écrits par `/model/access/update` ;
`delete` retire aussi les droits **orphelins** (comptes inexistants, toutes pages de comptes lues ; droits de groupe et
de comptes existants conservés) et contrôle le reste ; ce contrôle comptait toujours 0 (défaut révélé par le test
unitaire, corrigé). Essai sur instance jetable (port 8093, supprimée) : 15 orphelins → 0 ; cycle complet sur fiches
existantes : droits donnés (le compte voit les entrées), `close` 5/5, `delete` → 0 droit, 0 orphelin (lecture de la base).
**Reste** : relancer `delete` sur l'instance réelle (propriétaire) pour retirer les 15 orphelins.
