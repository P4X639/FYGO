# Guide d'utilisation de FYGO OS

Guide pas à pas, affiché dans la page « Découvrir FYGO » du dashboard (http://127.0.0.1:8090/dashboard/decouvrir).
Les commandes des blocs `sh` sont exécutées telles quelles par `python3 -I scripts/check-admin-guide.py docs/GUIDE.md`
(elles ne modifient rien) ; celles des blocs `bash` modifient le système et sont seulement montrées. Les commandes se
lancent depuis le dossier du projet. Pour l'administration (ajout de modèles, comptes, sauvegardes, minuteurs, surveillance) :
docs/ADMINISTRATION.md. Ce guide décrit la version **0.20** (mise à jour du 25/11/2026) ; une fonction qui n'est pas en service
est signalée comme telle (section « Ce qui n'est pas activé »).

## Démarrer avec FYGO Chat

FYGO Chat est l'interface de conversation : le logiciel libre Open WebUI, relié au RAG de FYGO par un adaptateur.
Ouvrir http://127.0.0.1:8092 dans le navigateur de la machine, puis se connecter avec son compte. Dans le sélecteur en haut
de la conversation :

- **FYGO Assistant** : la porte d'entrée. Il répond en langage courant et utilise les fonctions de FYGO (documents,
  skills, pipelines, missions) ;
- **FYGO RAG · toutes les bases** : réponse fondée sur vos documents, avec les sources citées ;
- **FYGO RAG · une base** : la recherche porte sur cette base seulement.

Le service n'écoute que sur la machine elle-même (127.0.0.1) : il n'est pas accessible depuis Internet.

## Sélectionner un modèle

Un **modèle de langage** est le programme qui rédige les réponses. FYGO en a plusieurs, exécutés sur la machine.
Par défaut, FYGO choisit celui qui a obtenu le meilleur score mesuré. Pour en imposer un, l'écrire au début du message :
`@gpt-oss-120b votre question`, ou choisir « FYGO RAG · toutes les bases · modèle » dans le sélecteur. La liste des modèles
et leur état :

```sh
python3 -m fygo status
```

## Interroger une base RAG

Le **RAG** (génération augmentée par la recherche) consiste à chercher d'abord les passages utiles dans vos documents, puis
à demander au modèle de répondre **uniquement** à partir de ces passages, en les citant. Une **base** est un ensemble de
documents. Dans le chat, nommer la base au début du message : `@python-docs Que fait functools.lru_cache ?` (plusieurs
possibles : `@base1 @base2 …`). Sans base nommée, FYGO choisit d'après la pertinence des passages. La base `veille-ia`
n'est jamais choisie automatiquement : elle se nomme (`@veille-ia`). En ligne de commande :

```sh
python3 -m fygo kb list
python3 -m fygo kb search fygo-docs "sauvegarde complète" -k 2 --mode lexical --no-rerank
```

## Créer et alimenter une base documentaire

Une base se crée en une commande, puis on y ajoute des fichiers (texte, Markdown, PDF, pages HTML…). Elle est utilisable
aussitôt dans le chat, sans redémarrage. Procédure complète et vérifiée : docs/ADMINISTRATION.md, section 1.

```bash
python3 -m fygo kb create ma-base "Description de la base"
python3 -m fygo kb add ma-base chemin/vers/document.pdf --license "interne"
```

## Consulter les sources

Chaque affirmation d'une réponse RAG porte un numéro entre crochets, par exemple [1]. Sous la réponse, la liste
**Sources** donne pour chaque numéro le renvoi `[base · document #extrait/total]` : un lien cliquable ouvre le passage exact
qui a été fourni au modèle. Si les documents ne contiennent pas la réponse, FYGO l'écrit (« Les sources ne permettent pas
de répondre ») au lieu d'inventer.

## Utiliser FYGO Assistant

Choisir **FYGO Assistant** dans le sélecteur, puis demander en langage courant : « Cherche dans la documentation comment
sauvegarder FYGO », « Applique le skill d'anonymisation à ce texte », « Quels modèles sont disponibles ? ». Sous chaque
réponse, la liste **Actions exécutées** montre ce qu'il a fait. Une tâche longue confiée aux agents (une **mission**) est
seulement **proposée** : elle ne démarre que si vous répondez « oui ». Les questions sur FYGO lui-même sont traitées avec
la documentation (base `fygo-docs`), citée.

