# V0.19 — Fiabilité des missions : « terminée » seulement si les critères de sortie sont satisfaits

Chantier D de la mission de 12 h du 23/11/2026. Branche `v019-missions` (clone `~/experiments/fygo-v019-missions`),
fondée sur `main` 64dbc12 (V0.18). La production n'a pas été modifiée : la base a été lue en `mode=ro`, puis copiée.

Légende : **testé (réel)** = mesuré sur la machine ou la base réelle ; **testé (simulé)** = test automatique avec un
faux modèle de langage (tests/fake.py) ; **envisagé** = non réalisé.

## 1. Résumé

- Le moteur de missions était déjà très défendu (verrou par mission, journal d'étapes, reprise idempotente, confirmation
  humaine, contrôles automatiques bloquants, détection de boucles et de délais). L'audit des 33 missions réelles et
  17 scénarios simulés ont trouvé **cinq défauts restants**, corrigés :
  1. **livrables énumérés non contrôlés** (« Écrire deux fichiers : a.md …, et b.md … ») : seul le premier nom était
     exigé — missions 2, 3, 7, 28, 31, 33 concernées ;
  2. **livrable vide** (blancs seulement) accepté comme présent ;
  3. **double lancement** du même objectif (double clic web, commande relancée) : deux missions, deux exécutions ;
  4. **mission bloquée** (processus vivant mais muet) non distinguée d'une mission longue ;
  5. **PID du verrou écrasé par la sonde** : `MissionLock.state()` réinscrivait le PID du processus qui *sondait*
     (console, collecteur) à la place de celui de la mission — l'état réel du processus devenait invérifiable.
- Nouvelle **porte déterministe des critères de sortie** (`fygo/sortie.py`), journalisée pour chaque fin de mission
  (`criteres_sortie`) et reprise dans le rapport final.
- Scénarios : **7/17 réussis sur `main`, 17/17 sur la branche** (tableau § 5).
- Réévaluation des 33 missions historiques : **4 auraient changé de statut** (3 « terminées » sans preuve, 1 « terminée »
  malgré une annulation demandée) ; aucune mission « à relire » ou « échouée » ne serait devenue « terminée » (§ 6).

## 2. Audit « avant » des missions réelles (testé, réel, lecture seule)

Outil : `python3 scripts/missions-audit.py --db var/fygo.db --workspaces var/workspace [--json f]` (base ouverte en
`mode=ro`, copiée par l'API de sauvegarde SQLite dans un fichier temporaire supprimé ensuite ; aucun verrou sondé).

Base de production au 23/11 : 33 missions — done 18, needs_review 10, failed 3, cancelled 2. Durée (création → fin
déclarée) médiane 156 s, maximum 1 447 s (mission 27). 677 appels d'outils, dont 17 en erreur (rattrapés par l'agent),
8 reprises par le développeur après refus du relecteur, 7 reprises après interruption, 5 reprises bloquées pour
confirmation humaine. Aucun dépassement de délai d'étape ni boucle détectée dans l'historique.

