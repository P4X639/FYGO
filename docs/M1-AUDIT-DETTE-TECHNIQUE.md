# M1 — Audit de la dette technique de FYGO OS (27/11/2026)

**Nature :** audit **en lecture seule** du dépôt (main `edf510e`) et de la production. Rien n'a été modifié, refactorisé,
supprimé ni installé ; aucun banc, aucun sous-agent. Méthode : analyses statiques déterministes (graphe d'imports par
`ast`, empreintes des corps de fonctions, recherche de chaînes, comparaison des clés de `fygo.toml` avec le code) et
relevés en lecture seule (`systemctl --user show`, `~/backups`). Scripts d'analyse : jetables, hors dépôt.

**Taille :** `fygo/` 84 fichiers, 26 121 lignes ; `chat/` 31 fichiers, 9 282 lignes ; `tests/` 98 fichiers, 19 478 lignes ;
`evals/` 16 365 lignes ; `scripts/` 6 415 lignes. Plus gros modules : `fygo/dataset.py` (2 146), `fygo/intel/observatoire.py`
(1 507), `fygo/agents.py` (1 350), `chat/tools.py` (1 154), `chat/experimental.py` (1 036).

**Ce qui va bien (constaté) :** très peu de code dupliqué à l'identique dans le code de production (une seule paire :
`fygo/docspace.py:36` et `scripts/fygo-snapshot.py:34`) ; 82 des 85 clés de `fygo.toml` sont lues par le code ; aucun chemin
personnel, sujet ntfy ou nom de modèle codé en dur dans `fygo/` et `chat/`, hors commentaires.

## Synthèse hiérarchisée

| # | Constat | Criticité | Effort | Quand |
|---|---|---|---|---|
| M1-R1 | Deux implémentations de l'assistant ; la production n'utilise pas celle que testent la plupart des tests | **critique** | 1 à 1,5 j | **avant V1.0** |
| M1-R2 | Comportement de production défini par des variables d'environnement hors dépôt | **élevée** | 0,5 à 1 j | **avant V1.0** |
| M1-R3 | Le script de notation des évaluations lit par défaut la base de production | **élevée** | 1 h | **avant V1.0** (avant le jeu 14) |
| M1-R4 | Test d'une fonction active en production qui s'ignore ou n'affirme rien | **élevée** | 0,5 j | **avant V1.0** |
| M1-R5 | Sauvegarde quotidienne partielle, fichiers lisibles par tous, fichiers WAL orphelins | moyenne | 0,5 j | **avant V1.0** (critère C7) |
| M1-R6 | Outils d'exploitation en service non versionnés ni sauvegardés | moyenne | 1 h | **avant V1.0** (RC1) |
| M1-R7 | Documentation de reprise trompeuse en tête | moyenne | 2 h | **avant V1.0** (alpha) |
| M1-R8 | Chemins parallèles pour les données et les livrables | moyenne | décision, puis 1 j | décision avant V1.0 (D3), nettoyage après |
| M1-R9 | Ports codés en dur dans 8 à 9 fichiers chacun | moyenne | 0,5 j | partiel avant V1.0 (fichiers touchés par V0.28) |
| M1-R10 | Six cycles d'imports, masqués par des imports différés | moyenne | 1 à 2 j | après V1.0 |
| M1-R11 | Scripts de validation et module orphelin dans le paquet de production `chat/` | faible | 0,5 j | après V1.0 |
| M1-R12 | Exceptions larges sur le parcours de production | faible | 0,5 j | avec M1-R1, sinon après V1.0 |

**Effort avant V1.0 :** environ 3,5 à 4,5 jours, soit 1,5 à 2 missions. M1-R1 à M1-R4 conditionnent la validité des mesures de la
beta (jeu 14, outils de données) : **les faire avant ces mesures**.

## Constats détaillés

### M1-R1 — Deux implémentations de l'assistant ; la production n'utilise pas celle que testent la plupart des tests (critique)

- **Fichiers :** `chat/adapter.py:144-146` (choix par `FYGO_CHAT_EXPERIMENTAL`), `chat/adapter.py:428-430` ;
  `chat/experimental.py:517` (`class AssistantExp(Assistant)`) et `:761` (`answer` réécrit en entier, ~210 lignes) ;
  `chat/assistant.py` (862 lignes, `answer` de base).
