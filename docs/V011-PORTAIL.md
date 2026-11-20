# V0.11 — Portail, point d'entrée unique

Branche `v011-portail` (partie de `main` = V0.10 fusionnée, 65e45d4). Mission du 20/11/2026. Rien n'est déployé : la
production (fygo-ui :8090) sert toujours le portail V0.10. Vérifié sur l'instance d'essai `v011p` (:8096, `scripts/essai.py`),
nettoyée ensuite.

Statuts employés ici : **testé** (exécuté, résultat observé) · **simulé** · **envisagé** · **non validé**.

## 1. Ce qui change

| Exigence | V0.10 (avant) | V0.11 (après) | Statut |
|---|---|---|---|
| Nom et fonction | nom, description | inchangé | testé |
| État réel, jamais supposé | une page déclarée `route` était « active » même sans être demandée (calcul hors serveur) ; une unité systemd active suffisait, sans vérifier l'adresse | page non demandée = **Non vérifié** ; unité active **et** adresse d'interface qui répond (Open WebUI :8092, SearXNG :8888) ; page de fygo-ui d'un service sondé par minuterie demandée aussi | testé |
| Niveau de disponibilité | absent | `disponibilite` : utilisable maintenant (vérifié) · en ligne de commande (code vérifié) · dans FYGO Chat · code disponible mais fonction désactivée · arrêtée · indisponible · non vérifiée · prévue | testé |
| Interface (URL réelle) ou commande | lien « Ouvrir » pour tout état sauf « arrêté » (donc aussi pour un état inconnu) | l'adresse est affichée en clair ; **« Ouvrir / Voir » seulement si l'état est vérifié actif** ; les six accès rapides de l'en-tête sont rattachés au registre et perdent leur lien si le service n'est pas vérifié actif | testé (Firefox) |
| Dépendances | oui | oui (libellé corrigé) | testé |
| Niveau d'autorisation | `acces` (4 niveaux) | `acces` + `permission` (droit précis : rôle de chat, outil Guardian « media », session web…) → champ calculé `autorisation` | testé |
| Limites connues | absentes | champ **`limites` obligatoire** (une entrée sans limites est rejetée) ; 55/55 renseignées, tirées des documents de chaque fonction | testé |
| Statut production / expérimental / désactivé / prévu | maturité seulement | `statut` calculé ; « Désactivé » quand le réglage qui conditionne la fonction n'est pas rempli | testé |
| Code disponible ≠ fonction utilisable | non distingués | `code` vérifié (sous-commande dans l'aide réelle de `fygo`, script présent, outil présent dans chat/tools.py, module présent) **et** `option` (réglage de fygo.toml) | testé |
| Recherche par intention | sous-chaîne exacte de la requête entière | recherche côté serveur (`/api/portal/recherche?q=`), réponse honnête quand rien ne correspond | testé (§ 3) |

### Code disponible, fonction désactivée

Cinq fonctions dont le code existe mais que le propriétaire n'a pas activées sont désormais déclarées, avec le réglage
qui les conditionne (lu dans la configuration de l'instance, jamais modifié, valeur jamais recopiée — seulement « = false »,
« absent » ou « différent de « session » ») :

| Service | Code vérifié | Réglage | État à l'essai |
|---|---|---|---|
| Analyse de données dans FYGO Chat | outil `data_analyse` | `[chat] outils_donnees` (absent) | Désactivé |
| Édition d'image dans FYGO Chat | outil `media_edit` | `[creative.edit] chat = false` | Désactivé |
| Suspension d'une mission depuis FYGO Chat | outil `mission_pause` | `[chat] outil_suspension` (absent) | Désactivé |
| Recherche documentaire bilingue | `fygo/bilingual.py` | `[knowledge.bilingual] enabled = false` | Désactivé |
| Routage en mode conseil | `fygo/advisory.py` | `[routing] advisory = false` | Désactivé |

S'y ajoutent deux entrées existantes reliées à leur réglage : identité web (`ui.auth=session`) et identification par
compte dans le chat (`chat.identity=jwt`). La commande `python3 -m fygo data analyse` reste, elle, « utilisable en ligne
de commande » : la même capacité apparaît donc deux fois, avec deux disponibilités différentes, ce qui est la réalité.

## 2. État réel mesuré à l'essai (20/11, 15 h 3x, instance :8096, commit 766262e)

55 services, 0 rejet : 28 actifs (vérifiés), 19 en ligne de commande (code vérifié), 7 désactivés, 1 arrêté
(`fygo-watch.timer`, désactivé volontairement le 18/11 : la limite le dit), 0 indisponible, 0 non vérifié, 0 prévu.
Le premier passage à l'essai a révélé une régression de cette branche (la passerelle `/v1/models`, vue « api », n'était
plus demandée → « indisponible ») : corrigée, test de non-régression ajouté.

