# V0.26 — Communication asynchrone avec Claude Code : étude d'architecture (27/11)

**Mise en service le 27/11 (accord du propriétaire)** : commande `~/.local/bin/fygo-boite`, hooks ajoutés dans
`~/.claude/settings.json` (ntfy conservé). Résultats réels et commandes : § 11 à 14. Les § 1 à 10 sont l'étude
initiale (prototype `~/experiments/v026-boite/boite.py`).

## 1. Besoin

Transmettre des instructions pendant que Claude travaille, attend un sous-agent ou est arrêté par un quota ; boîte
persistante ; dépôt depuis un autre terminal ou une interface locale ; accusé de réception ; priorités urgente / normale /
prochaine mission ; conservation après quota, compaction, fermeture ou redémarrage ; reprise sans refaire ; aucune double
exécution ; ntfy existant ; mécanismes natifs d'abord. Sans contourner quotas ni protections.

## 2. Mécanismes natifs de Claude Code (version installée 2.1.332)

Sources : comportement déjà observé sur cette machine, et chaînes de description du binaire installé (statut indiqué).

| Mécanisme | Ce qu'il permet | Statut ici | Retenu |
|---|---|---|---|
| Saisie dans le terminal pendant le travail | message mis en file, lu au prochain point d'arrêt | utilisé (natif) | oui, mais **même terminal seulement** |
| Hook `SessionStart` (sources startup, resume, compact, clear) | injecter du contexte (`additionalContext`) ; déclarer des fichiers à surveiller (`watchPaths`) | hook déjà configuré (ntfy) ; `watchPaths` lu dans le binaire | **oui** : reprise après compaction ou fermeture |
| Hooks `PostToolBatch` / `PostToolUse` | injecter du contexte **entre deux appels d'outils**, pendant le travail | lu dans le binaire, non essayé en session | **oui** : instructions urgentes |
| Hook `UserPromptSubmit` | contexte ajouté à chaque message du propriétaire | configuré (ntfy) | oui |
| Hook `Stop` (`decision: block`, `stop_hook_active`) | empêcher la fin d'un tour tant qu'une instruction attend (une fois) | configuré (ntfy) | oui : instructions normales |
| Hook `StopFailure` | signale une erreur d'API (dont le quota) | configuré (ntfy « bloqué par une erreur ») | **oui** : reproposer ce qui n'a pas été lu |
| Hook `FileChanged` + option `asyncRewake` | un fichier surveillé change → le hook tourne en arrière-plan et, s'il sort avec le code 2, **réveille le modèle inactif** avec sa sortie | lu dans le binaire (« If true, hook runs in background and wakes the model on exit code 2 ») ; **non essayé en session** | **oui** : dépôt pendant l'inactivité — à valider |
| `PreCompact` / compaction | résumé de conversation ; `SessionStart` source `compact` ensuite | observé (3 compactions ces jours-ci) | oui, via SessionStart |
| `claude --continue` / `--resume` | rouvrir la session après fermeture ou redémarrage | natif | oui (geste du propriétaire) |
| Mémoire (`MEMORY.md`), CLAUDE.md | règles durables | utilisé | non (pas pour des instructions ponctuelles) |
| `SendMessage` entre sessions locales | une autre session Claude écrit à celle-ci | disponible | **non** : exige une seconde session Claude (quota), sans persistance propre |
| Remote Control (claude.ai, téléphone) | piloter la session à distance | disponible selon le compte | **non pour l'instant** : relie la session à un service distant, décision du propriétaire |
| `/loop`, `CronCreate`, `ScheduleWakeup` | réveils planifiés | disponibles | **non** : sondage (règle « pas de sondage »), consomme du quota à vide |

**Conclusion :** les hooks natifs couvrent toute la chaîne (injection pendant le travail, réveil pendant l'inactivité,
reprise après compaction ou fermeture, détection du quota). Il manque seulement **un stockage persistant avec états** et
**une commande de dépôt** : c'est le seul développement complémentaire proposé.

## 3. Proposition