- **Preuves :**
  - la production a `FYGO_CHAT_EXPERIMENTAL=1` (`systemctl --user show fygo-chat-adapter`), donc rc5 passe par
    `AssistantExp.answer` ;
  - 11 fichiers de tests héritent d'`AssistantCase` (parcours de base) ; 2 seulement activent l'expérimental
    (`tests/test_chat_experimental.py`, `tests/test_v024_outils_rc5.py`) ;
  - les commentaires contredisent la production : « instance d'essai seulement » (`chat/adapter.py:144`), « désactivés par
    défaut » (`:503`), « garantie production inchangée (sans FYGO_CHAT_EXPERIMENTAL, rien ne change) »
    (`tests/test_chat_experimental.py:8`).
- **Lien avec le protocole :** c'est la cause commune des erreurs **E1** (forçage du modèle ajouté au mauvais parcours)
  et **E6** (livrables validés sur `assistant.py` alors que rc5 ne transmettait pas les résultats d'outils).
- **Conséquences :** une fonction peut être verte en test et absente ou différente en production ; tout nouveau
  développement doit être fait deux fois, ou il diverge.
- **Recommandation (avant V1.0) :** faire du parcours rc5 le parcours par défaut et nommé (configuration versionnée, voir
  M1-R2) ; `AssistantCase` exerce la configuration de production ; le parcours de base est soit retiré après la V1.0, soit
  conservé comme repli **explicitement nommé et testé**. Corriger les trois commentaires.

### M1-R2 — Comportement de production défini par des variables d'environnement hors dépôt (élevée)

- **Preuves :** l'unité `fygo-chat-adapter` porte 10 variables (`FYGO_CHAT_EXPERIMENTAL`, `FYGO_CITE_LABELS`,
  `FYGO_CHAT_FINAL_RETRY`, `FAST_REVISE`, `BASE_HINT`, `RECHECK_V2`, `FAST_CONCLUDE`, `DEADLINE`, `DOCS`, `WEB`), dans
  `~/.config/systemd/user`, hors Git. Le code lit **34 variables `FYGO_CHAT_*`** (44 `FYGO_*` au total) en plus de la
  section `[chat]` de `fygo.toml`. Chaque variable n'est citée que par 1 ou 2 fichiers de tests ; aucun test ne charge la
  combinaison de production.
- **Conséquences :** deux sources de configuration ; espace de combinaisons non testé ; la fiche d'identité du protocole
  (§ 2, point 2) dépend d'un relevé manuel ; un essai qui oublie une variable mesure autre chose que la production.
- **Recommandation (avant V1.0, avec M1-R1) :** un profil versionné (par exemple `[chat.assistant] profil = "rc5"` et ses
  options dans `fygo.toml`) ; les variables restent seulement pour les essais ; un test « profil de production » qui charge
  ce profil ; `release-check` signale toute variable `FYGO_CHAT_*` de l'unité absente du profil.

### M1-R3 — Le script de notation lit par défaut la base de production (élevée)

- **Fichier :** `evals/fiab2_score.py:38` :
  `DB = os.environ.get("FYGO_EVAL_DB", "/home/compte-dev/workspace/fygo-os/var/fygo.db")`. `evals/v012_score.py` l'importe
  (`:25`).
- **Lien avec le protocole :** c'est la cause de **E2** (30,5/40 au lieu de 35,33) ; le protocole l'interdit, le code le
  permet toujours, en silence. Chemin personnel codé en dur.
- **Recommandation (avant le jeu 14) :** exiger `FYGO_EVAL_DB`, refuser la base de production, écrire l'empreinte de la
  base lue dans le résultat.

### M1-R4 — Test d'une fonction active en production qui s'ignore ou n'affirme rien (élevée)

- **Fichier :** `tests/test_chat_experimental.py:87-97` (`test_signal_points_to_the_base_that_has_the_term`) : deux
  `skipTest` selon le contenu de la base de test, puis `if s:` avant la seule assertion. C'est le test « 1 ignoré » de la
  suite complète de la fusion V0.23 (HANDOVER) ; il porte sur l'indice de base, **actif en production**
  (`FYGO_CHAT_BASE_HINT=1`).
