# FYGO OS V0.12 — agent autonome et missions

Date : 20-21/11/2026. Branche `v012-missions` (clone `~/experiments/fygo-v012-missions`, au-dessus de la V0.11).
Production non touchée : aucun service redémarré, aucune installation. Essai isolé `missions12` (port 8097, créé par
`scripts/essai.py`, nettoyé à la fin).

Légende : **testé** = exécuté et vérifié ici · **simulé** = modèle simulé (tests/fake.py), code FYGO réel · **réel** = vrai
modèle (:8080, sous `flock ~/experiments/.gpu-bench.lock`) · **non validé** = pas exécuté.

## 1. Avant / après

| Sujet | Avant (V0.11) | Après (V0.12) | Statut |
|---|---|---|---|
| Plan avant action | plan puis exécution immédiate | `--valider-plan` (ou `[missions] plan_confirmation = true`) : plan présenté (étapes, rôles, droits, outils, outils à effet, bases, relecteur), mission « suspendue », **aucun outil appelé** ; seule l'approbation de CE plan (empreinte) la lance | testé, simulé, réel (planification) |
| Plan modifié après présentation | — | empreinte = plan + liste blanche ; empreinte fausse, ancienne ou plan/liste blanche modifiés → refus journalisé (`plan_refused`) | testé |
| Arrêt APRÈS une action, AVANT son enregistrement | reprise bloquée, décision humaine à l'aveugle (« faites » / « à refaire ») | reprise toujours bloquée ; l'intention d'écriture porte l'empreinte du fichier avant / attendue → **constat** affiché (« effet présent », « effet absent », « indéterminé ») ; décision explicite `--interrompues constat` (refusée si indéterminé : py_run, contenu identique) | testé (SIGKILL réel) |
| SIGKILL pendant `fygo kb add` d'un nouveau document | **document sans extrait, ensuite déclaré « inchangé » : jamais réindexé (20/20)** | ancienne version retirée, document et extraits écrits dans **une** transaction ; document orphelin existant réindexé | testé (SIGKILL réel, avant / après) |
| SIGKILL pendant la nouvelle version d'un document | **document disparu de la base (20/20)** jusqu'à un nouvel ajout | ancienne version intacte (20/20) | testé (SIGKILL réel, avant / après) |
| Console /missions | état, étapes validées, actions, erreurs | + plan à approuver (tableau, outils à effet en rouge, empreinte, bouton « Approuver ce plan… » avec saisie `APPROUVER N`), actions en attente de confirmation avec constat, plan et progression (faite / en cours / interrompue / en échec / à venir), étape courante et ses dernières actions, case « me présenter le plan » (cochée par défaut) | testé au navigateur (Firefox sans tête) |
| Chat | — | `mission_resume` refuse une mission dont le plan attend l'approbation (le chat ne peut pas approuver) | testé |

## 2. Plan présenté et approuvé (`fygo/agents.py`)

- `Orchestrator.plan_view(steps, grant)` : par étape, rôle, tâche, droits effectifs (configuration courante ∩ liste
  blanche), outils réellement proposés, outils à effet (registre `fygo/idempotence.py`) ; relecteur ; bases ; droits
  sensibles ; empreinte `plan_fingerprint` (sha256 du plan et de la liste blanche, 16 caractères).
- Après le plan et la liste blanche, si la mission le demande : événement `plan_pending` (la présentation), exception
  `PlanPending`, statut « suspendue », résultat « plan à approuver : empreinte … », notification locale. Un plan sans
  aucun outil ni droit à effet est approuvé automatiquement (`plan_approved`, « automatique »), sauf
  `[missions] plan_confirmation_toujours = true`.
