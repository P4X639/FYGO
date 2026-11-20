# Missions V0.10 — plus faciles à utiliser, superviser et reprendre (chantier 4)

Branche `v010-missions` (clone `~/experiments/fygo-v010-missions`), issue de `v09-rc1`. **Rien n'est déployé.**
Statuts : **code** (écrit) · **testé** (tests unitaires) · **intégration** (instance d'essai, faux modèle ou API réelle) ·
**réel** (instance d'essai, vrai modèle local, sous le verrou GPU).

## 1. Audit des 12 points (avant / après)

| # | Point | Avant (v09-rc1) | Après (v010-missions) | Statut |
|---|---|---|---|---|
| 1 | Création en langage naturel | `fygo mission "objectif"` ; console : proposition puis confirmation ; chat : `mission_propose` puis « oui ». Le dossier de données (`--data`) n'existait qu'en ligne de commande | idem + **dossier de l'espace documentaire** choisi dans la console (vérifié avant la proposition, passé en `--data=…` avant `--`) | code, testé, réel (cas 1, 2) |
| 2 | Décomposition en étapes | planificateur (1 à 6 étapes JSON, rôles autorisés, repli à une étape) ; plan visible dans la chronologie | inchangé ; le plan est repris dans l'estimation de la mission en cours (rôle, modèle, outils par étape) | réel |
| 3 | Estimation des ressources | **absente** avant lancement (`fygo plan` explique le routage d'une demande, pas la durée d'une mission) | `fygo/missionestim.py` : modèles retenus par rôle, outils par rôle avec leur classe d'idempotence, **durée tirée des missions réelles** du journal (missions semblables si ≥ 3, sinon toutes, fourchette interquartile), sinon « **inconnue** » ; opérations sensibles détectées dans l'objectif. Affichée à la proposition (console, `GET /api/missions/estimation`, `fygo mission --estimate`) ; durée restante d'une mission en cours | code, testé, réel |
| 4 | Choix des outils | Guardian : outils par rôle ([guardian.roles]) ; invisible avant lancement | affiché dans l'estimation (par rôle, avec la classe) ; registre d'idempotence `fygo mission --idempotence` | code, testé |
| 5 | Historique d'exécution | `--history`, chronologie, journal brut paginé | + événements `pause_requested`, `mission_paused`, `mission_notice` ; `resume_confirmed` dit combien d'actions étaient faites / interrompues et la décision humaine | testé, réel |
| 6 | Progression | étapes validées / prévues, pourcentage, durée écoulée | + durée restante estimée (médiane réelle par rôle + relecture), sinon « inconnue » | code, testé |
| 7 | Annulation | CLI, console (« ANNULER N »), chat (« oui ») ; appliquée entre deux étapes | inchangée + notification de fin | réel (cas 4) |
| 8 | **Suspension** | **n'existait pas comme action** : le statut `suspended` ne servait qu'à bloquer une reprise à confirmer | `Orchestrator.pause` : demande journalisée, appliquée **avant l'étape suivante** (ou avant la relecture), jamais au milieu d'une action ; en attente → appliquée dès la première étape ; processus déjà arrêté → suspendue tout de suite. Reprise **explicite** seulement. CLI `--pause N --reason`, API `POST /api/missions/N/suspendre` (permission **`missions.suspendre`**, session, CSRF, « SUSPENDRE N »), bouton de la console, outil de chat `mission_pause` (désactivé par défaut) | code, testé, réel (cas 6) |
| 9 | Reprise après interruption | verrou de mission, garde par **risque** (write/exec/net/media/mcp) ; reprise confirmée = étape rejouée entière, **les actions déjà réalisées étaient réexécutées** (test historique : `b.txt` = « xx ») | **registre explicite** (`fygo/idempotence.py`) ; **empreinte** de chaque appel ; à la reprise confirmée, un appel identique **déjà réalisé n'est pas réexécuté** (verdict `deja_fait`, résultat d'origine rendu à l'agent) ; une action **commencée sans résultat** (effet inconnu) exige la vérification humaine, qui dit « faites » (jamais réexécutée) ou « à refaire » | code, testé, réel (cas 3) |
| 10 | Confirmation des opérations sensibles | lancement, annulation, reprise confirmés ; Guardian confine les fichiers ; aucun avertissement avant lancement | + opérations sensibles annoncées à la proposition (suppression, hors périmètre, envoi externe, écrasement) avec le contrôle réellement appliqué ; refus réel vérifié | code, testé, réel (cas 5) |
| 11 | Livrables | liste des fichiers de l'espace de travail, entrées copiées comprises, sans emplacement | `Orchestrator.deliverables` : emplacement absolu, taille, SHA-256 court ; entrées `donnees/` (et conversions, manifeste) exclues ; fichiers cachés, liens, `.run.py` exclus. Console, `--deliverables N` | code, testé, réel |
| 12 | Notification de fin | aucune (événement `mission_end` seulement) | événement **`mission_notice`** (fin, annulation, suspension : statut, durée, livrables, emplacement) ; bandeau « Dernières fins de mission » de la console ; `GET /api/missions/notifications` ; une ligne `[fygo] Mission n° N …` dans le journal systemd de l'unité. **Aucune notification externe** | code, testé, réel |

## 2. Registre d'idempotence (`fygo/idempotence.py`)

| Classe | Outils | Reprise |
|---|---|---|
| idempotent | `fs_list`, `fs_read`, `fs_grep`, `kb_search`, `memory_search` | rejouée librement |
| non_idempotent | `fs_write`, `fs_edit`, `py_run`, `tests_run`, `media_generate`, `memory_save` | intention journalisée **avant** exécution ; contrôle à la reprise |
| externe | `web_search`, `web_fetch`, tout `mcp__…` | traité comme non idempotent |
| (inconnu) | tout outil absent du registre | non idempotent (prudence) |

Garanties testées (`tests/test_missions_v010.py`) : chaque outil de `guardian.TOOLS` est classé ; le registre est au moins aussi
strict que l'ancienne règle par risque ; deux appels ne partagent une empreinte que s'ils ont le même outil et les mêmes
arguments complets (ordre des clés neutralisé).

Reprise d'une étape interrompue après au moins une action à effet :

1. `resume` sans confirmation → statut `suspended`, cause « actions non idempotentes à confirmer », **rien n'est exécuté** ;
2. l'aperçu (`GET /api/missions/N/reprise`, console « Vérifier la reprise ») sépare les actions **réalisées** (résultat
   journalisé) et **interrompues** (intention sans résultat), avec les fichiers modifiés depuis le dernier point de reprise ;
3. reprise confirmée (`--confirm`, case cochée) : l'étape est rejouée ; tout appel identique à une action réalisée renvoie
   « DÉJÀ FAIT » sans s'exécuter ; une action interrompue est traitée selon la décision humaine
   (`--interrompues faites|a_refaire`, liste de la console). L'agent reçoit en contexte la liste des actions déjà faites.

Limite : la déduplication porte sur l'appel **identique**. Si le modèle, en rejouant l'étape, formule un appel différent
(autre code `py_run`, autre contenu), il s'exécute : c'est pourquoi la reprise reste soumise à la vérification humaine et
que la consigne de reprise lui demande de ne pas refaire ces actions. Voir le cas réel 3.

## 3. Suspension

- Demande : `fygo mission --pause N --reason "…"`, console (bouton « Suspendre… », confirmation « SUSPENDRE N »), API, chat
  (`[chat] outil_suspension = true`, puis « oui »).
- Appliquée au prochain point d'étape (début d'un groupe d'étapes, ou avant la relecture) : statut `suspended`, résultat
  « suspendue : motif », événements `mission_paused` et `mission_notice`. L'action en cours n'est jamais coupée.
- Reprise : explicite (`--resume N`, console « Reprendre… », chat `mission_resume` puis « oui ») ; la reprise lève la
  demande (événement `mission_resume`), ne rejoue aucune étape validée et n'exige aucune confirmation (aucune action en
  suspens à ce point). Une mission suspendue peut aussi être annulée.