- **Plus largement :** 18 `skip` dans `tests/`, dont 5 qui dépendent de l'environnement (bwrap, venv, convertisseurs) et
  passent inaperçus dans le bac à sable.
- **Conséquences :** « suite verte » sans que la fonction ait été vérifiée (**E3**).
- **Recommandation (avant V1.0) :** jeu de données de test déterministe pour ce test ; assertion inconditionnelle ;
  `release-check` publie le nombre et la liste des tests ignorés, et échoue si un test marqué « production » est ignoré.

### M1-R5 — Sauvegarde quotidienne partielle, fichiers lisibles par tous, WAL orphelins (moyenne)

- **Fichiers :** `fygo/__main__.py:626-637` (`fygo backup`, minuteur quotidien) ; `scripts/fygo-snapshot.py` (sauvegarde
  complète, **manuelle**).
- **Preuves :**
  - la sauvegarde automatique ne copie que `fygo.db` et `fygo.toml`, plus la base d'Open WebUI (`chat.backup`). Elle ne
    copie ni `var/` (secrets locaux, espaces), ni le code, ni les unités. La restauration éprouvée (8/8 tables, 26/11) est
    celle de la sauvegarde complète, faite seulement pendant les missions (26 dossiers, 3,5 Gio) ;
  - les bases sauvegardées sont en `0644` et le dossier `~/backups` en `0755`, alors que la sauvegarde complète est en
    700 / 600. Atténuation : le dossier personnel est en 700 ;
  - la rotation supprime `.db` et `.toml` mais pas `-wal` et `-shm` : au moins 10 fichiers orphelins depuis le 16/11. Les
    fichiers `-shm` récents montrent que des sauvegardes sont rouvertes en écriture.
- **Recommandation (avant V1.0, critère C7) :** une sauvegarde complète automatique, hebdomadaire au moins ; droits en
  600 ; rotation des `-wal` et `-shm` ; fermeture explicite de la connexion ; sauvegarde ouverte en lecture seule lors des
  contrôles.

### M1-R6 — Outils d'exploitation en service non versionnés ni sauvegardés (moyenne)

- **Preuves :** `~/.local/bin/fygo-boite` (433 lignes, en service), `~/.local/bin/claude-ntfy` (134 lignes) et les hooks de
  `~/.claude/settings.json` sont absents de `git ls-files`. Le prototype `~/experiments/v026-boite/boite.py` (237 lignes) a
  divergé. Le sujet ntfy est codé en dur dans les deux outils. `fygo-snapshot` ne couvre pas `~/.local/bin`.
- **Recommandation (RC1) :** copie de référence dans le dépôt (`outils/`), avec installation documentée ; inclusion dans la
  sauvegarde complète ; sujet ntfy dans un seul fichier de configuration.

### M1-R7 — Documentation de reprise trompeuse en tête (moyenne)

- **Preuves :** `HANDOVER.md` fait 1 282 lignes. Sa première ligne annonce « Dernière mise à jour : 2026-11-21 (V0.12) »,
  alors que l'état réel est à la fin du fichier (sections ajoutées chronologiquement depuis la V0.13). `docs/NEXT_STEPS.md`
  numérote ses entrées par des préfixes « 0000… » pour les faire passer en tête. `CLAUDE.md` impose de reprendre depuis
  HANDOVER.
- **Conséquences :** une reprise à froid lit d'abord un état périmé de 6 jours.
- **Recommandation (alpha) :** HANDOVER réduit à un état courant d'environ 150 lignes, l'historique passant dans
  `docs/HISTORIQUE-HANDOVER.md` ; NEXT_STEPS renuméroté.

### M1-R8 — Chemins parallèles pour les données et les livrables (moyenne)

- **Preuves :**
  - données : `fygo/dataanalyse.py` + `fygo/dataset.py` (2 742 lignes) derrière les outils `data_*` de `chat/tools.py`, et le
    planificateur `chat/dataplan.py` (969 lignes), tous **désactivés** en production (`[chat] outils_donnees` absent) ;
  - livrables : la voie V0.24 (`chat/livrables.py:564` `document_tableaux` et `produire_fichier`, liés aux outils de données)
    est **inerte** en production ; la voie V0.25 `chat/livrables_chat.py` est active et réutilise le stockage et les liens de
    `chat/livrables.py`.