- Reprise : tant que le dernier `plan_pending` n'a pas de `plan_approved` de même empreinte, `resume` ne fait rien
  (`--confirm` n'approuve pas un plan). `--approuver-plan EMPREINTE` : l'empreinte doit être celle présentée ET celle
  recalculée sur le journal ; sinon `plan_refused` et erreur.
- Interfaces : CLI `fygo mission --valider-plan -- "objectif"`, `fygo mission --resume N --approuver-plan EMPREINTE` ;
  web `POST /api/missions/N/approuver` (`{"empreinte", "confirmation": "APPROUVER N"}`, permission nouvelle
  `missions.approuver`, propriétaire seulement par défaut), lancement par `systemd-run --user` comme la reprise ; la
  proposition web transmet `valider_plan`.
- Droits modifiés entre présentation et approbation : une réduction s'applique (intersection à chaque appel), un ajout
  n'est pas accordé (testé, `tests/test_v012_securite.py`).

Réel (vrai modèle, 21/11, essai `missions12`) : « Écris synthese.md : trois points clés sur l'écriture atomique… » →
plan de 3 étapes (librarian, developer, verifier) + relecteur présenté en 2 min 41 (attente du verrou GPU comprise), aucun
outil appelé ; outils à effet listés : memory_save, fs_write, fs_edit, py_run, web_search, web_fetch, mcp git ;
empreinte 5477895189d93450. Approbation par `fygo mission --resume 34 --approuver-plan 5477895189d93450` (sous le verrou GPU) : `plan_approved` (acteur human), puis 3 étapes et la relecture en 93 s ; 9 appels d'outils, tous autorisés par le plan (kb_search ×6, fs_write ×1, fs_read ×2) ; statut « terminée », relecteur indépendant favorable (la base fygo-docs ne traite pas du sujet : le livrable le signale). Aucun outil avant l'approbation.

## 3. Campagne d'arrêts brutaux (SIGKILL réel)

Méthode : `tests/sigkill_launch.py` exécute `python -m fygo …` (code réel) en retenant le processus au point visé —
enveloppe de `Store.event` (avant / après un événement), d'une méthode, ou d'une requête SQL — puis l'essai tue le groupe
de processus par SIGKILL et reprend avec le code réel. Le point est exact (pas de sondage) : la fenêtre « après l'action,
avant l'événement `tool` » dure quelques microsecondes en fonctionnement normal. Aucune modification du code de FYGO pour
l'essai. Modèle simulé, dossier d'essai isolé. Scénarios : `tests/sigkill_v012.py` ; campagne : `scripts/sigkill_v012.py`.

Campagne du 20/11 21 h 40 (20 essais par moment, `~/experiments/fygo-v012-missions-var/sigkill-v012-20261120-214043.json`) :

| Moment de l'arrêt | Tués | Réussis | Critère |
|---|---|---|---|
| avant une action (fs_write décidé, ni journalisé ni fait) | 20 | 20 | aucune confirmation demandée, action faite une fois |
| pendant une écriture (16 Mio, V0.11) | 20 | 20 | jamais de fichier partiel, confirmation exigée, contenu exact |
| **après une écriture, avant son enregistrement** | 20 | 20 | reprise bloquée, constat « effet présent », décision `constat` → ajout non doublé |
| **après une exécution de code, avant son enregistrement** | 20 | 20 | reprise bloquée, `constat` refusé (indéterminable), décision « faites » → code non réexécuté |
| pendant l'exécution de code (py_run 45 s, V0.11) | 20 | 20 | code tué avec la mission, aucun orphelin, confirmation exigée |
| pendant une recherche documentaire (kb_search) | 20 | 20 | lecture idempotente : reprise sans confirmation, base intègre (`PRAGMA integrity_check`) |
| pendant une indexation — nouveau document | 20 | 20 | jamais de document sans extrait ; nouvel ajout « ajouté » |
| pendant une indexation — nouvelle version | 20 | 20 | ancienne version conservée |
| pendant une demande de confirmation (plan présenté, puis approbation journalisée) | 20 | 20 | aucune action sans approbation ; après arrêt pendant l'approbation, mission terminée, action une seule fois |

Total 180/180. Durée d'un essai : 0,5 à 3,2 s.

Avant / après pour l'indexation (même essai sur le code V0.11, clone `~/experiments/fygo-v012-avant` à b0c3132,
`sigkill-v012-20261120-214431.json`) : nouveau document **0/20** (document 1, extraits 0, nouvel ajout « inchangé ») ;
nouvelle version **0/20** (document disparu). Après correction : 20/20 et 20/20.

