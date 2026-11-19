# Protocole de test complet par Open WebUI — compte temporaire (préparé le 19/11, **non exécuté**)

**Statut** : préparé. Le compte n'a **pas** été créé : sa création attend l'accord du propriétaire et se fait dans son
terminal (le mot de passe administrateur n'est jamais lu par l'agent). Outils existants, aucun composant nouveau :
`scripts/openwebui-test-account.py` (création, neutralisation, suppression, vérification), `chat/owui_session.py`
(session de test, jamais les identifiants de l'administrateur), validations `chat.validate`, `chat.validate_v08`,
`scripts/validate-chat-resume.py --via owui` (ajouté le 19/11).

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