- **Conséquences :** environ 4 000 lignes maintenues sans usage en production ; la dernière tentative D3 risque de
  « réparer » un chemin pendant que l'utilisateur en emprunte un autre.
- **Recommandation :** D3 doit désigner **un** chemin d'analyse (planificateur par règles, outils, ou calculs déclarés comme
  dans les livrables) avant toute mesure ; retrait des perdants après la V1.0.

### M1-R9 — Ports codés en dur (moyenne)

- **Preuves :** `8090` dans 9 fichiers (`fygo/web.py`, `fygo/dashboard.py`, `fygo/apropos.py`, `fygo/release.py`…) ;
  `8091` dans 9 (`chat/adapter.py`, `chat/experimental.py`, scripts de validation) ; `8092` dans 8 (`fygo/discover.py`,
  `fygo/intel/web.py`, `chat/experimental.py`…) ; `8080` dans 9 ; bandeau d'Open WebUI réécrit par `sed` dans
  `scripts/openwebui.sh:74-77`.
- **Conséquences :** une instance d'essai sur un autre port peut pointer vers la production (liens du bandeau, renvois).
- **Recommandation :** avant V1.0, centraliser les fichiers touchés par V0.28 (portail, bandeau, renvois) ; après, le reste.

### M1-R10 — Six cycles d'imports (moyenne)

- **Preuves (graphe `ast`) :**
  - `chat` : `adapter`, `assistant`, `documents`, `experimental`, `livrables`, `livrables_chat`, `tools`, `websearch`, soit 8
    modules en un seul cycle ;
  - `fygo` : `advisory`, `agents`, `brain`, `dashboard`, `route` ; `dataanalyse`, `datalivrable`, `dataset`, `docspace` ;
    `creative`, `resources`, `ressim` ; `checks`, `preuves` ; `intel.observatoire`, `intel.obs_analyse`.
  - Ces cycles tiennent grâce aux imports différés : 64 dans `fygo/web.py`, 42 dans `fygo/__main__.py`, 33 dans
    `chat/tools.py`, 27 dans `chat/adapter.py`.
- **Conséquences :** erreurs d'ordre d'import à la première utilisation, et non au démarrage ; couplage fort, qui rend M1-R1
  plus coûteux.
- **Recommandation :** après la V1.0, sauf le cycle `chat`, à desserrer au passage de M1-R1.

### M1-R11 — Scripts de validation et module orphelin dans `chat/` (faible)

- **Preuves :**
  - modules sans importeur dans le code de production : `chat/validate*.py` (6 fichiers, environ 870 lignes),
    `chat/eval_*.py`, `chat/screenshots.py`, lancés à la main ;
  - `fygo/kbswap.py` (176 lignes) n'est cité que dans la documentation ;
  - `chat/validate_resilience.py` n'est cité par aucun code ;
  - les points d'entrée réels ont été vérifiés dans les unités systemd : `chat.backup`, `fygo.garder_chaud` et
    `fygo.reseau` y figurent et ne sont pas orphelins ;
  - `chat/ocr_rapid.py` est appelé par chemin depuis `chat/documents.py`.
- **Recommandation (après V1.0) :** déplacer les scripts de validation vers `evals/` ou `scripts/`, puis décider du sort de
  `kbswap`.

### M1-R12 — Exceptions larges sur le parcours de production (faible)

- **Preuves :** 139 `except Exception` ou `except:` dans `fygo/` et `chat/`, dont 16 silencieux (`pass` ou `continue`). Les plus
  concentrés sont `chat/experimental.py` (12) et `chat/assistant.py` (11). Les silencieux de `fygo/compute.py:131, 283, 291,
  297` sont des sondes matérielles : une valeur manquante y donne « inconnu », ce qui est acceptable et ne demande aucune
  action.
- **Recommandation :** au passage de M1-R1, vérifier que chaque exception large de `experimental.py` laisse un évènement ;
  sinon après la V1.0.

