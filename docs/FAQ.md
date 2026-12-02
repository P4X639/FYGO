# FAQ — questions fréquentes sur FYGO OS

Affichée et consultable dans la page « Découvrir FYGO » (http://127.0.0.1:8090/dashboard/decouvrir). Chaque réponse
renvoie au document qui fait foi. Une question par titre de niveau 3.

### Qu'est-ce que FYGO OS, en une phrase ?

Un ensemble de logiciels installé sur une seule machine qui fait fonctionner des modèles d'intelligence artificielle
**localement** (sans service payant en ligne), les relie aux documents de son propriétaire, et mesure tout ce qu'il fait.
Ce n'est ni un système d'exploitation au sens de Windows ou Linux, ni un simple chatbot (docs/VISION.md).

### Mes documents et mes questions sortent-ils de la machine ?

Non pour l'essentiel : les modèles, la recherche dans les documents et l'interface tournent sur la machine et
n'écoutent que sur l'adresse locale 127.0.0.1. Deux fonctions joignent Internet, en lecture seule : la recherche web
(par un moteur SearXNG local qui interroge des moteurs publics, avec une liste de termes interdits, `[search] deny_terms`)
et la veille IA (sources publiques approuvées). Aucun contenu de vos bases n'est envoyé (docs/SECURITY.md).

### Faut-il une connexion Internet ?

Pas pour converser, interroger vos documents ou lancer des agents : tout est local. Internet sert seulement à la
recherche web et à la veille quotidienne.

### Combien cela coûte-t-il à l'usage ?

Rien de plus que l'électricité de la machine : aucune API payante n'est utilisée. Le budget externe est fixé à zéro
euro ; les fournisseurs « cloud » présents dans FYGO sont **simulés** (`sim-cloud`), pour démontrer le routage et les
budgets sans dépense (docs/DECISIONS.md).

### Quelle est la différence entre FYGO Chat, FYGO RAG et FYGO Assistant ?

FYGO Chat est l'interface (Open WebUI). Dans le sélecteur, « FYGO RAG » répond à partir de vos documents en citant ses
sources ; « FYGO Assistant » comprend une demande en langage courant et utilise les fonctions de FYGO (recherche
documentaire, skills, pipelines, propositions de missions), en listant les actions exécutées (docs/CHAT.md).

### Pourquoi une réponse dit-elle « Les sources ne permettent pas de répondre » ?

Parce que les passages retrouvés dans vos documents ne contiennent pas la réponse. FYGO préfère le dire plutôt que
d'inventer. Essayer de nommer la bonne base (`@base`), de reformuler, ou d'ajouter le document manquant (guide,
« Créer et alimenter une base documentaire »).

### Comment savoir si une fonction marche vraiment ?

Chaque fonction porte un état : **opérationnel** (exécuté en réel sur cette machine), **expérimental** (fonctionne, peu
de recul), **simulé** (démonstration sans effet réel), **planifié** (prévu, pas encore fait). Les tableaux de la page
« Découvrir FYGO » et du dashboard sont lus dans docs/V0.1.md, docs/V0.2.md et docs/ROADMAP.md.

### Qui développe FYGO OS ?

Le propriétaire de la machine conçoit et pilote le projet : objectifs, priorités, règles de sécurité et validation des
décisions (directives datées dans CLAUDE.md, accords consignés dans HANDOVER.md). Le code et la
documentation sont écrits par un assistant IA de développement (Claude, d'Anthropic, utilisé par Claude Code) sous un
compte dédié sans droits d'administration ; chaque commit est cosigné par l'assistant. Les chiffres sont lus dans Git
sur la page « Découvrir FYGO ».

### Où sont le code source et la documentation ?

Dans le dépôt Git local de la machine (chemin affiché sur la fiche d'identité). Il n'y a **pas de dépôt distant** et
rien n'est publié. La documentation est dans `docs/` et consultable depuis la page « Découvrir FYGO » (recherche et
lecture des documents de la base `fygo-docs`).

### FYGO OS est-il un logiciel libre ?

Oui : depuis le 02/12/2026, **FYGO OS est distribué sous licence Apache 2.0** (fichiers `LICENSE` et `NOTICE` à la racine
du dépôt). Il réutilise de nombreux logiciels libres et modèles ouverts (liste et licences sur la page, rubrique
« Développement et open source ») : ils gardent leurs propres licences.

### La veille IA est-elle mélangée avec mes documents ?

Non. Elle est rangée dans une base séparée, `veille-ia`, qui n'est jamais choisie automatiquement : elle ne sert que si
on la nomme (`@veille-ia`). Son contenu est public et non vérifié (docs/INTELLIGENCE.md).

### Que faire si un service ne répond pas ?

Ouvrir le dashboard (état des services) ou lancer `python3 -m fygo doctor`. Un service se redémarre avec
`systemctl --user restart fygo-ui` (dashboard), `fygo-llm` (modèles) ou `fygo-chat-adapter` (chat). Journaux :
`journalctl --user -u NOM -n 50`. La page Surveillance (http://127.0.0.1:8090/surveillance) montre l'état des services,
les incidents ouverts et l'historique (docs/ADMINISTRATION.md, sections 8 et 10).

### Comment revenir en arrière après une modification ?

Chaque changement est un commit Git local ; les versions publiées portent une étiquette (`v0.7.0`). La base FYGO est
sauvegardée chaque nuit (minuterie `fygo-backup`) ; une sauvegarde complète (dépôt, bases RAG, conversations,
configuration) se fait à la demande avec `scripts/fygo-snapshot.py` et se vérifie par restauration
(docs/ADMINISTRATION.md, section 6). Procédures de retour arrière : docs/ROLLBACK.md.

### Pourquoi le GPU fonctionne-t-il avec Vulkan et pas avec ROCm ?

Vulkan est le moteur en service et il a été mesuré. ROCm (l'environnement de calcul d'AMD) n'est pas installé : il
pourrait accélérer la lecture des longs textes mais ralentir la génération ; son installation attend l'accord du
propriétaire et une mesure (docs/ROCM-ANALYSE.md).

### Que veulent dire « jeton », « embedding » et « reranking » ?

Un **jeton** est un morceau de mot : les modèles lisent et écrivent par jetons (« 75 jetons par seconde » ≈ une
cinquantaine de mots par seconde). Un **embedding** est une représentation numérique du sens d'un texte, qui permet de
retrouver des passages proches par le sens et non seulement par les mots. Le **reranking** (reclassement) est une
seconde passe qui réordonne les passages trouvés par pertinence.

### Quelle version de FYGO est en service ?

`python3 -m fygo version`, le bandeau du portail ou la page « À propos » : « FYGO OS 0.19 en production (v019-rc2) ·
dernière version publiée 0.7.0 · commit en service … ». La version en production est la dernière étiquette `vNNN-rcN`
contenue dans le commit **chargé** par l'interface ; la version publiée est la dernière étiquette `vX.Y.Z`. Les étiquettes
Git sont la seule source de vérité depuis la V0.16 (docs/ADMINISTRATION.md, section 8).

### Comment savoir si FYGO fonctionne bien en ce moment ?

Ouvrir la page **Surveillance** (http://127.0.0.1:8090/surveillance) : un collecteur sans modèle de langage relève toutes
les 5 minutes les services, les ressources, les modèles, le RAG, l'Observatoire, les missions, la sécurité et les
sauvegardes. Chaque valeur indique sa nature (réelle, déduite, ancienne, indisponible) ; les incidents ont trois niveaux
et se referment seuls. Les notifications ntfy sont **désactivées** : les alertes ne sont visibles que dans l'interface
(docs/ADMINISTRATION.md, section 10).

### Pourquoi la Surveillance montre-t-elle un trou dans l'historique ?

Parce qu'aucune mesure n'a été prise pendant cette période, le plus souvent parce que la machine était arrêtée. FYGO
affiche ces périodes comme des trous, jamais comme des valeurs à zéro. Le bilan
`python3 scripts/surveillance-bilan.py --heures 24` les compte comme interruptions (depuis la V0.20) et distingue un arrêt
de la machine d'une panne du collecteur.

### À quoi sert l'Observatoire IA ?

À suivre chaque jour l'état de l'art de l'IA à partir de sources publiques : projets GitHub émergents, évolutions de dix
assistants, classements (SWE-bench, LMArena…), tarifs, et des « Pistes FYGO » pour la feuille de route. La collecte
automatique a lieu vers 7 h 40 ; chaque chiffre garde sa source et sa date, et rien n'est installé automatiquement
(http://127.0.0.1:8090/observatoire ; docs/ADMINISTRATION.md, section 12).

### Pourquoi la veille du matin a-t-elle perdu des sources après un redémarrage ?

Avant la V0.20, les collectes rattrapées au démarrage partaient avant que le réseau soit prêt (25/11 : 16 sources sur 56
en échec de résolution DNS). Depuis, la veille et l'Observatoire attendent la résolution DNS jusqu'à 300 s
(`python3 -m fygo.reseau`) ; sans réseau, la collecte est relancée 10 min plus tard, 3 fois au plus en 2 h, puis l'échec
apparaît dans la Surveillance (docs/ADMINISTRATION.md, section 11).

### Une mission marquée « terminée » a-t-elle vraiment tout fait ?

Depuis la V0.19, oui pour ce qui est vérifiable : une mission n'est « terminée » que si ses critères de sortie sont
satisfaits (plan, étapes, contrôles, relecture, livrables annoncés présents et non vides). Sinon elle échoue, avec le
motif. Un second lancement du même objectif est refusé tant que le premier tourne, et une mission vivante mais muette trop
longtemps est affichée « bloquée » (docs/V019-MISSIONS-FIABILITE.md).

### Quelles fonctions existent mais ne sont pas activées ?

Le palier 5 de FYGO Assistant (non recommandé en l'état), les outils de données dans le chat, la mémoire de conversation,
l'identité web et les comptes multiples, la retouche d'images depuis le chat, la confirmation du plan des missions et les
notifications de la Surveillance. Leur activation revient au propriétaire (liste et réglages : docs/ADMINISTRATION.md,
section 14).

### Qu'a changé le réglage « ubatch = 2048 » ?

Activé le 25/11 sur le serveur de modèles, il accélère la lecture des longues invites (−8,8 % pour gpt-oss-20b, −24 % pour
qwen3.6, mesuré en production) sans changer la vitesse de génération, pour 0,5 à 0,6 Gio de mémoire graphique en plus par
modèle. Retour arrière : commenter la ligne dans `fygo.toml` et redémarrer fygo-llm (docs/ADMINISTRATION.md, section 13).