## Le portail et la rubrique « À propos »

La page d'accueil de l'interface locale, http://127.0.0.1:8090/, est le **portail** : les fonctions de FYGO rangées en
12 catégories d'usage, avec un champ de recherche « Que voulez-vous faire ? » qui oriente vers la bonne page. Le bandeau de
version indique, par exemple, « FYGO OS 0.19 en production (v019-rc2) · dernière version publiée 0.7.0 · commit en
service … » : la version en production est la dernière étiquette `vNNN-rcN` contenue dans le commit **chargé** par
l'interface (et non le dernier commit du dépôt) ; « dernière version publiée » est la dernière étiquette `vX.Y.Z`.
La rubrique **À propos** (http://127.0.0.1:8090/a-propos) présente FYGO en trois niveaux de détail ; l'ancienne
présentation reste à http://127.0.0.1:8090/a-propos/classique.

```sh
python3 -m fygo version
```

## Suivre l'état de FYGO : la Surveillance

Page http://127.0.0.1:8090/surveillance (lien « Surveillance » du portail et de la navigation commune). Un collecteur léger,
**sans modèle de langage**, relève l'état de la machine **toutes les 5 minutes** (minuteur `fygo-surveillance.timer`) et
l'enregistre dans `var/surveillance.db`. La page a 12 onglets : Vue générale, Services, Ressources, Modèles et inférence,
RAG et Assistant, Observatoire IA, Missions et agents, Sécurité et sauvegardes, Journal unifié, Incidents, Historique,
Efficacité.

- Chaque information porte sa **nature** : réelle (mesurée), déduite, ancienne ou indisponible, avec sa date de mesure ;
  une valeur non mesurée n'est jamais affichée comme 0.
- Les **incidents** ont trois niveaux, sont dédupliqués et se referment seuls au retour à la normale ; les incidents
  récurrents sur 7 jours et les faux positifs probables sont signalés.
- L'**Historique** (24 h, 7 j, 30 j) montre les périodes sans mesure (machine arrêtée, collecteur absent) comme des
  trous, et non comme des valeurs.
- L'onglet **Efficacité** affiche le bilan chiffré des chantiers de la V0.19 (docs/V019-EFFICACITE.json), en distinguant
  « mesuré », « estimé » et « indisponible ».
- Les **notifications** (ntfy) sont préparées mais **désactivées** : les alertes restent dans l'interface.

En ligne de commande (lecture seule) : `python3 -m fygo surveillance etat` (état courant) et
`python3 -m fygo surveillance incidents` (incidents). Bilan d'une période : docs/ADMINISTRATION.md, section 10.

## Consulter l'Observatoire IA

Page http://127.0.0.1:8090/observatoire : un état de l'art de l'IA tenu à jour **chaque jour vers 7 h 40** à partir de
sources publiques (GitHub, Hugging Face, classements, tarifs publiés). Sept onglets : Résumé, GitHub émergents, Évolutions
des IA (dix assistants suivis), Classements (SWE-bench, LMArena…), Tarifs, Pistes FYGO, Sources et fiabilité.

- Chaque chiffre a sa **provenance** (source, date, lien) ; un prix non vérifié ou non publié en jetons est signalé comme
  tel ; une section dont la collecte est en retard est marquée « en retard ».
- **Pistes FYGO** : propositions explicables pour la feuille de route de FYGO ; **rien n'est installé ni modifié**
  automatiquement.
- Le contenu est public et **non vérifié** par FYGO : le confirmer à la source.

```sh
python3 -m fygo intel observatoire --resume
```

## Lancer et suivre une mission

Une **mission** confie un objectif à plusieurs agents (plan, étapes, relecture). Page http://127.0.0.1:8090/missions :
lancement, estimation avant de démarrer, suivi en direct, livrables. Depuis la V0.19, une mission n'est déclarée
**« terminée »** que si ses **critères de sortie** sont satisfaits (plan, étapes, contrôles, relecture, livrables) : un
livrable annoncé mais vide ou absent la fait échouer. Un second lancement du même objectif est refusé tant que le premier
tourne. Une mission dont le processus vit mais n'écrit plus rien au-delà du délai prévu est affichée **« bloquée »**.
Depuis le chat, FYGO Assistant **propose** une mission ; elle ne démarre qu'après « oui ».

## Comprendre agents, skills, MCP et pipelines

- **Agent** : un modèle à qui on donne un rôle (planificateur, chercheur, développeur, relecteur…) et des outils
  autorisés. Une mission fait travailler plusieurs agents à tour de rôle ; Guardian vérifie chaque action.
- **Skill** : une compétence décrite dans un fichier `SKILL.md` (consignes, et parfois un script exécuté isolé), par
  exemple anonymiser un texte ou vérifier des sources.
- **MCP** (Model Context Protocol) : un standard ouvert pour brancher des outils externes ; chaque serveur MCP n'est
  accessible qu'aux rôles autorisés.
- **Pipeline** : une chaîne réutilisable (préparation, recherche, réponse, contrôle) décrite dans `pipelines/`.

```sh
python3 -m fygo skills list
python3 -m fygo mcp-client list
python3 -m fygo pipeline list
```

## Consulter la veille IA

Chaque matin, FYGO collecte des sources publiques (annonces, publications, nouvelles versions des logiciels utilisés),
les résume et les classe. Pages : http://127.0.0.1:8090/dashboard/veille (actualités et publications) et
http://127.0.0.1:8090/dashboard/innovations (projets, versions, modèles). Boutons Garder, À analyser, Lu, Ignorer ; le
menu « Demander à FYGO » ouvre FYGO Assistant avec l'élément en contexte. Le contenu de la veille est public et **non
vérifié** : à confirmer à la source (lien). État de la dernière exécution :

```sh
python3 -m fygo intel status
```

## Interpréter les recommandations d'optimisation

Page http://127.0.0.1:8090/dashboard/optimisation. Chaque recommandation est notée sur six critères pondérés (gains,
compatibilité avec la machine, qualité, maturité, ressources, licence) ; les pondérations se modifient sur la page.
Chaque critère indique la **nature de sa preuve** : affirmation des auteurs, hypothèse, fait vérifié, ou mesure locale ;
un critère inconnu compte zéro. **Un gain n'est jamais présenté comme confirmé** tant qu'il n'a pas été mesuré sur
cette machine. Rien n'est installé automatiquement : la décision revient au propriétaire.

