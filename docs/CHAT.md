# FYGO Chat — interface conversationnelle sur le RAG existant

Directive complémentaire du 2026-11-17 (priorité secondaire). État : **prototype validé en réel, non mis en
service** — la mise en service permanente est une décision du propriétaire (section 7).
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

- **Le noyau n'est pas modifié** : `chat/` est un dossier à part ; `fygo/` n'a pas changé d'une ligne.
- **Une seule source de vérité** : l'interface ne stocke aucun document et aucun vecteur. Son RAG interne, Ollama, la
  recherche web, la génération d'images, l'interpréteur de code, les mémoires, les connexions directes et la
  vérification de mise à jour sont désactivés par configuration.
- **Choix des bases** : le sélecteur de modèles propose « FYGO RAG · toutes les bases » et une entrée par base
  autorisée ; pour interroger plusieurs bases précises, commencer la question par `@base1 @base2`.
- **Choix du modèle** : en mode RAG, le routeur de FYGO choisit le modèle local. Les modèles locaux sont aussi
  proposés un par un, « sans documents », pour une conversation libre.
- **Sources** : seuls les extraits réellement cités par le modèle sont listés ; chaque source est un lien vers la page
  de l'extrait exact (texte indexé, base, document, origine, licence, extraits voisins). Un renvoi vers un extrait
  qui n'a pas été fourni est signalé, jamais lié.
- **Droits** : les bases visibles sont celles du rôle `chat` dans `[knowledge.access]` de `fygo.toml` (absent :
  toutes). Exemple pour n'ouvrir que deux bases : `chat = ["python-docs", "inference-locale"]`. Une base non
  autorisée disparaît du sélecteur, est refusée (403) si on la nomme, et ses liens d'extraits cessent de répondre.
- **Réseau** : les deux services n'écoutent que sur 127.0.0.1. Le conteneur ne voit de l'hôte que le port de
  l'adaptateur (`pasta -T`).

## 4. Exploitation

```bash
# démarrer (hors bac à sable)
systemd-run --user --unit fygo-chat-adapter --collect --working-directory="$PWD" /usr/bin/python3 -m chat.adapter
scripts/openwebui.sh start          # puis ouvrir http://127.0.0.1:8092 ; le premier compte créé est administrateur
scripts/openwebui.sh status | stop
# fermer les inscriptions une fois le compte du propriétaire créé
FYGO_OPENWEBUI_SIGNUP=false scripts/openwebui.sh start
# validation et captures
OWUI_TOKEN=… python3 -m chat.validate > var/chat-validation.json
OWUI_TOKEN=… ~/upstream/venv-tools/bin/python chat/screenshots.py docs/img/chat
```

Mise en service permanente (non faite) : copier `deploy/fygo-chat-adapter.service` et `deploy/fygo-chat.service` dans
`~/.config/systemd/user/`, puis `systemctl --user enable --now fygo-chat-adapter fygo-chat`.

Sauvegardes : `fygo backup` continue de couvrir la base FYGO. Les conversations de l'interface sont dans
`var/openwebui/data/webui.db` (hors dépôt Git, **non couvertes** par `fygo backup` : à ajouter si le service est adopté).

## 5. Retour arrière et désinstallation

```bash
scripts/openwebui.sh stop                       # arrête et retire le conteneur
systemctl --user stop fygo-chat-adapter         # arrête l'adaptateur
scripts/openwebui.sh purge                      # efface comptes et conversations de l'interface (pas les bases FYGO)
podman rmi ghcr.io/open-webui/open-webui:v0.13.3-slim
rm -f var/chat-adapter-key
# si les unités ont été installées :
systemctl --user disable --now fygo-chat fygo-chat-adapter; rm ~/.config/systemd/user/fygo-chat*.service
```

Rien d'autre n'a été touché : ni `fygo/`, ni `fygo.toml`, ni les services `fygo-llm`, `fygo-ui`, `fygo-search`,
ni la base. Retirer le code : `git revert` du commit qui ajoute `chat/`.

## 6. Rapport de tests et de performances (mesuré le 17/11, 8 h 05 à 8 h 50)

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
- **Ce qui n'a pas été testé** : plusieurs utilisateurs simultanés ; une conversation longue (la relance s'appuie sur la
  question précédente, essayée à la main seulement) ; un redémarrage de la machine ; un usage par un humain.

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

Défauts vus sur les captures : quelques libellés d'Open WebUI restent en anglais (« Search workspace… ») ; l'en-tête
indique « 6 Sources » car l'interface compte tous les extraits fournis au modèle, le bloc « Sources citées » ne
listant que ceux qu'il a cités.

## 7. État par rapport à la directive, et ce qui reste à décider

| Attendu | État |
|---|---|
| Questions en langage naturel, réponses avec sources exactes et vérifiables, extraits affichés | **fait, mesuré** |
| Choisir une ou plusieurs bases autorisées | **fait** : une base ou toutes par le sélecteur ; plusieurs par `@base` (pas de cases à cocher) |
| Historique conservé et recherchable | **fait** (fonction d'Open WebUI, vue sur capture) |
| Choix entre modèles locaux | **partiel** : oui en conversation libre ; en mode RAG, c'est le routeur de FYGO qui choisit |
| Responsive, français, clair et sombre | **fait** (captures) ; traduction française d'Open WebUI incomplète par endroits |
| Ajout ultérieur de documents sous validation | **prévu, non fait** : l'ingestion reste `fygo kb add` ; rien n'est téléversé par l'interface |
| Agents FYGO, recherche web, FYGO Creative | **prévu, non fait** : par le serveur MCP de FYGO, qu'Open WebUI sait appeler |
| Service indépendant, réversible, isolé, noyau non modifié, local seulement | **fait** |
| Mise en service | **non faite** : prototype arrêté, compte d'essai effacé, aucune unité installée |

**Proposition de mise en service** (à décider par le propriétaire) : lancer les deux commandes de la section 4, créer
votre compte sur http://127.0.0.1:8092 (le premier compte est administrateur), relancer avec
`FYGO_OPENWEBUI_SIGNUP=false`, puis installer les deux unités si l'interface convient.
