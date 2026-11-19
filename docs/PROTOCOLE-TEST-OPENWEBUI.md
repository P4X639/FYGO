# Protocole de test complet par Open WebUI — compte temporaire (préparé le 19/11, **suspendu : séparation des droits à activer d'abord, section 0**)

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
3. **Ordre** : redémarrer `fygo-chat-adapter` (crée `var/chat-identity-key`, 600), puis `daemon-reload` et redémarrer
   `fygo-chat` (toutes les sessions se reconnectent). Entre les deux (≈ 30 s), le chat répond 403.
4. **Scripts locaux** : avec `identity = "jwt"`, tout appel direct à l'adaptateur sans jeton signé reçoit 403 —
   `chat.validate_assistant`, `validate_images`, `validate_resilience`, `validate_choice`, `eval_*`, `evals/audit_*`,
   `scripts/validate-chat-resume.py` (12 fichiers). À ajouter avant activation : un en-tête d'identité « propriétaire »
   signé avec `var/chat-identity-key` (même niveau de confiance que la clé de l'adaptateur, fichiers 600 du même compte).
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
