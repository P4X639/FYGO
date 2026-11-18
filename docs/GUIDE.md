# Guide d'utilisation de FYGO OS

Guide pas à pas, affiché dans la page « Découvrir FYGO » du dashboard (http://127.0.0.1:8090/dashboard/decouvrir).
Les commandes des blocs `sh` sont exécutées telles quelles par `python3 -I scripts/check-admin-guide.py docs/GUIDE.md`
(elles ne modifient rien) ; celles des blocs `bash` modifient le système et sont seulement montrées. Les commandes se
lancent depuis le dossier du projet. Pour l'administration (ajout de modèles, comptes, sauvegardes) : docs/ADMINISTRATION.md.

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