## Comprendre les benchmarks

Un **banc** mesure un modèle sur cette machine : vitesse de génération (jetons par seconde), temps avant le premier mot,
lecture d'un long texte, qualité sur des questions à réponse vérifiable, fidélité du RAG, mémoire utilisée. Page
http://127.0.0.1:8090/dashboard/bancs. Deux bancs se comparent ; un écart n'est déclaré « gain » ou « perte » que s'il
dépasse le bruit de mesure (sinon : « pas de différence mesurable »). Protocole : docs/PROTOCOLE-COMPARAISON.md.

```sh
python3 -m fygo intel compare --ids 4 5
```

## Consulter les journaux et diagnostics

- Version, canal (stable ou développement), commit :

```sh
python3 -m fygo version
```

- Supervision complète (services, modèles, ressources, performances, incidents) : http://127.0.0.1:8090/dashboard.
- Diagnostic du moteur, du GPU, de l'isolation et des services : `python3 -m fygo doctor`.
- Journaux d'un service :

```bash
journalctl --user -u fygo-chat-adapter -n 50 --no-pager
```

## Ce qui n'est pas activé (état au 25/11/2026)

Ces fonctions existent dans le code mais **ne sont pas en service** ; leur activation est une décision du propriétaire :

- **palier 5 de FYGO Assistant** (variantes « rc2 » et « rc3 ») : mesuré, non recommandé en l'état (trop de refus
  injustifiés) ; l'Assistant en service est celui du palier 4 ;
- **outils de données dans le chat** (`[chat] outils_donnees`) : non recommandé (chiffres faux sans avertissement) ;
- **mémoire de conversation** (`FYGO_CHAT_MEMORY`) ;
- **identité web** (`identity = "off"`) et plusieurs comptes avec droits distincts (docs/MULTI-UTILISATEURS.md) ;
- **retouche d'images depuis le chat** (`[creative.edit] chat = false`) ; la génération d'images reste possible après « oui » ;
- **confirmation du plan des missions** (`plan_confirmation`), **mise « à relire » d'un livrable de mission dont un chiffre est
  introuvable dans les sources** (`claims_blocking = false` : le chiffre est seulement signalé) et **liens externes** dans les réponses (`liens_externes`) ;
- **notifications** de la Surveillance (ntfy).
