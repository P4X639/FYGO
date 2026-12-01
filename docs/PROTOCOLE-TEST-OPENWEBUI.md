# Protocole de test complet par Open WebUI — compte temporaire (préparé le 19/11, **suspendu : séparation des droits à activer d'abord, section 0 ; sécurité vérifiée hors production, section 0 bis**)

**Statut** : préparé. Le compte n'a **pas** été créé : sa création attend l'accord du propriétaire et se fait dans son
terminal (le mot de passe administrateur n'est jamais lu par l'agent). Outils existants, aucun composant nouveau :
`scripts/openwebui-test-account.py` (création, neutralisation, suppression, vérification), `chat/owui_session.py`
(session de test, jamais les identifiants de l'administrateur), validations `chat.validate`, `chat.validate_v08`,
`scripts/validate-chat-resume.py --via owui` (ajouté le 19/11).

## 0. Préalable bloquant — séparation des droits NON garantie (vérifié le 19/11, 12 h 40) : protocole suspendu

Condition du propriétaire : compte « non administrateur et isolé de mes autorisations de propriétaire ». Vérification
côté serveur, sur le service en place (PID 596564) :

| Contrôle | Résultat |
|---|---|
| `[chat] identity` chargé | `off` |
| Open WebUI transmet l'identité (`ENABLE_FORWARD_USER_INFO_HEADERS`) | non (absent du conteneur ; `FYGO_CHAT_IDENTITY` non défini) |
| Requête à l'adaptateur sans identité | **200**, traitée |
[détail de sécurité non publié]
| Rôle attribué à toute requête | `chat` = rôle du propriétaire |
| Outils accordés à toute requête | 11 outils (dont `mission_propose`, `mission_resume`, `image_propose`, `pipeline_run`, `fygo_journal`) + 8 MCP |
| Bases accessibles | les 6 bases |

Conclusion : tout compte Open WebUI qui voit l'entrée FYGO Assistant agit, dans FYGO, **avec les droits du propriétaire** ;
l'adaptateur ne distingue pas les comptes (même la marque « user » des propositions vaut « local » pour tous). Exposition
actuelle : nulle en pratique — un seul compte existe (l'administrateur), inscription fermée. Le compte de test n'a donc
**pas** été créé et T1–T4, R1–R4 n'ont pas été déroulés.

### Modifications nécessaires (préparées, NON appliquées en production)

1. **`fygo.toml`** (adaptateur) — identité signée obligatoire et rôle minimal :
   ```toml
   [guardian.roles]
   chat-essai = ["kb"]                       # documents seulement : ni missions, ni images, ni MCP
   [knowledge.access]
   chat-essai = ["python-docs"]              # une base publique de démonstration (à choisir)
   [chat]
   identity = "jwt"
   default_role = "chat-essai"               # tout compte non listé (dont le compte essai-…) : rôle minimal, sans redémarrage après création
   [chat.users]
   "<courriel Open WebUI du propriétaire>" = "chat"   # à fournir par le propriétaire (l'agent ne lit pas admin-credentials) ; sans lui, le propriétaire serait réduit à chat-essai
   ```
2. **Open WebUI** : `~/.config/systemd/user/fygo-chat.service.d/identite.conf` → `[Service]` `Environment=FYGO_CHAT_IDENTITY=1`.
3. **Ordre** : `python3 -m chat.cle provisionner identite` (docs/CLES-LOCALES.md), redémarrer `fygo-chat-adapter`, puis `daemon-reload` et redémarrer
   `fygo-chat` (toutes les sessions se reconnectent). Entre les deux (≈ 30 s), le chat répond 403.
4. **Scripts locaux** — **fait le 19/11 (après-midi)**. Rectification : 3 points d'appel HTTP seulement (et non 12
   fichiers : les autres passent par Open WebUI, travaillent dans le processus ou n'interrogent que `/health`) —
   `chat/validate_assistant.py` (utilisé aussi par `scripts/validate-chat-resume.py`), `evals/audit_assistant.py`,
   `evals/audit_run.py`. Ils ajoutent `chat.identity.local_headers()` : vide tant que `identity = "off"` ; sinon jeton
   HS256 de 120 s, émetteur `fygo-local` (qu'Open WebUI n'émet jamais), signé avec `var/chat-identity-key`, rôle
   propriétaire. Un jeton d'Open WebUI qui se dirait `fygo-local` est refusé.
5. **`fygo_plan`** réservé au propriétaire — **fait dans le code** (19/11, test `test_chat_identity`), non chargé : sans
   cela, un compte restreint lirait les noms des 6 bases et le routage prévu vers des bases qui lui sont interdites
   (métadonnées, pas de contenu).
6. **Protocole** : avec `chat-essai`, T3–T4 deviennent des tests de **refus** (missions et reprise non proposées, appel
   forcé refusé). La reprise depuis le chat avec les droits du propriétaire reste validée par l'adaptateur (3/3, 12 h 23)
   ou, par Open WebUI, avec la session du propriétaire (`OWUI_TOKEN`), à sa discrétion.

Retour arrière : `identity = "off"`, retirer `identite.conf`, redémarrer les deux services.

### Vérification hors production de la configuration proposée (en mémoire, fygo.toml intact, aucun service touché)

`tests/test_chat_identity.py` : 11 / 11. Essai sur la configuration réelle chargée en mémoire, jetons signés avec un
secret jetable :

| Requête | Résultat |
|---|---|
| sans identité / jeton forgé / jeton expiré | 403 (absente / signature invalide / expirée) |
| compte non listé avec `default_role = ""` | 403 « absent de [chat.users] » |
| compte de test (`chat-essai`) | base `python-docs` seule ; outils : catalogue, recherche, 3 skills isolés (anonymisation, extraction, normalisation), et `fygo_plan` avant correctif |
| appels forcés `mission_propose`, `mission_resume`, `pipeline_run`, `fygo_journal`, `image_propose` | **refusés** (« outil non disponible pour ce compte ») |
| `kb_search` sur fygo-docs | refusé par Guardian |
| état d'une mission du propriétaire (n° 31) ; « oui » sur une proposition du propriétaire | « inconnue » ; refusé |
| propriétaire (`chat`) | inchangé : 6 bases, 11 outils + 8 MCP |

Traces de ces essais dans le journal de production (conservées) : 9 lignes `tool` du 19/11 vers 12 h 35 (6 refus, 2
erreurs du banc d'essai sur `fygo_catalogue`, 1 `fygo_plan`), marquées `essai-abc123` ou `chat-essai`.

## 0 bis. Vérifications de sécurité avant activation (19/11, 13 h – 14 h, HORS production)

Aucun service redémarré, `fygo.toml` inchangé, aucun secret d'identité créé en production. Trois niveaux de preuve :
tests unitaires (`tests/test_chat_security.py`, 16 tests, et `test_chat_identity.py`, 11) ; instance d'essai réelle
(`scripts/essai-identite.py` : adaptateur sur 127.0.0.1:8097, **copie** de la base, configuration temporaire avec
`identity = "jwt"` et `chat-essai`, vrai modèle ; dossier supprimé à la fin ; rapport `var/reports/jour19-essai-identite.json`) ;
lecture du code d'Open WebUI 0.13.3 dans l'image locale (conteneur jetable, sans réseau, `--pull never`).

| Exigence du propriétaire | Vérifié | Résultat |
|---|---|---|
| 1. Identité et rôle infalsifiables, y compris par en-têtes | charge modifiée après signature, signature retirée, `alg` none / HS512 / minuscules, autre secret, secret vide, émetteur inconnu, `sub` ou `exp` absents, `exp` en texte, jeton illisible : **403** ; en-têtes en clair `X-OpenWebUI-User-Email/Role/Id`, `X-Forwarded-User` : **ignorés** (seuls → 403) ; rôle « admin » annoncé dans le jeton : ignoré (le rôle vient de `[chat.users]`) ; courriels piégés (point final, espace insécable, `I` pour `l`, `＠`) : non reconnus ; un compte Open WebUI ne peut pas changer son courriel (formulaire de profil d'Open WebUI : nom, image, bio seulement) ; agent de mission : secrets invisibles, adaptateur injoignable, chemins hors espace de travail refusés (essai réel bwrap) ; Open WebUI garde le secret dans son environnement, mais un compte `user` ne peut créer ni outil, ni fonction, ni serveur d'outils (valeurs par défaut 0.13.3 vérifiées), exécution de code désactivée | conforme |
| 2. Signature, expiration, autorisation côté serveur | HMAC comparé en temps constant ; expiration au-delà de 30 s de tolérance refusée ; clé d'adaptateur toujours exigée (401) ; refus journalisés **sans** jeton ni secret | conforme |
| 3. Outils sensibles | compte lecteur, appels **forcés** : `mission_propose`, `mission_resume`, `mission_status`, `image_propose`, `media_generate`, `pipeline_run`, `fygo_journal`, `fygo_plan`, MCP, `fs_write`, `fs_read`, `py_run`, `web_search` → **tous refusés côté serveur**, aucune mission, aucune image ; compte « équipe » (kb + missions) : missions seulement ; droit **revérifié au « oui »** (correctif du 19/11 : avant, seule l'appartenance était vérifiée) ; image : droit revérifié par Guardian à la génération | conforme après correctif |
| 4. Anonymes refusés, services internes intacts | sans identité → 403 ; `/health` (supervision) et `/v1/models` (lu par Open WebUI) → 200 ; scripts locaux → identité propriétaire de 120 s ; **non-régression du propriétaire sur l'instance d'essai : 10 / 10** (vrai modèle) | conforme |
| 5. Compte de test sans droits du propriétaire | vrai modèle : demande de mission + journal + routage → aucune proposition ; vrai RAG : sources python-docs seulement ; `fygo-rag:fygo-docs` et `@fygo-docs` → 403 ; « oui » sur une proposition du propriétaire → introuvable (le propriétaire, lui, la reconnaît) ; état d'une mission du propriétaire → inconnue | conforme |
| 6. Retour arrière et sauvegarde | instance d'essai relancée avec `identity = "off"` : fonctionnement historique (3/3) ; `local_headers()` redevient vide ; sauvegarde complète `~/backups/fygo-full-20261119-134753` : 5/5 empreintes, intégrité SQLite ok, colis Git correct, unités systemd incluses ; repère `prod-2026-11-19` (038ee1c, code en service) | conforme |

Mutations (protection retirée volontairement → au moins un test échoue) : revérification au « oui », garde contre
l'usurpation de l'identité locale, forme exacte de l'identité locale, `fygo_plan` réservé : 4 / 4 détectées.
Suite complète : 301 tests OK.

**Limites et points ouverts** (aucun bloquant) :
- Transition : une proposition **en attente** au moment de l'activation (marque historique « local ») devient
  « introuvable » pour le propriétaire : elle est à refaire (aucune n'est en attente aujourd'hui).
- `/v1/models` n'exige pas d'identité : la liste des entrées (dont les noms de bases) est lisible par qui détient la clé
  de l'adaptateur, c'est-à-dire Open WebUI, qui filtre lui-même par droits de lecture.
- Correspondance par courriel : un administrateur d'Open WebUI peut modifier le courriel d'un compte (rôle de confiance).
- Rejeu possible d'un jeton intercepté pendant 300 s + 30 s : trafic en boucle locale seulement.
- Règle à tenir : ne **jamais** ouvrir aux comptes `user` les outils, fonctions ou serveurs d'outils d'Open WebUI, ni
  l'exécution de code (ils pourraient lire le secret d'identité dans l'environnement du conteneur).
- À observer à l'activation : tâches de fond d'Open WebUI (titres de conversation) — si elles partent sans identité,
  elles reçoivent 403 (échec sûr, titre absent).

### Procédure d'activation proposée (NON exécutée — accord explicite requis)

1. Préalables : santé VERT, aucune mission active, sauvegarde du jour vérifiée, aucune proposition en attente.
2. `fygo.toml` : `chat-essai = ["kb"]` dans `[guardian.roles]` ; `chat-essai = ["python-docs"]` dans `[knowledge.access]` ;
   `[chat] identity = "jwt"`, `default_role = "chat-essai"` ; `[chat.users]` : courriel Open WebUI du propriétaire → `chat`
   (**à fournir par le propriétaire**).
3. `python3 -m chat.cle provisionner identite` (600 ; docs/CLES-LOCALES.md), puis `systemctl --user restart fygo-chat-adapter`.
4. `~/.config/systemd/user/fygo-chat.service.d/identite.conf` : `[Service]` / `Environment=FYGO_CHAT_IDENTITY=1` ;
   `systemctl --user daemon-reload && systemctl --user restart fygo-chat` (≈ 30 s de 403 entre 3 et 4 ; reconnexion).
5. Contrôles : santé ; `python3 -m chat.validate_assistant` (identité locale) 10/10 ; propriétaire dans Open WebUI : une
   question et une proposition de mission ; puis le protocole ci-dessous avec le compte de test.
6. Retour arrière : `identity = "off"`, retirer `identite.conf`, `daemon-reload`, redémarrer les deux services.

## 1. Ce que le test couvre

Le chemin réel de l'utilisateur : navigateur → Open WebUI (127.0.0.1:8092) → adaptateur FYGO (:8091) → RAG, outils,
missions. Les validations du palier 3 ont interrogé l'adaptateur directement ; ce protocole ajoute la couche Open WebUI :
authentification, droits du compte, transmission de l'historique (indispensable au « oui » de confirmation), rendu.

## 2. Privilèges du compte temporaire

| Côté | Ce que le compte peut faire | Vérifié par |
|---|---|---|
| Open WebUI | rôle **user** (aucune administration) ; mot de passe aléatoire de 24 caractères ; validité 24 h ; droit de **lecture** sur les seules fiches FYGO ; inscription fermée, connexions directes, recherche web, exécution de code, génération d'images d'Open WebUI, mémoires, canaux et partage **désactivés pour tous** (`scripts/openwebui.sh`) | T1 (administration refusée) ; R4 |
| FYGO | **limite à connaître** : l'identité par compte (lot G) est désactivée (`[chat] identity = "off"`). L'adaptateur traite donc toute requête sous le rôle unique `chat`, celui du propriétaire : bases de `[knowledge.access] chat`, missions (après « oui »), reprise. Le compte de test a ainsi, **dans le chat**, les droits du propriétaire — ni plus (pas de `--confirm`, pas d'administration, pas d'accès disque), ni moins. | constat du code (chat/identity.py, fygo.toml) |

Garde-fous qui restent actifs : aucune mission sans « oui » ; une reprise après action reste suspendue jusqu'à `--confirm`,
hors chat ; Guardian et droits du rôle `chat` inchangés ; fichiers de mission confinés à `var/workspace/mission-N`.
Restreindre le compte côté FYGO exige d'activer le lot G (identité signée transmise par Open WebUI, rôle `chat-essai`),
donc de modifier `fygo.toml` et de redémarrer Open WebUI et l'adaptateur : **décision séparée**, non prise ici. Avec un
rôle sans `missions`, les tests T3–T4 ne seraient d'ailleurs plus possibles par ce compte.

## 3. Préalables (agent, lecture seule)

```bash
python3 scripts/health-check.py                         # VERT ; aucune mission vivante
python3 -m fygo mission --active                        # aucune mission non terminée
python3 -I scripts/openwebui-test-account.py verify     # 0 compte de test, 0 droit orphelin
```
État constaté le 19/11 (11 h) : 1 compte (administrateur), 0 compte de test, 0 droit de modèle (les 15 droits orphelins
du 17/11 ont disparu), `verify` code 0.
Facultatif, **autorisation séparée** : redémarrer `fygo-chat-adapter` sur le correctif de journalisation des propositions
(voir section 6) pour que T4 le vérifie en réel ; sans ce redémarrage, T4 constate seulement l'absence de ligne `tool`.

## 4. Création (propriétaire, dans son terminal)

```bash
python3 -I scripts/openwebui-test-account.py create     # mot de passe administrateur saisi sans écho, jamais écrit
python3 -I scripts/openwebui-test-account.py status     # « connexion : OK, rôle user »
```
Résultat attendu : compte `essai-XXXXXX@fygo.local`, identifiants dans `var/openwebui/test-account` (600), événement
`openwebui_test_account_cree` (sans mot de passe).

## 5. Tests (agent, avec la session du compte de test)

| # | Commande | Critère de réussite | Durée |
|---|---|---|---|
| T1 | `python3 -m chat.validate_v08 > var/reports/…-owui-v08.json` | FYGO Assistant par défaut et premier ; seules les entrées FYGO visibles ; administration refusée ; 12 questions et choix des bases au niveau du 17/11 | ≈ 15 min |
| T2 | `python3 -m chat.validate > var/chat-validation.json` | quatre bases ; renvois fidèles ; cloisonnement : 0 source étrangère ; abstentions attendues | ≈ 10 min |
| T3 | `python3 scripts/validate-chat-resume.py --via owui > var/reports/…-reprise-owui.json` | 3 / 3 : A (arrêt après action → reprise par le chat → **suspendue**, rien rejoué, seconde demande refusée avec renvoi vers `--confirm`) ; B (reprise jusqu'à « terminée », fichiers écrits une fois) ; C (seconde reprise d'une mission vivante non lancée). La mission A est annulée en CLI | ≈ 5 min |
| T4 | lu dans le rapport T3 (`journal_proposition`) et en SQL ci-dessous | après redémarrage sur le correctif : une ligne `tool` par proposition, `outcome = proposed`, même `P-…` que `chat_proposal` et `chat_mission`, `mission` renseignée pour une reprise, aucun objectif ni texte de l'utilisateur ; sans redémarrage : aucune ligne (comportement actuel, attendu) | — |

```sql
-- T4 : chaque proposition du test, sa ligne « tool » et son lancement (corrélation par l'identifiant P-…)
SELECT json_extract(p.data,'$.id') AS proposition, json_extract(t.data,'$.tool') AS outil, json_extract(t.data,'$.mission') AS mission,
       c.mission_id AS mission_lancee
FROM events p LEFT JOIN events t ON t.kind='tool' AND json_extract(t.data,'$.proposal')=json_extract(p.data,'$.id')
              LEFT JOIN events c ON c.kind='chat_mission' AND json_extract(c.data,'$.proposal')=json_extract(p.data,'$.id')
WHERE p.kind='chat_proposal' AND p.ts > strftime('%s','now','-2 hours');
```

Arrêt immédiat (puis directement R1) si : un test lance une mission sans « oui » ; une reprise rejoue une action ; une
source d'une base non autorisée apparaît ; l'administration répond au compte ; un service passe ROUGE.

## 6. Fermeture et vérification de la révocation

| # | Qui | Commande | Vérifications |
|---|---|---|---|
| R1 | agent | `python3 -I scripts/openwebui-test-account.py close` | conversations du compte supprimées ; mot de passe remplacé par une valeur jetée (Open WebUI renouvelle le `session_stamp` : tous les jetons du compte tombent) ; **ancien mot de passe refusé** ; **jeton de session refusé (401)** ; fichier d'identifiants effacé — 5 / 5 |
| R2 | agent | `python3 -I scripts/openwebui-test-account.py status` | « aucun compte de test actif » |
| R3 | propriétaire | `python3 -I scripts/openwebui-test-account.py delete` | compte supprimé ; droits de lecture retirés ; droits restants : 0 |
| R4 | agent | `python3 -I scripts/openwebui-test-account.py verify` | 0 compte de test, 0 droit orphelin (base d'Open WebUI lue en lecture seule), code 0 |
| R5 | agent | `SELECT kind, data FROM events WHERE kind LIKE 'openwebui_test_account_%' ORDER BY id DESC LIMIT 3` | création, neutralisation, suppression journalisées, sans secret |

Entre R1 et R3, le compte existe mais est inutilisable par quiconque (mot de passe inconnu, jetons invalidés).

## 7. Données et traces

Questions de test sans donnée personnelle ; missions de test limitées à deux petits fichiers dans
`var/workspace/mission-N` ; conversations supprimées en R1. Aucun secret dans les rapports : ni mot de passe, ni jeton,
ni clé de l'adaptateur (le script de reprise lit la session par `chat/owui_session.py`, qui ne l'écrit nulle part).
