# FYGO OS — démarrage rapide (usage quotidien)

> **Remplacé pour les utilisateurs** par `docs/GUIDE-UTILISATEUR.md` (V0.28, une page, aussi affiché par la page **Aide** du
> portail). Ce document reste la fiche technique de l'administrateur jusqu'au lot L6.

Ce guide décrit ce qui **fonctionne réellement en production** depuis le 26/11/2026 (V0.21 fusionnée, configuration de la
V0.22). Tout passe par la boucle locale de la machine : rien n'est exposé sur Internet.

## 1. Les deux adresses à retenir

| Usage | Adresse |
|---|---|
| **Discuter, poser des questions, joindre des documents** | http://127.0.0.1:8092 (FYGO Chat, Open WebUI) |
| **Tout le reste** : missions, bases documentaires, Observatoire, Surveillance, Efficacité, modèles, compétences | http://127.0.0.1:8090 (portail FYGO) |

Le modèle sélectionné par défaut dans le chat est **fygo-assistant** : c'est celui qu'il faut utiliser au quotidien.

## 2. Poser une question

- **Question libre.** Écrivez-la. L'Assistant (palier 5, rc5) cherche lui-même dans les bases locales et répond avec des
  **renvois cliquables** vers les extraits utilisés. Quand l'information n'y est pas, il le dit au lieu d'inventer.
- **Viser une base.** Commencez par `@nom-de-la-base` (`@python-docs`, `@fygo-docs`, `@inference-locale`,
  `@ia-recherche`, `@veille-ia`, `@defi-inference`). Plusieurs bases : `@base1 @base2 …`.
- **Temps de réponse.** 11 s en médiane, 30 s au plus dans 95 % des cas (mesuré sur le jeu n° 11). Entre 8 h et 22 h, le
  modèle reste chargé : la première réponse de la journée n'attend plus le réveil, environ 6 s de moins.

## 3. Travailler sur un document

1. Cliquez sur le trombone et joignez un fichier **TXT, Markdown, CSV, PDF ou DOCX**. Limites : 20 Mio, 5 fichiers.
2. Posez votre question. La réponse cite les passages du document.
3. Le document est **temporaire** par défaut : il n'est pas ajouté aux bases et il est purgé automatiquement.
4. Pour le garder dans une base, demandez-le explicitement. Le document passe dans la boîte de dépôt, et vous confirmez
   l'ajout dans le portail, page **Import**.

Depuis les 26 et 27/11, XLSX, PPTX et PDF numérisés (OCR) sont aussi lus ; renvois avec page ou section, questions de
suite sur le même document, « supprime mes documents » pour effacer tout de suite les fichiers temporaires (M8-R3, corrigé en V0.28).

## 4. Chercher sur le web

- La recherche web n'a lieu **que si vous la demandez** : commencez par `/web`, ou écrivez « cherche sur internet … ».
- Seule votre requête part vers les moteurs (via le SearXNG local), jamais vos documents ni la conversation.
- Les sources externes sont présentées à part, avec leur lien et leur date.

## 5. Déléguer une mission

1. Demandez une tâche longue : « fais un rapport sur … », « compare … ».
2. L'Assistant **propose** une mission ; rien n'est lancé tant que vous n'avez pas répondu **oui**.
3. Suivez-la dans le portail, page **Missions**. Une mission « terminée » n'est pas forcément « réussie » : lisez le
   livrable et les contrôles affichés.

## 6. Savoir si tout va bien

- **Portail → Surveillance** : l'état global. « inconnu » signifie qu'il n'y a pas assez de mesures, pas que tout va bien.
- **Portail → Efficacité** : les dernières mesures de justesse, de latence et de ressources.
- En ligne de commande : `python3 -m fygo doctor`, puis `python3 -m fygo release-check`.

## 7. Ce qui reste désactivé

- Outils d'analyse de fichiers de données dans le chat : prêts sur la candidate (97,8 % de bout en bout), en attente de
  l'accord du propriétaire.
- Comptes multiples avec cloisonnement par compte (jalon J5). **Ne créez pas de second compte Open WebUI** avant
  l'identité par compte : aujourd'hui, tout compte est traité comme le propriétaire.
- Génération d'images.

## 8. En cas de problème

Chaque fonction activée le 26/11 se retire seule, sans toucher aux autres. Les procédures sont dans HANDOVER.md, section
« Mission V0.22 ».

| Fonction | Retour arrière |
|---|---|
| rc5 | Supprimer `~/.config/systemd/user/fygo-chat-adapter.service.d/10-palier5-rc5.conf`, puis `systemctl --user daemon-reload && systemctl --user restart fygo-chat-adapter` |
| Documents joints | Fichiers `20-documents.conf` de l'adaptateur et de `fygo-chat` |
| Recherche web | `30-web.conf` |
| Veille planifiée | `systemctl --user disable --now fygo-watch.timer` |