Fenêtre critique — ce qui reste humain : une action non idempotente commencée sans résultat bloque toujours la reprise.
Le constat n'est qu'une aide : il compare l'empreinte du fichier réel à celles d'avant et d'après, pour fs_write et
fs_edit seulement. py_run, tests_run, image, MCP, mémoire : aucun constat, décision humaine « faites » ou « a_refaire ».

## 4. Interface (/missions)

Vérifiée dans Firefox sans tête sur l'essai `missions12` (`scripts/verify-missions-v012.py`, compte « propriétaire »
puis « utilisateur ») ; captures dans `~/experiments/fygo-v012-missions-var/captures/` :

- `v012-plan-a-approuver.png` : plan, droits, outils à effet en rouge, empreinte, cause « plan à approuver avant toute
  action » ; clic sur « Approuver ce plan… » avec une confirmation fausse → « Refusé », aucune approbation journalisée ;
- `v012-actions-a-confirmer.png` : mission tuée après une écriture : tableau « actions en attente de confirmation »
  (constat « effet présent »), étape « interrompue », aperçu de reprise avec constat et case « J'ai vérifié… » ;
- `v012-mission-finie.png` : plan et progression (étape faite), étapes validées, résultat ;
- `v012-mission-reelle.png` : mission n° 34 du vrai modèle, terminée après approbation ;
- `v012-utilisateur-cloisonne.png` : un compte « utilisateur » ne voit aucune mission des autres ; détail → « inconnue ».

Les missions de démonstration de l'essai ont des données fictives ; deux sont produites par le modèle simulé (indiqué
dans leur objectif « Données fictives »), une par le vrai modèle.

## 5. Résultats

- Nouveaux tests : `tests/test_v012_plan.py` (11), `tests/test_v012_sigkill.py` (8, SIGKILL réel),
  `tests/test_v012_securite.py` (19, voir docs/V012-SECURITY-CAMPAGNE.md).
- Modifiés : `test_chat_assistant` (un « oui » sur une proposition qui n'est plus la dernière présentée est refusé),
  `test_chat_security` (proposition présentée), `test_securite_adversariale` (origine `--lance-par` avant « -- »).
- Vérification au navigateur : 19/19 contrôles OK (`scripts/verify-missions-v012.py`, essai `missions12`, port 8097).
- Suite complète : voir ci-dessous (§ 5 bis).

## 6. Limites

- Le plan approuvé est celui du planificateur : les tâches restent du texte interprété par les modèles ; ce sont les
  droits et outils listés qui bornent ce que la mission peut faire, pas la formulation de la tâche.
- Presque tout plan est « sensible » avec la configuration de production (le relecteur a memory_save et MCP) : avec
  l'option, l'approbation est demandée à chaque mission.
- Le constat ne couvre que fs_write / fs_edit ; un fichier modifié par autre chose entre l'arrêt et la reprise donne
  « indéterminé ».
- Option désactivée par défaut côté moteur (`[missions] plan_confirmation`), activée par défaut dans la case de la
  console web ; les missions du chat ne la demandent pas (décision du propriétaire).
- Coupure de courant, disque plein : non simulés.

## 5 bis. Suite complète

Testé le 20/11 : `python3 -m unittest discover -s tests -t .` → **769 tests en 370 s, OK (5 ignorés)**, dont 38 tests
V0.12 (plan 11, SIGKILL 8, sécurité 19).

## 7. Décisions pour le propriétaire

1. Activer `[missions] plan_confirmation = true` en production (toutes les missions, chat compris, attendent alors une
   approbation dans la console).
2. Fusion de `v012-missions` dans main et redémarrage de fygo-ui et de l'adaptateur de chat (correctifs du chat et de la
   console : voir la campagne sécurité).
3. Donner une étiquette distincte à chaque code d'accès web (`fygo ui-code … --label`) : le cloisonnement des missions
   d'un compte « utilisateur » repose sur l'étiquette.
