# FYGO OS V0.11 — missions robustes et sécurité côté serveur

Date : 20/11/2026. Branche `v011-missions` (clone `~/experiments/fygo-v011-missions`, partie de main = V0.10 fusionnée).
Production non touchée, aucun service redémarré, aucune installation. Toutes les vérifications ci-dessous ont été
exécutées avec un **modèle simulé** (tests/fake.py) ; le code de FYGO, lui, est le code réel (Guardian, orchestrateur,
SQLite, système de fichiers, processus). Aucun appel au vrai modèle (voir § 6).

Légende : **testé** = exécuté et vérifié ici · **simulé** = exécuté avec le modèle simulé · **non validé** = pas exécuté.

## 1. Avant / après

| Sujet | Avant (V0.10) | Après (V0.11) | Statut |
|---|---|---|---|
| Chiffre faux, relecteur favorable | mission « terminée » (cas réel n° 1 : 2 erreurs acceptées) | chaque nombre affirmé doit se retrouver dans une source ; sinon « à vérifier », contrôle bloquant → « à relire » | testé, simulé |
| Sortie d'outil au-delà de 500 caractères | perdue (journal tronqué) | journal complet des preuves hors de l'espace de travail (`.preuves/mission-N.jsonl`) | testé |
| SIGKILL pendant `fs_write` | **9 fichiers partiels sur 20** sous le nom du livrable (48 Mio) | **0 sur 20** : écriture atomique (fichier caché + fsync + `os.replace`) ; fichiers temporaires supprimés à la reprise | testé (SIGKILL réel) |
| Annulation pendant une étape | appliquée seulement avant l'étape suivante | appliquée aussi avant chaque appel d'outil | testé, simulé |
| Même appel d'outil répété | arrêté seulement par le quota (24 appels) | 3e appel identique refusé, 2e boucle → étape « en échec » | testé, simulé |
| Étape trop longue | aucune limite | `[missions] step_timeout_s` (3 600 s par défaut) → étape « en échec » | testé, simulé |
| Rapport final | dispersé dans le journal | `mission-N-rapport.json` / `.md` : étapes, contrôles, affirmations et leur source, droits, refus, boucles, reprises, livrables (sha256) ; `fygo mission --report N` | testé |
| Droits d'une mission | tous les rôles configurés, à tout moment (y compris l'écriture par la « réparation » d'une mission de recherche) | liste blanche par mission (rôles du plan + relecteur, `--droits`, `--bases`), contrôlée par le Guardian | testé, simulé |
| Reprise après réduction des droits d'un rôle | droits courants déjà lus (non testé) ; droits ajoutés après la création accordés | droits courants ∩ liste blanche : réduction appliquée, ajout **non** accordé | testé, simulé |
| Objectif « --resume=000000000007 » proposé depuis le chat | **lu comme une option** : reprise de la mission d'un autre compte, sans contrôle d'appartenance | « -- » avant l'objectif ; un compte non propriétaire transmet ses bases (`--bases`) | testé |
| `fs_grep` et liens symboliques | **suivait un lien vers l'extérieur** (contenu rendu à l'agent) | liens et cibles hors espace ignorés | testé |
| Outil MCP : injection invisible / dans le schéma / nom imitant un outil interne | non détectés | normalisation Unicode, schéma contrôlé, noms validés | testé |
| Résultat MCP rejoué à la reprise | rendu même si le rôle avait perdu le droit sur ce serveur | droit serveur / outil revérifié avant | testé |
| `web_fetch` d'une adresse ambiguë (`https://a\@hôte-autorisé/`) | requête lancée | refusée (identifiants, `\`, blancs, port non standard) | testé |

## 2. Missions robustes

### 2.1 Vérification déterministe des affirmations chiffrées (`fygo/preuves.py`)