- Matrice (tests/test_interruptions_matrice.py, `TestPauseMatrix`) : demande pendant le plan, pendant l'écriture de
  l'étape 1, après son point de reprise, pendant l'écriture de l'étape 2, pendant la relecture ; puis « demande puis
  SIGKILL ». À chaque point : chaque fichier écrit **exactement une fois**.

## 4. Cas pratiques réels

(voir section 6 — résultats)

## 5. Limites

(voir section 7)

## 6. Commandes pour essayer

```bash
cd ~/experiments/fygo-v010-missions
python3 scripts/essai.py creer missions --depot ~/experiments/fygo-v010-missions --ref v010-missions --port 8099 --copie-base
# ~/experiments/essais/missions/fygo.toml (ESSAI seulement) :
#   [ui] auth = "session", actions = true
#   [ui.roles] test = [... toutes les permissions, dont "missions.suspendre" ...]
python3 scripts/essai.py demarrer missions
cd ~/experiments/essais/missions/src
export FYGO_CONFIG=~/experiments/essais/missions/fygo.toml
python3 -m fygo mission --estimate "Analyse les documents du dossier donnees/ et écris synthese.md"
python3 -m fygo mission --idempotence
python3 -m fygo ui-login --role test          # lien de connexion (2 min, une fois) → http://127.0.0.1:8099/missions
flock ~/experiments/.gpu-bench.lock python3 scripts/missions-v010-cas.py --ui http://127.0.0.1:8099 --cas 1 2 3 4 5 6 \
    --sortie ~/experiments/essais/missions/rapports/cas.json
python3 -m fygo mission --pause N --reason "pause pour vérifier"
python3 -m fygo mission --resume N [--confirm --interrompues faites|a_refaire]
python3 -m fygo mission --deliverables N
# fin
cd ~/experiments/fygo-v010-missions && python3 scripts/essai.py nettoyer missions
```