| Problème historique | Missions | Constat |
|---|---|---|
| Interrompues puis reprises | 23, 24, 25, 26, 27, 29, 31 | essais volontaires de résilience (redémarrage, arrêt brutal) des 18–19/11 |
| Reprise non vérifiable | 23 | reprise antérieure au journal de début d'étape (V0.10) : effets de l'étape interrompue inconnus |
| Reprise rejouant une action à effet | 25 (`fs_write beta.txt`), 27 (`py_run sleep 40`) | après confirmation humaine, avant le registre d'idempotence V0.10 ; écriture identique (sans dommage) et calcul relancé |
| Actions à effet répétées à l'identique | 6, 9, 10, 12, 16, 18, 25, 27, 33 | surtout `py_run`/`tests_run` relancés pour vérifier, et réécritures identiques ; aucune écriture en ajout doublée |
| « Terminées » malgré erreurs / sans preuve | 1, 3, 8 | antérieures aux contrôles automatiques (V0.5) : ni contrôle ni relecture pour la 8 (essai technique sans modèle) |
| « Terminée » malgré une annulation | 32 | défaut connu du 19/11, corrigé alors (`checkpoint()`) ; désormais aussi refusé par la porte |
| Sorties sans preuve vérifiable (livrable absent) | 15, 18 (`rapport.md`), 28, 30 | statuts déjà non « done » (échec, à relire, annulées) |
| Processus laissés actifs | aucun constaté | mission 27 : l'agent a tenté 14 fois de détacher un processus (`nohup`, double `fork`, `setsid`, cron) ; voir § 3, l'isolation l'en empêche |
| Activité après la fin | aucune anormale | seulement contrôles a posteriori (`--verify`, appels au modèle), correctifs de dépôt, reclassements humains |
| Échecs explicites | 4, 5, 15 | erreur de modèle → `failed` (attendu) |

Reclassements humains (14, 19, 21 : done → needs_review) : les critères calculés sur le journal complet concordent avec
les trois décisions, mais grâce aux contrôles relancés *après* la fin ; à la fin de ces missions, ils étaient favorables
(exigences de contenu non reconnues par les contrôles : limite, § 8).

## 3. Ce qui existait déjà (non recréé)