## 3. Recherche par intention : avant / après

Jeu `evals/portail_intentions_v011.json`, **écrit et commité avant toute modification** (e0b831a) : les 7 formulations
imposées et 15 de l'agent, dont 3 sans service correspondant (« comparer deux PDF », « réserver un billet de train »,
« transcrire un enregistrement audio »). Mesure : `python3 evals/portail_intentions_run.py` (« avant » reproduit fidèlement
la règle de la page V0.10 ; « après » appelle `fygo.portal.search`). Détail : `evals/results_portail_intentions_v011*.json`.

| Jeu | Règle | Premier résultat juste | Dans les 3 premiers | « Aucun service » juste | Faux positifs | Global |
|---|---|---|---|---|---|---|
| Évaluation (22) | V0.10 | 3/19 | 3/19 | 3/3 | 0 | 6/22 |
| Évaluation (22) | V0.11 | 19/19 | 19/19 | 3/3 | 0 | **22/22** |
| Contrôle (14), 1er passage | V0.11 | 7/11 | 8/11 | 2/3 | 1 | 9/14 |
| Contrôle (14), après correction | V0.11 | 10/11 | 11/11 | 3/3 | 0 | **13/14** |
| Contrôle (14) | V0.10 | 3/11 | 3/11 | 3/3 | 0 | 6/14 |

Lecture honnête :
- Le « 3/3 » de la V0.10 sur les demandes sans service est **accidentel** : l'ancienne règle ne trouvait presque rien.
- Le jeu d'évaluation a servi au réglage (lexique, mots vides, ajout d'`intentions` à quelques services) : 22/22 est un
  score d'apprentissage. Le **jeu de contrôle** (`portail_intentions_v011_controle.json`) a été écrit après ce réglage et
  avant sa première exécution : **9/14 au premier passage**, c'est la mesure de généralisation. Ses échecs ont ensuite
  conduit à trois corrections générales (action inconnue → « aucun service » ; mots « ont, ai… » ignorés ; groupe
  « droit, autorisation, rôle ») et à un complément factuel du registre (formats de l'import documentaire) → 13/14, qui
  n'est donc plus une mesure indépendante.
- Échec restant : « dessiner une illustration » renvoie d'abord l'édition d'image (la génération vient en 2e).

Règle (fygo/portal.py, `search`) : termes ramenés à une racine (accents, pluriels, suffixes courants) et rapprochés par
un lexique de synonymes explicite (Excel = XLSX, photo = image…). Un service n'est proposé que s'il couvre **tous** les
termes reconnus de la demande (un manquant toléré à partir de quatre termes). Si les mots inconnus du registre sont
aussi nombreux que les mots reconnus, ou si l'action demandée (premier mot à l'infinitif) est inconnue, la réponse est
« Aucun service de FYGO OS ne… » avec les mots en cause — jamais un service approchant présenté comme solution. À
couverture égale, une fonction utilisable passe avant une fonction désactivée (« analyser un Excel » → FYGO Data en
ligne de commande, puis la version chat désactivée).

Exemples réels : « comparer deux PDF » → « Aucun service de FYGO OS ne fait cela : les termes « comparer », « pdf »
existent séparément dans le registre, mais aucun service ne les réunit. » ; « fusionner deux fichiers Excel » →
« … ne propose l'action « fusionner » » (FYGO Data ne fait pas de jointure : limite documentée).

