# V0.28 — « Alpha : une seule plateforme » : préparation de la mission (27/11/2026, NON lancée)

**Statut :** préparée, pas développée. Principe validé par le propriétaire le 27/11 (`docs/V027-CONVERGENCE-V1.0.md` § 8).
Lancement : sur instruction du propriétaire, après la réinitialisation du quota Claude (mardi 1/12, 17 h). Aucune
activation en production sans son accord explicite, étape par étape.

## 1. Objectif et critère de sortie

Faire de FYGO OS **une** plateforme pour un utilisateur non technique : entrer par le chat, trouver le portail, comprendre
les messages, savoir quoi tester et comment signaler un problème.

**Sortie d'alpha (fixée avant tout développement) :**

| # | Critère | Mesure |
|---|---|---|
| A1 | Navigation dans les deux sens | depuis Open WebUI, le portail en 1 clic ; depuis le portail, le chat en 1 clic ; vérifié dans Firefox, à largeur ordinateur **et** mobile (captures) |
| A2 | Accueil à 4 actions | *Poser une question · Ajouter des documents · Lancer une mission · Voir l'état* au-dessus de la ligne de flottaison, ordinateur et mobile |
| A3 | Messages compréhensibles | les refus et erreurs listés au § 3 réécrits ; 0 terme technique (« sources », « RAG », « JSON », « bwrap », « HMAC ») dans les messages destinés à l'utilisateur, vérifié par un test |
| A4 | Mode approfondi préparé | entrée « FYGO approfondi » sélectionnable sur l'**instance d'essai**, servie par qwen3.6 (modèle vérifié dans les évènements) ; mode rapide **inchangé** (D2) |
| A5 | Signalement | une anomalie signalée depuis le chat apparaît au portail avec date et contexte technique minimal, sans le contenu de la conversation sauf accord |
| A6 | Guide et recette | `docs/GUIDE-UTILISATEUR.md` (une page) et `docs/RECETTE-UTILISATEUR.md` relus ; recette exécutable sans terminal |
| A7 | Non-régression | 32 parcours quotidiens au moins au niveau de la V0.23 (31/32) ; suite de tests complète verte ; `release-check` 11/11 |

## 2. Ce qui existe déjà (à réutiliser, pas à redévelopper)

| Besoin | Existant | Écart |
|---|---|---|
| Lien Open WebUI → portail | **bandeau `WEBUI_BANNERS`** dans `scripts/openwebui.sh` (V0.24), activé par `FYGO_CHAT_NAV=1` : **non activé en production** (drop-ins présents : `20-documents.conf`, `25-office.conf` seulement) | simplifier son contenu (4 actions au lieu de 8 entrées techniques) ; drop-in `30-nav.conf` à proposer |
| Connexion au portail depuis le chat | commande `/portail` (`chat/bridge.py`) | la citer dans le bandeau et le guide |
| Lien portail → chat | entrée « Assistant » de la navigation commune (`fygo/portal.html`) | — |
| Modèles du sélecteur | adaptateur `chat/adapter.py` (liste des modèles, `parse_model`) ; forçage d'essai `FYGO_CHAT_MODEL_FORCE` (correctif a3c2bfe) | exposer une entrée « approfondi » qui fixe qwen3.6 sur le parcours rc5 |
| Guide | `docs/GUIDE.md` (157 lignes, orienté technique) | version d'une page pour non technique |
| Parcours quotidiens | 32 parcours (V0.22/V0.23) | rejeu |
| Instance d'essai | `scripts/essai.py`, `scripts/owui-candidate.sh` | — |

## 3. Travaux, dans l'ordre

1. **Navigation** : contenu du bandeau réduit à « FYGO · Accueil · Mes documents · Mes missions · État · Signaler un
   problème » ; page d'accueil du portail à 4 actions ; Modèles, Observatoire, Efficacité regroupés sous
   « Administration ». Fichiers : `scripts/openwebui.sh`, `fygo/portal.html`, `fygo/static/ui.css`.
2. **Mode approfondi (préparation)** : entrée « FYGO approfondi » sur l'instance d'essai ; libellé « plus lent, plus
   précis » ; 5 questions de contrôle pour vérifier le modèle servi. **Pas** de mesure de justesse ici : elle se fait sur
   le jeu n° 14 neuf (beta, B2), avec justesse, latence et citations mesurées séparément par mode.