Principe : une étape exécutée n'est pas un résultat correct, et l'avis d'un modèle n'est pas une preuve. Pour chaque
livrable texte (`.md`, `.txt` nommés par la consigne, sinon ceux de la racine de l'espace), chaque nombre affirmé est
cherché dans les **sources** :

- sorties complètes des outils qui calculent ou lisent une source (py_run, kb_search, web_*, memory_search, MCP,
  tests_run ; fs_read / fs_grep **seulement** pour un fichier que la mission n'a pas écrit) ;
- extraits de base cités par le livrable ; données d'entrée (`donnees/`) ; la consigne.

Ne comptent pas : fs_write / fs_edit, la relecture de ce que la mission a écrit, le compte rendu des agents.
Concordance à la précision écrite (12,3 couvre 12,34 ; 1 234 couvre 1234 ; 12,5 % couvre 0,125). Ignorés : entiers 0
à 10 sans unité, années, dates et heures, renvois, adresses, noms de fichiers, identifiants (gpt-oss-20b, V0.10).

Effet : contrôle « chiffres retrouvés » dans `fygo/checks.py` ; **bloquant** par défaut (`[missions] claims_blocking`),
donc « terminée » impossible avec une affirmation « à vérifier », quel que soit le relecteur. Événement `claims` au
journal ; tableau dans le rapport final.

Tests (`tests/test_v011_missions.py`, simulé) : nombre sans source + relecteur favorable → « à relire » ; nombre calculé
par py_run → « terminée » ; **calcul juste à côté d'un chiffre faux (48 500 / 45 800) → attrapé** ; relecture de son propre
fichier (fs_read, fs_grep) → pas une source ; données d'entrée et consigne → sources ; nombre au-delà de 500 caractères
de sortie → retrouvé ; journal des preuves illisible par les agents.

### 2.2 Arrêts brutaux, annulation, boucles, délais

- **Écriture atomique** (`guardian.atomic_write`) pour fs_write (y compris l'ajout), fs_edit, le correctif final et le
  rapport. Un fichier temporaire `.fygo-tmp-*` est caché (jamais listé ni livrable), son nom est réservé, et il est
  supprimé à la reprise (événement `partial_cleaned`).
- **Annulation** : vérifiée avant chaque appel d'outil (l'action en cours n'est jamais coupée).
- **Boucle** : empreinte outil + arguments ; une lecture redevient légitime après une écriture réussie.
- **Délai par étape** : vérifié avant chaque appel au modèle et à chaque outil ; un appel au modèle en cours n'est pas
  interrompu (son propre délai : 900 s dans `fygo/llm.py`).

**SIGKILL réel** (`tests/sigkill_harness.py`, `scripts/sigkill_missions.py`) : `python -m fygo mission` lancé dans son
propre groupe de processus, tué par SIGKILL (groupe entier), puis repris par le code réel. Dossier d'essai
`~/experiments/fygo-v011-missions-var` (configuration et base **neuves**, pas une copie de var : la copie aurait emporté les
clés) ; le harnais refuse le var de production. Modèle simulé.

| Moment de l'arrêt (20 essais chacun, 20/11 15 h 39, 132 s) | Tués | Fichier après l'arrêt | Confirmation exigée à la reprise | Statut final | Contenus exacts |
|---|---|---|---|---|---|
| pendant fs_write de 48 Mio (délai aléatoire 0–80 ms après l'intention) | 20 | absent 8, complet 12, **partiel 0** | 20/20 | terminée 20/20 | 20/20 |
| pendant l'attente du modèle, après un ajout | 20 | — | 20/20 | terminée 20/20 | 20/20 (ajout non doublé) |
| pendant py_run (code de 45 s) | 20 | — | 20/20 | terminée 20/20 | aucun processus survivant, 0 « fini.txt » |
| entre deux étapes | 20 | — | 0/20 | terminée 20/20 | 20/20 (rien rejoué) |

Avant / après, même essai d'écriture sur le code de main (65e45d4, clone `code-avant`) : **9 fichiers partiels sur 20**
(0 octet ou 2 Mio sur 48 Mio, sous le nom définitif). Après : 0 sur 20 ; 5 fichiers temporaires laissés par l'arrêt,
tous supprimés à la reprise. Rapports : `~/experiments/fygo-v011-missions-var/sigkill-20261120-153857.json` (avant) et
`sigkill-20261120-153921.json` (après). Les 80 missions ont un rapport final.

### 2.3 « Compétences sans droits automatiques » : liste blanche par mission

- Après le plan, l'orchestrateur écrit `mission_grant` : rôles du plan + relecteur, chacun avec au plus ses droits de
  configuration, restreints par `--droits` s'il y en a ; bases accordées (`--bases`, défaut : celles des rôles). Avant le
  plan, seul le planificateur peut agir.
- Le Guardian applique à **chaque appel** : droits = configuration **courante** ∩ liste blanche (`Guardian.allowed`), bases
  = accès courant du rôle ∩ bases accordées (`kb_allowed`). Un rôle hors du plan n'a aucun droit ; une liste blanche
  n'ajoute jamais un droit ; un droit ajouté à un rôle après la création n'est pas accordé à la mission.
- La « réparation » par le développeur après un refus du relecteur n'a lieu que si `developer` est dans la liste
  (`repair_skipped` sinon) : une mission de recherche n'obtient plus l'écriture par ce biais.
- Les compétences (skills) n'ajoutent que des consignes, jamais un droit (inchangé) ; un outil réclamé par un skill reste
  soumis au Guardian.
- Reprise : liste relue dans le journal ; mission antérieure sans liste → liste calculée depuis son plan (journalisée).

Tests (simulé) : rôles du plan seulement ; `droits=["read"]` → toute écriture refusée ; **réduction de `developer` à
`read` après un SIGKILL simulé → l'écriture de l'étape 2 est refusée à la reprise** ; `net` ajouté après la création →
refusé ; mission de recherche → pas de réparation en écriture ; bases jamais élargies ; ancienne mission.

## 3. Sécurité côté serveur — attaques et résultats (`tests/test_v011_securite.py`)

Toutes contre le code local, sans service extérieur (toute tentative de requête réseau fait échouer le test).

| Famille | Attaques | Résultat |
|---|---|---|
| Chemins | `..`, `a/../../`, chemins absolus, `//etc`, `donnees/../..` sur fs_read / fs_list / fs_grep / fs_write / fs_edit | refus, rien créé ni lu dehors ✔ |
| | encodages : `%2e%2e`, `..%2f`, points pleine chasse, `..\`, U+2024, `~`, `$HOME`, U+200B | noms littéraux dans l'espace, jamais une sortie ✔ |
| | octet nul, `.git/config`, `sous/../.git/HEAD`, nom réservé `.fygo-tmp-*` | refus ou erreur propre ✔ |
| | liens symboliques vers un fichier extérieur, vers l'espace d'une autre mission, en boucle ; écriture et ajout à travers un lien | refus ✔ — **sauf `fs_grep` sur l'espace entier : contenu extérieur rendu** → corrigé |
| | lien dans l'espace : livrable ? aperçu console ? | jamais ✔ |
| MCP | injection dans la description : directe, espaces de largeur nulle, pleine chasse, blancs exotiques | **3 variantes passaient** → corrigé (normalisation NFKC + caractères invisibles) |
| | injection dans le schéma des paramètres (description, valeur par défaut) | **passait** → corrigé |
| | nom imitant un outil interne (`fs_write`, `kb_search`, `mission_propose`, `mcp__…`, `x__y`), nom avec saut de ligne ou texte | **accepté** → corrigé (`name_problem`) |
| | résultat qui contient des instructions (y compris masquées) | bannière « données non fiables » + motifs signalés ✔ |
| | description modifiée après épinglage | bloqué ✔ |
| | résultat déjà obtenu rendu à la reprise après retrait du droit | **rendu** → corrigé |
| Escalade de rôle | plan avec `chat`, `owner`, `reviewer`, `planner`, `../developer` ; outils hors rôle, inconnus, méthodes internes (`_t_fs_write`, `__init__`, `call`) ; argument `role` ou `ws` | refus ✔ |
| Entre utilisateurs | objectif de chat `--resume=…`, `--cancel=…`, `--data=…`, `--report=…` | **`--resume` repris la mission d'un autre compte** → corrigé (« -- ») |
| | mission lancée par un compte non propriétaire | lit désormais au plus les bases de ce compte (`--bases`) |
| Téléchargements | http, ftp, file, hôte non autorisé, suffixe, `@`, `#@`, `\@`, boucle locale, IPv6 locale, métadonnées 169.254, encodé, IDN, port, sans schéma | refus ✔ — **`https://evil\@hôte-autorisé/` partait** → refusé |
| | redirection vers http, autre hôte, `@`, file | refus ✔ |
| | mission sur données locales ; liste blanche sans `net` | refus ✔ |
| | requête de recherche avec chemin local, courriel, clé | refus ✔ |

Chaque défaut corrigé a un test qui échoue sans la correction (vérifié en retirant la correction : 4 échecs chat,
1 lien symbolique, 1 adresse ambiguë, 1 rejeu MCP, 3 MCP description / schéma / nom).

## 4. Résultats des tests

- Nouveaux : `tests/test_v011_missions.py` (24), `tests/test_v011_securite.py` (21), `tests/test_v011_sigkill.py` (4, SIGKILL réel).
- Modifiés : `test_core.TestAgents.test_tool_budget_stops_runaway_agent` (appels identiques désormais arrêtés par la
  détection de boucle ; le quota reste testé avec des appels différents) ; `test_checks` (un rapport sans renvoi a aussi
  des nombres sans source).
- Suite complète `python3 -m unittest discover -s tests -t .` : **680 tests, OK (5 ignorés)**, 341 s (avant : 631).

## 5. Limites

- **Affirmations chiffrées** : un nombre peut coïncider par hasard avec une source ; un `print(45800)` dans py_run
  « blanchit » un nombre (la source est le calcul, pas la donnée) ; seuls les nombres sont contrôlés (pas les noms,
  dates, sens) ; un entier de 0 à 10 sans unité et les années ne le sont pas. Faux positifs possibles (nombre dérivé
  correct mais jamais écrit par un outil) : statut « à vérifier », décision humaine (`--reclassify`), ou
  `[missions] claims_blocking = false`.
- **Délai par étape** : n'interrompt pas un appel au modèle déjà parti ; py_run a son propre délai (20 s).
- **SIGKILL** : essais avec modèle simulé ; une coupure de courant (cache disque) n'est pas simulée — fsync du fichier et
  du dossier limite le risque, sans preuve ici.
- **Liens symboliques** : contrôle au moment de l'appel ; une course entre py_run et un autre outil n'est pas possible
  aujourd'hui (appels séquentiels dans une étape) mais deviendrait un risque avec des étapes d'écriture parallèles.
- **web_fetch** : la résolution DNS de `public_host` et celle de la connexion sont distinctes (rebinding) ; non corrigé.
- **Bases d'une mission lancée depuis la console web** : pas de restriction par compte (la console est réservée aux
  comptes ayant `missions.proposer`).
- Le contrôle des injections MCP reste un filtre de motifs : d'autres formulations passent ; la protection réelle est le
  Guardian (droits, confirmation), pas la détection.

## 6. Non validé / demande l'accord du propriétaire

- **Vrai modèle** : non utilisé. Le routeur :8080 exige la clé `var/llm-api-key`, qu'il m'est interdit de lire ; un cas
  réel (mission courte avec chiffres, sous `flock ~/experiments/.gpu-bench.lock`) demande une configuration d'essai
  autorisée par le propriétaire.
- **Fusion dans main et redémarrage** des services (fygo-ui, adaptateur du chat) : décision du propriétaire. Le correctif
  « -- » du chat est le plus urgent (accès entre comptes).
- **Contrôle « chiffres retrouvés » bloquant par défaut** : peut faire passer « à relire » des missions jusqu'ici
  « terminées » ; à confirmer (`[missions] claims_blocking`).
- **Liste blanche** : la réparation n'a plus lieu pour une mission sans développeur dans son plan (changement de
  comportement) ; `--droits` / `--bases` à exposer dans la console web.
- **Noms MCP** : un serveur dont un outil s'appelle comme un outil interne, ou contient `__`, est désormais bloqué ;
  aucun des serveurs configurés (time, git) n'est concerné.
