# Console des missions et import guidé (V0.9, branche `v09`)

Statut : **développé et testé** (tests unitaires, scénarios d'intégration sur instance d'essai). **Non déployé.**
Les actions (annuler, reprendre, proposer, déposer, indexer) n'existent qu'avec l'identité web active
(`[ui] auth = "session"`) et `actions = true` ; en mode « off » (production actuelle) les pages sont en lecture seule.

## Console des missions `/missions`

| Fonction | Où | Preuve |
|---|---|---|
| Liste et filtres par statut, progression, durée, processus vivant/arrêté | `fygo/webmissions.py` (`listing`, `progress`) | tests/test_webauth.py |
| Détail : étapes, actions, erreurs, relecture, fichiers produits (lecture confinée, 64 Kio) | `detail`, `file_view` | idem |
| **Journal brut paginé** (`/api/missions/N/journal?apres=ID&limite=100`, données tronquées à 600 car.) | `journal` | `TestMissionJournal` |
| Rafraîchissement automatique d'une mission en cours (8 s, onglet visible) | `fygo/missions.html` | manuel (Firefox) |
| Annulation confirmée (« ANNULER N ») | `cancel` → `Orchestrator.cancel` | tests ; validation v08 depuis le chat |
| Aperçu de reprise sans effet, reprise confirmée (« REPRENDRE N », rejeu explicite des actions non idempotentes) | `resume_preview`, `resume` | **matrice d'interruption** ci-dessous |
| Proposition en deux temps (rien n'est lancé sans confirmation), lancement par systemd seulement | `propose`, `_launch` | tests ; intégration S6 |
| Le chat renvoie vers `/missions?id=N` | `chat/assistant.py` | — |

### Matrice d'interruption brutale (tests/test_interruptions_matrice.py)

Arrêt brutal simulé (exception non rattrapable, comme un SIGKILL) **après** chacun de ces événements, puis aperçu de
reprise par la console et reprise par le moteur :

| Point d'arrêt | Confirmation exigée | Résultat |
|---|:-:|---|
| après le démarrage | non | reprise complète, done |
| après le plan | non | done |
| au début de l'étape 1 | non | done |
| après l'intention d'écrire (étape 1) | **oui** | suspendue sans rejouer ; done après confirmation |
| après l'écriture de l'étape 1 | **oui** | idem |
| après le point de reprise de l'étape 1 | non | l'étape 1 n'est pas rejouée |
| au début de l'étape 2 | non | done |
| après l'écriture de l'étape 2 | **oui** | suspendue ; done après confirmation |
| après le point de reprise de l'étape 2 | non | done |
| pendant la relecture | non | done |
| après la relecture, avant la fin | non | done |

Invariants vérifiés à chaque point : la console n'écrit rien en lisant ; reprise refusée tant que le verrou du processus
de la mission est tenu ; aucune étape validée rejouée ; une écriture postérieure au dernier point de reprise n'est rejouée
qu'après confirmation, et au plus une fois. Interruption **réelle** (SIGKILL d'une vraie mission systemd) : scénarios S7–S8
de docs/INTEGRATION-V09.md.

## Import guidé `/import`

> V0.12 (branche `v012-docs`) : type réel, contrôles de sécurité, PDF scanné, quasi-doublons, nouvelles versions,
> base proposée, contrôle qualité et registre de provenance — voir [V012-DOCUMENTS.md](V012-DOCUMENTS.md).

Trois temps, chacun explicite :

1. **Déposer** (`POST /api/import/depot?base=B&nom=F`, corps brut `application/octet-stream`, permission
   `import.deposer`) : nom refusé s'il contient un chemin, commence par un point ou un caractère de contrôle ; extension
   dans la liste acceptée ; 30 Mio au plus ; fichier vide refusé ; **jamais d'écrasement** (nom déjà pris → suffixe
   horodaté) ; création exclusive en mode 0600 ; événement `kb_import_deposit` (nom, taille, empreinte courte, auteur —
   jamais le contenu). Le type `application/octet-stream` n'est pas « simple » : une page tierce ne peut pas l'envoyer
   sans pré-vérification CORS, refusée ; l'Origin et le jeton anti-falsification sont de toute façon exigés.
2. **Analyse préalable** (inchangée, lecture seule) : format, taille, doublon dans la boîte ou dans la base, homonyme,
   fichier suspect ou illisible, aperçu de 600 caractères.
3. **Choisir et confirmer** (`POST /api/import/indexer`, permission `import.indexer`, confirmation exacte
   « INDEXER B ») : seuls les fichiers cochés sont indexés ; un homonyme ou un suspect n'est indexé que s'il est coché ;
   les autres restent dans la boîte. Indexation en tâche de fond, **une seule à la fois** (409 sinon) ; progression par
   fichier (`/api/import/progression?tache=N`, événements `kb_import_file`).

Tests : `TestGuidedImport` (dépôt, refus de nom, de type, de taille, de Content-Type, sans CSRF ; utilisateur ne peut
pas indexer ; confirmation inexacte refusée ; doublon laissé dans la boîte ; progression ; auteur journalisé).
Bases et données de test seulement.

Limites : la tâche d'indexation vit dans le processus de fygo-ui (un redémarrage l'interrompt ; l'indexation de
`Knowledge.add` est idempotente par empreinte, relancer suffit) ; pas de reprise automatique ; pas de prévisualisation
des PDF au-delà du texte extrait.

## Portail : chaque action correspond-elle à une capacité réelle ?

`python3 scripts/verifier-registre.py [--base URL]` : pour les 45 services du registre, document présent, commande
affichée reconnue (`fygo … --help` ou script présent), route de fygo-ui servie (HTTP 200), unité systemd installée,
dépendances déclarées. Résultat sur l'aperçu :8097 (20/11, 00 h 10) : **45 services, 0 écart**
(`var/reports/registre-v09.json`).

## Vérification dans un vrai navigateur (20/11, 01 h, essai `rc`, mode session, rôle `test`)

Firefox sans tête (Selenium), base de test `essai-web`, trois fichiers synthétiques (deux contenus identiques, un `.exe`) :

- `/dashboard` sans session → redirection vers `/connexion` (correction des pages anciennes) ;
- connexion par code → `/missions`, code retiré de l'adresse ;
- dépôt des trois fichiers en un envoi : `.exe` refusé, les deux `.md` déposés ;
- analyse préalable : un « prêt », un « doublon » (même contenu, même boîte) avec aperçu du texte ;
- seule la case du fichier « prêt » est cochée par défaut ; confirmation « INDEXER essai-web » → **1 document indexé**,
  le doublon reste dans la boîte (« 1 en attente ») ;
- `/labo`, `/dashboard`, `/dashboard/innovations`, `/missions` s'affichent en session.

Captures : `var/reports/captures-v09-rc/` (import-analyse, import-indexe, pages).

Constats :
- (corrigé, 8790bac) les boutons d'écriture de la page de veille restaient actifs pour un rôle sans `veille.ecrire` ;
  la page affiche maintenant un bandeau « lecture seule » et n'envoie plus aucune écriture (vérifié dans Firefox :
  clic refusé dans la page, 0 requête parvenue au serveur) ;
- un essai ne copie pas `var/intel.db` : la page Innovations y affiche 0 fiche (ce n'est pas un défaut).