## 4. Vérification au navigateur réel

`scripts/verify-portal-v011.py` (Selenium déjà présent dans `~/upstream/venv-tools`, Firefox sans tête), sur l'essai,
lecture seule. **34/34 contrôles conformes** (17 au bureau, 17 en « mobile ») :
55 cartes = 55 services de l'API ; 24 liens « Ouvrir / Voir », tous vers des services vérifiés actifs ; chaque carte
affiche état vérifié, disponibilité, code, autorisation, limites ; la carte « Analyse de données dans FYGO Chat » porte
« Désactivé », l'outil `data_analyse`, aucun lien ; accès rapides cohérents avec l'état ; 6 intentions imposées → bon
service en premier ; « comparer deux PDF » et « réserver un billet de train » → aucune carte et le message honnête ;
aucune erreur JavaScript ; pas de défilement horizontal ; « À propos de FYGO » servie (architecture, feuille de route).

Captures : `docs/img/portail-v011/` (portail, intention, aucun-service ; bureau et mobile).

Limite de la vérification « mobile » : Firefox sans tête n'est pas descendu sous **500 px** de large (fenêtre demandée :
390 px). La page bascule en disposition étroite sous 560 px, donc la disposition mobile est bien celle vérifiée, mais
pas à 390 px.

## 5. Mesures

Instance d'essai :8096, 5 requêtes à plus de 30 s d'intervalle (cache expiré à chaque fois, aucun autre client) :

| Mesure | Valeur |
|---|---|
| `/api/portal` non mis en cache (55 services, sondes réelles : 12 pages de fygo-ui, 2 adresses HTTP, 3 adresses d'interface, 5 unités systemd, aide de `fygo` lue une fois par processus) | 37 à 45 ms |
| `/api/portal/recherche` (cache chaud) | 3 à 4 ms |
| Taille de la réponse `/api/portal` | 55,5 ko (V0.10 en production : 30,6 ko, 50 services) |
| Suite complète `python3 -m unittest discover -s tests -t .` | 652 tests, OK (5 ignorés), 313 s |
| Tests propres au portail | `tests/test_portal.py` (13) + `tests/test_portal_v011.py` (21) |

La production (:8090, V0.10) a répondu en 23 ms à 1,16 s sur la même série ; son cache est partagé avec d'autres clients,
ses chiffres ne sont donc pas une base de comparaison propre (non validé).

## 6. Préservé

« À propos de FYGO » (/a-propos), documentation, architecture, feuille de route : inchangés, servis (test de routes et
Firefox). Ancienne page `/supervision` inchangée. Aucune modification de `~/workspace/fygo-os`, d'un service systemd ou de
fygo.toml. Aucun appel au modèle, aucun GPU, aucune installation.

## 7. Limites connues

- La recherche est lexicale (racines + synonymes écrits à la main) : pas de compréhension du sens. Une formulation sans
  aucun mot du registre ni du lexique échoue (réponse « aucun service », donc honnête mais inutile). Le lexique est à
  enrichir à partir des requêtes réelles (non journalisées aujourd'hui : choix de confidentialité).
- Les réglages sont lus dans la configuration de l'instance qui sert le portail. L'adaptateur de chat lit le même
  `fygo.toml` en production ; une instance d'essai lit sa copie : l'état « désactivé » d'un outil de chat y reflète la
  copie, pas l'adaptateur de production.
- « Utilisable en ligne de commande » signifie : code présent (sous-commande déclarée, script présent). Le portail
  n'exécute jamais une commande ; il ne prouve pas qu'elle réussit.
- Un service sans sonde ni commande ni réglage vérifiable (« Configuration ») reste « non vérifiée ».
- Les limites de chaque service sont écrites à partir de sa documentation ; elles ne sont pas recalculées.

## 8. Retour arrière

Branche non fusionnée : rien à défaire en production. Après une éventuelle fusion : `git revert` des commits de la branche
(registre, portal.py, portal.html, web.py, tests) puis `systemctl --user restart fygo-ui` — décision du propriétaire.
