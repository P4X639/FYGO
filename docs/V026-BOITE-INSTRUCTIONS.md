# V0.26 — Communication asynchrone avec Claude Code : étude d'architecture (27/11)

Étude et essais légers seulement : **rien n'est installé ni activé** (aucun hook ajouté, `~/.claude/settings.json`
inchangé, aucune page FYGO modifiée). Prototype : `~/experiments/v026-boite/boite.py`.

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