| Exigence | Existant | Depuis |
|---|---|---|
| Identifiant unique | `missions.id` SQLite, un espace de travail `mission-N` par mission | V0.1 |
| Journal des étapes | `step_begin` / `step` (point de reprise), `mission_status` (chaque transition et sa raison) | 18/11, V0.10 |
| Reprise idempotente | étapes validées jamais rejouées ; actions à effet commencées → confirmation humaine (`--confirm`, constat d'empreinte) ; registre d'idempotence : un appel identique déjà réalisé n'est pas réexécuté | V0.10, V0.12 |
| Double exécution d'une même mission | verrou `flock` par mission (`MissionLock`), reprise refusée si le processus vit | 19/11 |
| Processus orphelin | `liveness()` (vivante / arrêtée / inconnue), avertissement « orpheline » du collecteur de surveillance | 19/11, V0.18 |
| Processus détachés par un agent | `bwrap --unshare-all --die-with-parent` : l'espace de PID meurt avec l'appel. **Mesuré ce jour** : `Popen(start_new_session)`, double `fork`+`setsid` et `nohup` lancés par `run_python` → **0 processus survivant** (essai réel, `~/experiments/tmp-v019/orphelins.py`) | V0.3 |
| Étape en erreur → pas « done » | `FAILED_STEP` (modèle en panne deux fois, délai d'étape, boucle) → `needs_review` | V0.10, V0.11 |
| Livrables contrôlés | `checks.check` : fichiers nommés après un verbe d'écriture, présents et non vides (bloquant) | V0.5 |
| Action sensible → humain | plan présenté avant toute action sensible (`--valider-plan`, empreinte), annulation / suspension contrôlées | V0.10, V0.12 |
| Mission très longue | collecteur : « en cours depuis plus de N h » | V0.18 |

## 4. Ce qui a changé (branche `v019-missions`)

| Fichier | Changement |
|---|---|
| `fygo/sortie.py` (nouveau) | `criteres(store, mid, goal, ws)` : plan entièrement validé · aucune étape en échec · contrôles exécutés et favorables · relecture favorable · livrables demandés présents, ordinaires, non vides · tests du dépôt réussis · aucune annulation demandée. Pure, en lecture seule ; `None` = non vérifiable (jamais compté comme réussite) |
| `fygo/agents.py` | porte appelée avant « done » (événement `criteres_sortie`, motifs en tête du verdict) ; `report()` l'expose ; refus d'un second lancement du même objectif tant que le premier vit ou n'a pas démarré (< 600 s), événement `mission_duplicate_refused`, option `autoriser_doublon` ; `process(mid)` : verrou, PID inscrit, présence dans `/proc`, PID réutilisé, inactivité, **« bloquée »** si vivante et muette au-delà de `missions.step_timeout_s` + `missions.stall_margin_s` (600 s) ; `active()` l'affiche avec un conseil ; `MissionLock.state()` sonde sans réécrire le PID ; `MissionLock.pid()` |
| `fygo/checks.py` | livrables énumérés : « Écrire/Créer N fichiers … » (les N premiers noms), éléments de liste (`-`, `1.`, `(2)`) après « verbe … : » ; « un module x.py » ; livrable texte fait de blancs refusé |
| `fygo/webmissions.py` | second envoi web identique dans les 120 s refusé (la mission n'existe pas encore en base au second clic), événement `web_mission/doublon_refuse` |
| `fygo/__main__.py` | `fygo mission --doublon` ; refus affiché proprement (sortie ≠ 0, pas de trace) |
| `scripts/missions-audit.py` (nouveau) | audit et réévaluation historique, lecture seule sur copie |
| `tests/test_v019_missions_fiabilite.py` (nouveau) | 17 scénarios simulés S1–S13 |

Compatibilité : aucune migration de schéma (tables `missions` et `events` inchangées, nouveaux types d'événements
seulement). Les missions passées ne sont pas modifiées ; la réévaluation est un calcul.

## 5. Scénarios reproduisant les incidents (testé, **simulé** : faux modèle de langage)

Même fichier de tests exécuté sur une extraction de `main` 64dbc12 (« avant ») et sur la branche (« après »).

| # | Scénario (incident d'origine) | Avant | Après |
|---|---|---|---|
| S1 | arrêt brutal entre deux étapes → reprise : aucune action rejouée (missions 23–26) | ✔ | ✔ |
| S2 | arrêt après une écriture de l'étape en cours → reprise suspendue, confirmation humaine (25, 27) | ✔ | ✔ |
| S3 | processus vivant mais muet → signalé « bloquée » | ✘ (erreur) | ✔ |
| S4a | mission « en cours » sans processus → « arrêtée », conseil de reprise | ✔ | ✔ |
| S4b | état réel du PID (inscrit, présent, vivant) | ✘ (erreur ; PID écrasé par la sonde) | ✔ |
| S5 | étape en échec (HTTP 500 sur tous les modèles) → pas « done » | ✔ | ✔ |
| S6 | livrables énumérés « Écrire deux fichiers : … et … », le second absent → pas « done » (28, 31, 33) | ✘ (done) | ✔ |
| S6b | livrables en liste numérotée, le second absent → pas « done » (31) | ✘ (done) | ✔ |
| S7 | livrable fait de blancs → pas « done » | ✘ (done) | ✔ |
| S8 | non-régression : mission correcte → « done » | ✔ | ✔ |
| S9 | plan avec écriture et `--valider-plan` → suspendue, aucune action avant approbation | ✔ | ✔ |
| S10 | second lancement du même objectif, premier vivant → refusé, aucune mission créée | ✘ (doublon) | ✔ |
| S10b | second lancement, premier créé mais pas démarré → refusé | ✘ (doublon) | ✔ |
| S10c | objectif identique après la fin du premier → accepté | ✔ | ✔ |
| S11 | double envoi web → une seule unité lancée | ✘ (deux) | ✔ |
| S12 | critères de sortie journalisés et dans le rapport final | ✘ (erreur) | ✔ |
| S13 | annulation demandée → la porte refuse « done » (32) | ✘ (erreur) | ✔ |
| | **Total** | **7 / 17** | **17 / 17** |

Non-régression (ciblée) : `test_checks`, `test_audit_checks`, `test_missions_persist`, `test_missions_v010`,
`test_v011_missions`, `test_core`, `test_chat_assistant`, `test_securite_adversariale`, `test_interruptions_matrice`,
`test_v012_plan`, `test_v012_securite`, `test_resources`, `test_v02` : 298 tests, tous réussis. Suite complète : laissée
au coordinateur.

PID écrasé (réel, hors faux modèle) : verrou contenant `424242`, une sonde `state()` — avant : le fichier contient le PID
de la sonde ; après : `424242` conservé.

## 6. Réévaluation des 33 missions historiques (testé, réel, lecture seule sur copie)

| Mission | Statut | Réévalué | Raison |
|---|---|---|---|
| 1 | done | needs_review | aucun contrôle automatique journalisé (antérieure aux contrôles) |
| 3 | done | needs_review | idem |
| 8 | done | needs_review | ni plan, ni contrôle, ni relecture (essai technique sans modèle) |
| 32 | done | cancelled | annulation demandée pendant la dernière étape (défaut du 19/11) |

Avant : done 18 · needs_review 10 · failed 3 · cancelled 2. Après : **done 14** · needs_review 13 · failed 3 ·
cancelled 3. Les 14 « terminées » restantes satisfont tous les critères vérifiables ; pour 6 et 9 (aucun livrable nommé)
et pour les espaces de travail disparus (1–3), le critère « livrables » est non vérifiable. Chacune des 15 missions non
« done » échoue à au moins un critère (cohérence de la règle). Les livrables énumérés des missions 28–33 étaient
présents : le défaut S6 était latent, pas encore survenu en production.

## 7. Démonstration réelle (instance isolée)

Testé (réel), 23/11 22 h 59 : instance d'essai `scripts/essai.py creer v019m --ref v019-missions --copie-base` (base
copiée, espace de travail propre), modèle local de production via le routeur, sous le verrou
`flock ~/experiments/.gpu-bench.lock` (attente de 22 h 53 à 22 h 59, évaluation GPU d'un autre agent en cours).

- Objectif à livrables énumérés (cas S6) : « Écrire deux fichiers : demo1-v019.md … et demo2-v019.md … ».
- Mission 34 : **done** en 40 s ; `checks` reconnaît les **deux** livrables (157 et 167 octets) ; événement
  `criteres_sortie` : plan, étapes, contrôles, relecture, livrables — tous satisfaits.
- Second lancement du même objectif 8 s après le premier : **refusé** (`fygo mission : mission 34 au même objectif déjà en
  cours d'exécution (processus vivant) : pas de doublon …`, code de sortie 1), événement `mission_duplicate_refused`,
  une seule mission créée.
- Le refus d'une mission incomplète par la porte n'a pas été observé en réel (le modèle a produit les deux fichiers) :
  il reste prouvé par les scénarios simulés S6, S6b, S7.
- Instance arrêtée et supprimée ensuite (`essai.py nettoyer v019m`).

## 8. Limites

- Les critères ne lisent que ce que la consigne rend reconnaissable (noms de fichiers, nombres, rubriques) : une
  exigence de contenu (missions 14, 19, 21) reste du ressort du relecteur et du propriétaire.
- « Bloquée » repose sur l'inactivité du journal : une étape légitimement longue sans aucun événement (un seul appel
  d'outil de plus d'une heure) serait signalée — seuil réglable (`missions.stall_margin_s`).
- Doublon : comparaison exacte de l'objectif ; une reformulation n'est pas un doublon. Le refus web vaut 120 s
  (au-delà, la mission existe en base et le refus du moteur prend le relais tant qu'elle vit).
- Le collecteur de surveillance (`fygo/surveillance/collector.py`) n'utilise pas encore `process()` (signal
  « bloquée ») : non modifié pour éviter un conflit avec les autres chantiers — suite proposée.
- Les scénarios S1–S13 sont simulés (faux modèle) : ils prouvent la logique de l'orchestrateur, pas le comportement d'un
  modèle réel.

## 9. Retour arrière

Branche non fusionnée. Après fusion : `git revert` des commits de la branche ; aucune donnée à migrer (les événements
`criteres_sortie`, `mission_duplicate_refused` restent lisibles et ignorés par l'ancien code).
