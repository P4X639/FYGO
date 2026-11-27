# Guide d'utilisation de FYGO

FYGO est un assistant qui fonctionne entièrement sur cette machine. Vos questions, vos documents et les réponses ne
quittent pas l'ordinateur, sauf la recherche web quand vous la demandez (seule votre requête part).

## Les deux adresses

- **Le chat** : http://127.0.0.1:8092. Pour poser des questions, joindre des documents, demander un fichier.
- **Le portail** : http://127.0.0.1:8090. Pour vos documents rangés, vos missions, l'état de FYGO et l'aide.

## Poser une question

- Écrivez votre question. FYGO cherche dans les documents de l'installation et cite les passages utilisés, avec un lien
  vers chaque extrait. Si l'information n'y est pas, il le dit au lieu d'inventer.
- Pour viser une collection précise, commencez par son nom précédé de `@`, par exemple `@fygo-docs`.
- Une réponse prend en général une dizaine de secondes.
- **FYGO approfondi** (quand il est proposé dans le choix du modèle) : plus lent, pour les questions difficiles.

## Travailler sur un document

1. Cliquez sur le trombone et joignez un fichier : texte, PDF (y compris numérisé), Word, Excel, PowerPoint ou CSV.
   Jusqu'à 5 fichiers de 20 Mio.
2. Posez votre question : la réponse cite les pages ou les sections utilisées.
3. Le document est **temporaire** : il n'est pas ajouté aux collections et il est effacé automatiquement. Écrivez
   « supprime mes documents » pour l'effacer tout de suite.
4. Pour le garder, demandez-le : il est déposé dans la boîte du portail (page **Documents**), où vous confirmez l'ajout.

## Obtenir un fichier

Demandez « fais-moi un Excel… », « rédige un Word… », un PowerPoint, un PDF ou un CSV. FYGO fournit un lien de
téléchargement. Il **n'invente jamais un chiffre** : si une valeur manque, il vous la demande au lieu de créer le fichier.

## Chercher sur le web

Commencez votre message par `/web`, ou écrivez « cherche sur internet… ». Les résultats externes sont présentés à part,
avec leur lien et leur date.

## Confier une mission

Demandez une tâche en plusieurs étapes (« fais un rapport sur… », « compare… »). FYGO **propose** la mission ; rien n'est
lancé tant que vous n'avez pas répondu **oui**. Suivez-la dans le portail, page **Missions**, et lisez le résultat :
une mission terminée n'est pas forcément réussie.

## Savoir si tout va bien

Portail, **Voir l'état** : l'état de chaque service. « Inconnu » veut dire « pas assez de mesures », pas « tout va bien ».

## Signaler un problème

Dans le chat, écrivez `/signaler` suivi d'une courte description (« /signaler le fichier Excel ne s'ouvre pas »). Seuls
la date, votre texte et la version de FYGO sont enregistrés ; la conversation n'est pas transmise.

## Ce qui est en essai ou pas encore disponible

- **Génération d'images** : en essai, pas toujours disponible (elle attend que la carte graphique soit libre).
- **Comptes séparés** : pas encore. Ne créez pas de second compte dans le chat : aujourd'hui, tout compte voit les mêmes
  documents que le propriétaire.
- Les outils d'analyse de fichiers de données dans le chat ne sont pas activés.

## Vos données

- Tout est enregistré sur cette machine, dans le dossier de FYGO. Rien n'est envoyé à un service d'IA extérieur.
- Les documents joints dans le chat sont temporaires ; les collections ne changent que sur votre confirmation.
- Les conversations restent dans le chat ; vous pouvez les supprimer depuis la liste des conversations.

## Petit lexique

- **Collection** : un ensemble de documents rangés que FYGO consulte (appelée « base » dans le portail).
- **Extrait** : le passage d'un document sur lequel s'appuie une réponse ; le lien l'affiche.
- **Mission** : une tâche en plusieurs étapes que FYGO exécute après votre « oui ».
- **Modèle** : le programme d'IA qui rédige les réponses ; il tourne sur cette machine.

Guide détaillé pour les utilisateurs avancés : `docs/GUIDE.md`. Administration : `docs/ADMINISTRATION.md`.