3. **Messages** : refus des livrables (« nombres hors sources » → « Je n'ai pas trouvé ce chiffre dans vos documents : … »),
   format non activé, document illisible ou trop gros, recherche web refusée, délai dépassé, mission refusée. Inventaire
   par `grep` des chaînes rendues au chat, puis un test qui interdit les termes techniques.
4. **Signalement d'anomalie** : commande `/signaler <texte>` dans le chat (même mécanisme que `/portail`), et bouton
   « Signaler un problème » au portail. Enregistrement : évènement `signalement` (texte saisi, date, compte, dernier modèle
   et parcours, identifiant de conversation) ; page « Signalements » sous Surveillance. **Ne contient pas** la conversation ;
   aucune notification externe du texte (ntfy : compteur seulement).
5. **Guide d'utilisation** (`docs/GUIDE-UTILISATEUR.md`, servi aussi par le portail) : que demander, exemples par
   fonction (question, document, fichier Excel/Word/PowerPoint/PDF/CSV, recherche web, mission), limites dites
   franchement, comment signaler.
6. **Recette utilisateur** (`docs/RECETTE-UTILISATEUR.md`) : voir § 4.
7. **Vérification** : instance d'essai, Firefox ordinateur et mobile (captures), 32 parcours, suite complète ; rapport.
8. **Tableau de bord (M2-R2)** : cache maîtrisé de `/api/dashboard` et suspension des interrogations onglet masqué ; mesure
   avant / après (latence de la route).
9. **Proposition d'activation** au propriétaire : drop-in `30-nav.conf`, portail, adaptateur ; retour arrière par
   composant. Rien n'est activé sans accord.

## 4. Plan de la recette utilisateur (sans connaissance technique)

Une fiche par fonction : *ce que je fais* · *ce que je dois voir* · *OK / pas OK* · *si pas OK : `/signaler …`*. Durée
totale visée : 30 minutes.

| # | Fonction | Exemple de geste | Attendu |
|---|---|---|---|
| U1 | Question simple | « Quelle est la politique de sauvegarde ? » | réponse en moins de 15 s, avec un renvoi cliquable |
| U2 | Mode approfondi | même question en « FYGO approfondi » | réponse plus détaillée, plus lente, renvois |
| U3 | Document joint | joindre un PDF, poser une question | réponse citant la page |
| U4 | PDF numérisé | joindre un scan | texte reconnu, page citée |
| U5 | Fichier Excel | « Fais-moi un Excel de … avec les totaux » | lien ; le fichier s'ouvre ; totaux justes |
| U6 | Graphique (après beta) | « … avec un graphique des ventes » | graphique présent dans Excel / PowerPoint |
| U7 | Word / PDF / PowerPoint | « Rédige un rapport Word sur … » | document structuré (titres, sections) |
| U8 | Recherche web | `/web …` | réponse et sources web |
| U9 | Mission | demander une tâche en plusieurs étapes, répondre « oui » | mission visible au portail, résultat |
| U10 | Portail | bandeau → « État » | page lisible ; retour au chat en 1 clic |
| U11 | Signalement | `/signaler test de recette` | visible au portail |
| U12 | Cloisonnement (après activation de l'identité) | second compte : demander un document du premier | refus |

## 5. Budget et garde-fous

- Environ **120 appels d'outils**, **aucun sous-agent**, aucun banc massif ; 5 questions de contrôle au plus pour le modèle
  approfondi (GPU, verrou `~/experiments/.gpu-bench.lock`, garde thermique inchangée).
- Développement sur une branche `v028` dans un clone `~/experiments/fygo-v028` ; aperçus par `scripts/essai.py` seulement.
- Aucune installation (graphiques et identité : en beta).
- `claude-ntfy mission debut` / `fin` ; aucune nouvelle mission lancée automatiquement.

## 6. Après l'alpha (rappel, beta)

Jeu n° 14 (deux modes, mesures séparées) · dernière tentative outils de données sur un jeu neuf (sinon autre architecture
ou report argumenté) · graphiques natifs XLSX / PPTX et documents professionnels structurés, 20 cas neufs · identité :
activation contrôlée et essai réel à deux comptes · missions : 30 + 8 pannes, reprise au démarrage.

## 7. Compléments issus de M6 (27/11, environ 0,5 jour de plus ; à confirmer au lancement)

Source : `docs/M6-EXPERIENCE-UTILISATEUR.md` § 11.
- **M6-R1 :** sélecteur réduit (19 entrées aujourd'hui) : « FYGO » et « FYGO approfondi » nommés et décrits ; entrées
  techniques masquées ; bases par `@mention`. Complète A4.
- **M6-R2 :** suggestions d'accueil métier, à la place des exemples de développeur (`scripts/openwebui.sh:32`).
- **M6-R4, M6-R9 :** table des messages de refus des livrables et de mission (motif technique gardé dans l'évènement).
  Entre dans A3.
- **M6-R5 :** A1 se lit « largeur mobile **sur la machine** » : tous les services écoutent 127.0.0.1, un smartphone ne
  peut pas joindre FYGO. Le guide le dit.
- **M6-R13 :** images masquées ou annoncées « en essai ».
- **M6-R11, M6-R14 :** glossaire et section « Vos données » du guide.
- **Recette :** U13 (comprendre un refus), U14 (retrouver un fichier de la veille), U15 (supprimer ses documents), U16 (dire
  ce que FYGO ne fait pas).