```
 propriétaire ── fygo-boite deposer [--urgente|--mission] « … » ──┐        (autre terminal ; plus tard page locale)
                                                                   ▼
            ~/.local/state/fygo-boite/journal.jsonl  (ajout seul, flock, fsync, 0700/0600) ── ntfy « reçue, en attente »
                                │                     └─ fichier « signal » touché
     ┌──────────────────────────┼───────────────────────────────┬─────────────────────────┐
 SessionStart             PostToolBatch                   Stop (1 fois)             FileChanged + asyncRewake
 (démarrage, reprise,     (pendant le travail :           (fin de tour :            (Claude inactif :
  compaction : non         urgentes)                       normales)                 réveil, code 2)
  acceptées + en cours)
     └──────────────────────────┴──────────────┬────────────────┴─────────────────────────┘
                                                ▼
                         Claude : fygo-boite accepter ID « plan »  ── ntfy « prise en compte »
                                  … travail (registre des chantiers, commits « Boîte : ID ») …
                                  fygo-boite terminer ID « résultat » | refuser ID « motif » ── ntfy « traitée »
```

**Cycle et double exécution.** `deposee → presentee → acceptee → terminee | refusee`. L'accusé de réception est
**explicite et unique** : une seconde acceptation (autre session, reprise) est refusée avec « déjà acceptée … ne pas
réexécuter ». Après compaction ou reprise, les instructions acceptées sont rappelées « EN COURS — ne pas recommencer »,
et le registre des chantiers (`~/experiments/REGISTRE-CHANTIERS.md`) reste l'autorité sur l'avancement : chaque point
d'étape cite l'identifiant de l'instruction.

**Priorités.**

| Priorité | Moment de présentation | Réveil si Claude est inactif |
|---|---|---|
| urgente | prochain lot d'appels d'outils (`PostToolBatch`), quel que soit le travail en cours | oui |
| normale | fin du tour courant (`Stop`, une fois) ou prochain message du propriétaire | oui |
| mission | seulement à l'ouverture d'une nouvelle session (`SessionStart` startup) / `mission debut` | non |

**ntfy.** Messages génériques uniquement (le sujet ntfy.sh est public) : « instruction n° … enregistrée », « prise en
compte », « traitée », « refusée ». Jamais le texte. Pas de canal **entrant** par ntfy : un sujet public permettrait à
quiconque de donner des ordres à Claude.

**Interface locale (phase 2, facultative).** Une page « Boîte » du portail FYGO (127.0.0.1:8090) : dépôt, liste, états.
Elle touche la production FYGO et ouvre un canal d'écriture local → jeton, protection CSRF, accord du propriétaire.

## 4. Pendant une interruption de quota / au retour de Claude