## Hors recommandations (constaté, aucune action)

- `~/experiments` contient plusieurs dizaines de clones de travail. C'est sans risque pour la production ; ils sont à
  archiver après la V1.0.
- Le sujet ntfy est public. Les messages restent génériques, ce qui a déjà été vérifié en V0.26.

## Effet sur la feuille de route V1.0

Mission corrective **M1-C** (nomenclature du propriétaire, 27/11), d'environ 1,5 jour, regroupant M1-R1 à M1-R4 et M1-R7, validée dans son principe et non lancée. Elle se place **avant
les mesures de la beta** (jeu 14, outils de données), car elle conditionne leur validité. Elle peut suivre V0.28 ou la
précéder ; M1-R7 peut entrer dans V0.28. M1-R5 et M1-R6 sont traités **au plus tard avant la validation RC1**, M1-R9 en partie pendant V0.28. Tout le reste attend après la V1.0.

## Nomenclature des missions complémentaires (propriétaire, 27/11)

| Mission | Objet | État au 27/11 |
|---|---|---|
| M1 | audit de la dette technique | **fait** (`docs/M1-AUDIT-DETTE-TECHNIQUE.md`) |
| **M1-C** | correction de la dette bloquante issue de M1 (M1-R1 à M1-R4 et M1-R7) | **validée dans son principe, non lancée** |
| M2 | audit des performances et des ressources | **fait** (`docs/M2-AUDIT-PERFORMANCES-RESSOURCES.md`) |
| M3 | FYGO au service de son propre développement, délégation aux LLM locaux | **étude faite** (`docs/M3-DELEGATION-LLM-LOCAUX.md`), réalisation après V1.0 |
| M4 | exploitation de la veille technologique | **fait** (`docs/M4-EXPLOITATION-VEILLE-TECHNOLOGIQUE.md`) ; M4-C possible en V1.1, non lancée |
| M5 | portabilité matérielle et logicielle | **fait** (`docs/M5-PORTABILITE-MATERIELLE-LOGICIELLE.md`) ; M5-C non nécessaire avant V1.0, non lancée |
| M6 | expérience utilisateur | **fait** (`docs/M6-EXPERIENCE-UTILISATEUR.md`) ; points V1.0 intégrés à V0.28 et J5 ; M6-C éventuelle en V1.1, non lancée |
| M7 | résilience des développements | **fait** (`docs/M7-RESILIENCE-DEVELOPPEMENTS.md`) ; points V1.0 rattachés à la préparation de RC1 ou à M8 ; M7-C non nécessaire, non lancée |
| M8 | documentation professionnelle | **fait** (`docs/M8-DOCUMENTATION-PROFESSIONNELLE.md`) ; synthèse et registre unique : `docs/SYNTHESE-AUDITS-M1-M8.md` ; **phase d'audits M1–M8 terminée** |

**Règle :** une mission corrective issue d'un audit prend le suffixe **-C** (M1-C, M2-C…), sans renuméroter les missions
existantes.

**Exigences de M1-C (propriétaire) :**
- tester d'abord le **véritable parcours de production** ;
- configuration de production **traçable et reproductible**, versionnée **sans secret** ;
- aucun script d'évaluation ne lit **implicitement** une base de production ;
- plus aucun test faussement positif ni ignoré en silence ;
- documentation de reprise actualisée ;
- aucun ancien parcours supprimé **sans démonstration de son inutilité** ;
- aucun critère de réussite modifié pour faciliter la validation.

**Planification :** M1-C se place **avant les mesures de la V1.0-beta** (jeu 14, outils de données). M1-R5 (sauvegardes) et
M1-R6 (outils d'exploitation versionnés) sont traités **au plus tard avant la validation RC1**. M1-R8 à M1-R12 : après la V1.0
(M1-R9 en partie pendant V0.28).

> **Erratum (M5-R8, 27/11) :** M1-R2 — les 3 drop-ins de l'adaptateur sont versionnés dans `deploy/dropins/` et identiques à la
> production ; ce qui manque : les 2 drop-ins de `fygo-chat` et tout contrôle de dérive entre `deploy/` et la production. La
> recommandation (profil versionné et testé) reste valable.