| Fonctionne **sans** Claude (quota épuisé, session fermée, machine redémarrée) | Nécessite le **retour** de Claude |
|---|---|
| Déposer, lister, annuler une instruction (commande locale, aucune API) | Lire, accuser réception, exécuter |
| Conservation (journal sur disque, survit au redémarrage) | Réveil effectif du modèle (hook `FileChanged` → nouvel appel d'API) |
| ntfy « reçue, en attente de Claude » (envoyée par la commande de dépôt) | ntfy « prise en compte » / « traitée » |
| Production FYGO (services indépendants de Claude) | Reprise des chantiers |

Pendant un quota, un réveil échoue : `StopFailure` (déjà notifié par ntfy) marque les instructions présentées mais non
lues **à reproposer** (essai T10). **Au retour du quota, rien ne relance Claude automatiquement** : il faut un geste —
un message dans le terminal, `claude --continue` si la session est fermée, ou `fygo-boite relancer` (touche le
fichier surveillé → réveil, si la session est ouverte). Une relance automatique planifiée (minuterie lançant
`claude --resume`) est **possible mais non recommandée** : consommation de quota sans surveillance, heure de reset
inconnue de la machine ; elle ne contournerait pas le quota mais demanderait votre accord explicite.

## 5. Sécurité et isolation

- Dossier `~/.local/state/fygo-boite` 0700, journal 0600 : seul le compte `compte-dev` dépose (même confiance que son
  terminal). Aucun accès depuis `compte-tiers` sans canal explicite (page locale à jeton, phase 2).
- Une instruction déposée **n'élève aucun droit** : les hooks proposés n'utilisent ni `PermissionRequest` ni les
  décisions d'autorisation ; les autorisations de Claude Code et le bac à sable restent inchangés. Texte limité à
  4 000 caractères, présenté comme donnée datée.
- Les hooks s'exécutent **hors bac à sable** (comportement de Claude Code) : script court, lecture et écriture de son
  seul dossier, réseau limité à l'envoi ntfy existant.
- `~/.claude/settings.json` est protégé en écriture depuis le bac à sable : l'ajout des hooks passera par une
  autorisation explicite (ou votre propre modification).
- Production FYGO non touchée en phase 1.

## 6. Essais de faisabilité (27/11, prototype, dossier temporaire, ntfy simulé)

| Essai | Résultat |
|---|---|
| T1 50 dépôts simultanés (25 processus) | 50 identifiants uniques, 50 lignes, 0 corruption |
| T2 ligne tronquée (coupure pendant l'écriture) | ignorée et signalée ; dépôt suivant correct |
| T3 `kill -9` au milieu d'une rafale de dépôts | 0 ligne corrompue |
| T4 hooks simulés (entrées JSON) | SessionStart : 3 instructions + `watchPaths` ; PostToolBatch : seule la nouvelle urgente, puis rien ; Stop : un blocage, pas de boucle (`stop_hook_active`) ; FileChanged : code 2 avec le texte |
| T5 double exécution | 2e acceptation refusée (« ne pas réexécuter ») ; « terminer » sans accusé refusé |
| T6 compaction | 4 non acceptées reproposées, 1 acceptée rappelée « en cours » |
| T7 nouvelle session | instruction « mission » présentée ; acceptée non reproposée |
| T8 ntfy | 0 texte d'instruction dans 7 messages |
| T9 durée d'un hook | 18 ms |
| T10 quota simulé (`StopFailure` après présentation) | instruction reproposée une fois, puis plus de doublon |

**Non essayé (exige l'activation des hooks, donc votre accord) :** le déclenchement réel de `FileChanged` et
d'`asyncRewake` dans une session, l'injection réelle par `PostToolBatch`, le comportement au retour d'un vrai quota.

## 7. Limites techniques

- `FileChanged` et `asyncRewake` sont décrits dans le binaire (certains champs marqués `@internal`) mais non essayés :
  comportement exact pendant un tour en cours, délai de réveil, et stabilité d'une version à l'autre à vérifier après
  chaque mise à jour de Claude Code.
- Une instruction injectée consomme du contexte et un tour (blocage `Stop`) ; un réveil pendant un quota produit une
  erreur d'API (alerte ntfy existante).
- Pas de relance automatique au retour du quota sans geste humain (choix, cf. § 4).
- Plusieurs sessions ouvertes verraient la même instruction ; l'acceptation unique empêche la double exécution, pas la
  double lecture.
- La « prise en compte » reste déclarative : Claude doit appeler `accepter` (consigne dans CLAUDE.md ; un rappel
  « non acceptée » est réinjecté à chaque compaction).

## 8. Critères de validation (phase 2, en session réelle)

| # | Critère | Seuil |
|---|---|---|
| V1 | dépôt urgent depuis un autre terminal pendant une longue commande | présenté au lot d'outils suivant |
| V2 | dépôt pendant l'inactivité | réveil et accusé de réception en moins de 30 s |
| V3 | compaction forcée (`/compact`) | toutes les non acceptées reproposées, acceptées rappelées |
| V4 | fermeture du terminal puis `claude --continue`, et redémarrage de la machine | 0 instruction perdue |
| V5 | premier vrai quota | 0 perte ; reproposée au retour ; 0 double acceptation |
| V6 | deux sessions ouvertes | 1 seule acceptation par instruction |
| V7 | ntfy | reçue / prise en compte / traitée, sans texte |
| V8 | production FYGO | release-check inchangé ; aucun service touché |
| V9 | coût | hook < 100 ms ; 0 réveil sans instruction |

## 9. Effort estimé

| Phase | Contenu | Effort agent |
|---|---|---|
| 1 | commande `fygo-boite` (prototype durci : annulation, relance, identifiants), tests unitaires | 0,5 jour |
| 2 | hooks (SessionStart, PostToolBatch, UserPromptSubmit, Stop, StopFailure, FileChanged + asyncRewake) dans `settings.json`, **avec votre accord** ; essais V1–V9 | 0,5 à 1 jour |
| 3 | ntfy : catégories « boîte » dans `claude-ntfy` | 0,25 jour |
| 4 | consigne CLAUDE.md, mémoire, registre (identifiant d'instruction aux points d'étape) | 0,25 jour |
| 5 (facultative) | page « Boîte » du portail FYGO, jeton et CSRF | 0,5 à 1 jour |

Total : **1,5 à 2 jours** sans la page locale, **2 à 3 jours** avec. Quota : modéré (pas de banc, essais courts).

## 10. Décisions demandées

1. Valider l'architecture (hooks natifs + journal local + commande de dépôt).
2. Autoriser l'ajout des hooks dans `~/.claude/settings.json` (phase 2) et les essais V1–V9.
3. Page locale dans le portail FYGO : oui / plus tard.
4. Relance automatique au retour d'un quota : non (recommandé) / oui à heure fixe.

## 11. Mise en service du 27/11

- **Sauvegarde :** `~/backups/claude-settings.json-avant-boite-20261127` (empreinte identique à l'original avant
  modification). Après modification : clés hors `hooks` identiques (bac à sable, permissions, modèle) ; les 6 hooks ntfy
  sont conservés à l'identique.
- **Hooks ajoutés** (commande `$HOME/.local/bin/fygo-boite crochet EVENEMENT`) : `SessionStart` (10 s, synchrone),
  `UserPromptSubmit`, `PostToolBatch`, `Stop` (5 s, synchrones), `StopFailure` (asynchrone), `FileChanged`
  (`asyncRewake`, 10 s).
- **Compatibilité avec Claude Code 2.1.332**, vérifiée dans les schémas du binaire installé : `additionalContext` pour
  `PostToolBatch`, `Stop`, `SessionStart` et `UserPromptSubmit` ; `watchPaths` pour `SessionStart` et `FileChanged` ;
  option `asyncRewake` ; entrée de `Stop` avec `stop_hook_active`. **Les hooks sont rechargés à chaud** : constaté, ils
  ont agi dans la session en cours sans la redémarrer.
- **Durcissements demandés :**
  - **Double acceptation et double exécution, deux protections distinctes.** L'acceptation est unique. L'exécution est
    protégée par un **bail** : chaque `etape` le renouvelle, et une autre session ne peut ni noter d'étape, ni terminer,
    ni `reprendre` tant que le bail (10 min) est actif.
  - **Réconciliation après une interruption brutale.** `fygo-boite reconcilier` liste les instructions acceptées non
    terminées, avec leur session, leur dernière étape et l'état du bail. Au démarrage, à la reprise ou après une
    compaction, elles sont réinjectées avec la mention « vérifier l'état réel, ne pas refaire les étapes notées ».
  - **Persistance des instructions acceptées non terminées :** journal sur disque, réinjection à chaque `SessionStart`.
  - **Pas de boucle de réveil :**
    - un réveil n'a lieu que si une instruction n'a jamais été présentée à cette session ;
    - au plus 1 réveil par minute et 10 par heure ;
    - **aucun réveil après une erreur d'API** (dont le quota), jusqu'à la reprise d'activité (`UserPromptSubmit`,
      `PostToolBatch`, `SessionStart`) ;
    - `Stop` ne présente qu'une fois (`stop_hook_active`) ;
    - les hooks n'écrivent jamais le fichier surveillé.
  - **Interrupteur immédiat :** `fygo-boite off`, qui rend tous les hooks muets sans redémarrage.

## 12. Résultats (réels ≠ simulés)

| # | Critère | Nature | Résultat |
|---|---|---|---|
| V1 | instruction urgente déposée depuis un autre processus pendant le travail | **RÉEL** | injectée par `PostToolBatch` au lot d'outils suivant (déposée 11:07:34, présentée 11:07:36), acceptée puis terminée |
| — | instruction normale en fin de tour (`Stop`) | **RÉEL** | présentée en fin de tour (11:08:31), conversation poursuivie, une seule présentation, pas de boucle |
| V6 (partiel) | double acceptation | **RÉEL** (même session) | 2e acceptation refusée |
| V6 | deux sessions simultanées (bail d'exécution) | simulé (identifiants de session forcés) | étape et reprise refusées pendant le bail ; reprise acceptée après expiration |
| V7 | ntfy | **RÉEL** (6 envois) | « enregistree / prise en compte / traitee » avec l'identifiant et la priorité seulement ; aucun texte d'instruction (contrôle du journal `~/.local/state/fygo-boite/ntfy.log`) |
| V9 | coût | réel + simulé | hook de 18 ms en moyenne ; 2 présentations pour 2 instructions, 0 réveil inutile |
| — | quota : `StopFailure` | **RÉEL (historique)** | se déclenche bien sur `rate_limit` (journal ntfy des 26/11) |
| — | reprise native après quota | **RÉEL (historique)** | transcription du 15/11 : « Usage limit reached · continuing automatically at 10:10pm », puis « Usage limit reset · Continuing automatically » et message injecté « Your claude.ai usage limit has reset. Continue the task… ». Ce message passe par `UserPromptSubmit` : les instructions en attente sont alors présentées |
| — | réveils pendant un quota | simulé | 0 réveil après `StopFailure` ; instructions présentées à la reprise (`UserPromptSubmit`) |
| V2 | réveil pendant l'inactivité (`FileChanged` + `asyncRewake`) | **RÉEL** | après `/exit` et `claude --continue`, dépôt à 11:12:40 depuis un second terminal ; Claude, inactif, a été réveillé (présentée 11:12:41, acceptée et terminée 11:12:47). Le texte arrive avec l'étiquette native « Stop hook blocking error from command "FileChanged" » : c'est le libellé de Claude Code pour un réveil, pas une erreur |
| V3 | compaction (`/compact`) | **RÉEL (partiel, 2 essais)** | (a) dépôt **après** `/compact` (11:57:31) : réveil `FileChanged` 11:57:32, acceptée 11:57:40. (b) dépôt **avant** `/compact` (1127-1226-5b76fc, 12:26:36, boîte vraisemblablement sur `off`), compaction, puis `relancer` à 12:29:13 : présentée 12:29:13 via `FileChanged`, acceptée 12:29:20, texte intact, aucune double présentation : une instruction en attente traverse la compaction sans perte. Reste **non éprouvé** : une instruction **déjà présentée** mais non acceptée avant `/compact` (journal : aucune présentation avant 12:29:13), donc la reproposition par `SessionStart` (source `compact`) |
| V4 | fermeture, `claude --continue`, redémarrage | **RÉEL (partiel)** | fermeture puis `--continue` : SessionStart a déclaré la surveillance (prouvé par V2) ; redémarrage de la machine et réinjection d'une instruction en attente non encore observés |
| V5 | vrai quota | **À VALIDER** | prochaine interruption naturelle (aucun épuisement provoqué) |
| V8 | production FYGO | **RÉEL** | aucun fichier FYGO touché ; services actifs |

**Procédure de validation restante (environ 5 minutes, peu de quota) :**
1. `/exit`, puis `claude --continue` : SessionStart déclare la surveillance (V4, partie fermeture).
2. Laisser Claude finir un tour. Dans un second terminal :
   `fygo-boite deposer "ESSAI V2 : accuser réception puis terminer"`. Attendu : Claude se réveille seul en moins de
   30 s (V2).
3. Déposer une instruction normale, taper `/compact` avant qu'elle soit traitée. Attendu : elle est reproposée après la
   compaction (V3).
4. V5 se valide seul au prochain quota : `fygo-boite voir ID` montre l'historique, et `fygo-boite etat` la dernière
   erreur d'API.

## 13. Commandes du propriétaire (second terminal, compte compte-dev)

```sh
fygo-boite deposer "texte"                      # normale : fin du tour courant ou prochain message
fygo-boite deposer --urgente "texte"            # au prochain lot d'appels d'outils (réveil si Claude est inactif)
fygo-boite deposer --mission "texte"            # à l'ouverture de la prochaine session
echo "texte long" | fygo-boite deposer          # texte lu sur l'entrée standard (4 000 caractères au plus)
fygo-boite liste            # instructions ouvertes      fygo-boite liste --toutes   # historique complet
fygo-boite voir ID          # détail et historique       fygo-boite annuler ID "motif"
fygo-boite etat             # interrupteur, réveils, dernière erreur d'API, hooks présents
fygo-boite relancer         # signal de réveil (si une instruction attend et que la session est ouverte)
fygo-boite off | on         # INTERRUPTEUR immédiat
```

Commandes de Claude : `accepter`, `etape`, `reprendre`, `terminer`, `refuser`, `reconcilier` (`fygo-boite aide`).

## 14. Limites et retour arrière

**Limites :**
- V2 à V5 ne sont pas encore validés en réel (§ 12).
- Avec plusieurs sessions ouvertes, le fichier `session` désigne la dernière démarrée. Les commandes de Claude
  utilisent `CLAUDE_CODE_SESSION_ID` quand il est présent, ce qui est le cas constaté.
- La prise en compte reste déclarative : la consigne est en mémoire (`boite-instructions.md`) et elle est répétée dans
  chaque injection.
- Le bail de 10 min suppose des points d'étape réguliers pendant les longs travaux.
- Les priorités apparaissent dans ntfy : elles ne sont pas confidentielles, mais restent visibles de quiconque lit le sujet public.

**Retour arrière, du plus rapide au plus complet :**
1. `fygo-boite off` : immédiat, hooks muets.
2. `fygo-boite retirer-hooks` : retire les 6 hooks de la boîte et garde ntfy ; effet complet à la session suivante.
   À défaut : `cp ~/backups/claude-settings.json-avant-boite-20261127 ~/.claude/settings.json`.
3. Supprimer `~/.local/bin/fygo-boite`, et si on le souhaite le journal `~/.local/state/fygo-boite/`.
