# M7 — Résilience et pérennité des développements de FYGO OS (27/11/2026)

**Nature :** audit **en lecture seule**.
- Aucune modification de code, de configuration, de production, du bac à sable ni des permissions.
- Aucune installation, aucun redémarrage, aucune interruption provoquée.
- Aucun dépôt distant créé, aucune donnée transmise. Aucun sous-agent.

**Nature des constats :**
- **R** : relevé réel le 27/11 (fichiers, Git, systemd, journal de la boîte) ;
- **E** : essai réel antérieur (V0.26) ;
- **S** : simulé ;
- **T** : théorique ou estimé ;
- **NT** : non testé.

Estimation des jetons : environ 3,5 caractères par jeton pour du français (**T**).

## 1. Cartographie des dépendances aux agents de développement

**Production : aucune dépendance à Claude ni à un fournisseur d'IA (R).**
- Inférence locale (llama.cpp), budget distant nul.
- `anthropic` et `claude` n'apparaissent dans `fygo/` que comme **sujets de veille** (`fygo/intel/observatoire.py`).
- Une interruption de Claude Code n'arrête pas FYGO.

**Développement :**

| Élément | Rôle | Propre à Claude Code ? | Versionné ? |
|---|---|---|---|
| `AGENTS.md` (35 lignes) | règles communes à tous les agents | non | oui ; **obsolète** (M7-R4) |
| `CLAUDE.md` (181 lignes, 12,7 Ko) | directives du propriétaire V1.1 à V1.4, pratiques du bac à sable | nom et chargement automatique : oui ; contenu : non | oui |
| Mémoire Claude (5 règles, 7,6 Ko) | budget, `pgrep -f` interdit, essais isolés, boîte, nomenclature -C | **oui** | **non** (M7-R4, M7-R5) |
| Crochets (`~/.claude/settings.json` : 12 crochets sur 8 évènements, 9 interdictions) | injection de la boîte, ntfy | **oui** | **non** (M7-R5) |
| `fygo-boite` (433 lignes), `claude-ntfy` | boîte d'instructions, notifications | outil en ligne de commande **utilisable par tout agent ou humain** ; seule l'injection automatique est propre à Claude Code | **non**, dans `~/.local/bin` (M1-R6) |
| Bac à sable, mode automatique, autorisations | sécurité des commandes | oui | — |
| Git, tests (`unittest`), `release-check`, `health-check`, `scripts/essai.py`, `fygo-snapshot`, protocole expérimental | développement, validation, sauvegarde | **non** | oui |

**Autres intervenants (T, sauf mention) :**
- **Codex :** lit `AGENTS.md` nativement. Il recevrait aujourd'hui des règles obsolètes et sans les procédures récentes.
- **Gemini CLI :** lit `GEMINI.md` ; on peut le régler pour lire `AGENTS.md`.
- **Autre agent :** idem, s'il sait lire un fichier de règles.
- **LLM local (M3) :** il ne pilote pas un développement de façon autonome. Usage réaliste : délégation de sous-tâches
  bornées (étapes 0 à 3 de M3), non activée.
- **Développeur humain :** possible avec le README, `AGENTS.md`, les tests et les commandes du `CLAUDE.md`. Il lui manque un
  **état courant condensé** (M7-R1).

**Stratégie indépendante du fournisseur :**
1. Les règles et procédures vont dans `AGENTS.md`, neutre. Les fichiers propres à un outil (`CLAUDE.md`, éventuellement
   `GEMINI.md`) n'ajoutent que ce qui le concerne : bac à sable, crochets. Pas de copie du contenu.
2. Toute connaissance nécessaire à la reprise est **versionnée** : ni la mémoire d'un outil ni le contexte d'une
   conversation ne doivent être la seule source.
3. Les mécanismes d'exploitation restent des **commandes ordinaires** (boîte, ntfy, sauvegarde), appelables à la main.
   Les crochets ne sont qu'un confort.
4. La vérification reste exécutable sans agent : tests, `release-check`, `health-check`, 32 parcours.

## 2. Matrice de résilience par scénario

| Scénario | Mécanismes | Statut | Risque résiduel |
|---|---|---|---|
| Compaction du contexte | résumé automatique ; crochet `SessionStart` de la boîte ; documents de reprise | boîte : **E partiel** (V3, 2 essais) ; reprise documentaire : vécue plusieurs fois | le résumé peut transmettre une information fausse (constaté : la numérotation des missions, corrigée par le propriétaire) ; relecture de HANDOVER coûteuse (M7-R1) |
| Fermeture de Claude Code | `claude --continue` ; boîte (`SessionStart`) | **E** (V2, V4 partiel) | faible |
| Épuisement du quota | boîte : instructions conservées ; ntfy `StopFailure` | **NT** (V5 à valider ; aucun épuisement provoqué) | mission à mi-parcours sans état machine (M7-R9) |
| Changement de modèle | documents versionnés | **T** | règles en mémoire Claude perdues pour un autre outil (M7-R4) |
| Changement de fournisseur ou d'outil | `AGENTS.md`, Git | **T** | `AGENTS.md` obsolète ; crochets et mémoire non transposables (M7-R4, M7-R5) |
| Interruption brutale (SIGKILL) | missions FYGO : reprise après SIGKILL **E** (19/11) ; Git : commits fréquents (672) | développement : **NT** | modifications non commitées dans l'arbre **servi par la production** (M7-R6) |
| Redémarrage de la machine | services `enable`, garder chaud, minuteurs ; reprise du 25/11 documentée | **E** (24 et 25/11) ; réinjection de la boîte après redémarrage : **NT** (V4) | faible |
| Mission partiellement exécutée | boîte (`etape`, `reprendre`, `reconcilier`) ; missions FYGO idempotentes | boîte : **E** (même session) / **S** (deux sessions, V6) | bail de 10 min (M7-R8) ; pas de « mission courante » lisible (M7-R9) |
| Erreur de développement | candidates sur branches et clones (`~/experiments`, 77 clones), étiquettes `prod-avant-*`, sauvegardes complètes vérifiées, retour arrière par palier | **E** (fusions V0.10 à V0.25) | `ROLLBACK.md` non tenu depuis le 19/11 (M7-R2) |
| Panne du disque | sauvegardes `~/backups` (3,5 Gio, 26 sauvegardes complètes, `repo.bundle`) | **R** : **même partition que le dépôt** (`nvme1n1p2`) | **perte totale du code, de l'historique et des données** (M7-R7) |

## 3. Qualité des mécanismes de reprise

**Points forts.**
- **Git :** 672 commits, dont 347 depuis le 20/11 ; messages explicites (133 caractères en médiane) ; 51 étiquettes
  (`*-rc*`, `prod-avant-*`, versions).
- **Sauvegardes complètes :** vérifiées par `--verify`, avec l'API SQLite.
- **Validation sans agent :** `release-check` et `health-check`.
- **Protocole expérimental :** écrit, 41 lignes.
- **Décisions :** ADR numérotées (`docs/DECISIONS.md`).
- **Boîte d'instructions :** journal en ajout seul.
- **Sécurité :** aucun secret détecté dans les fichiers versionnés (balayage par motif, R). Seule correspondance :
  `BYPASS_…` dans `evals/v021_essai_owui.env`, qui ne contient aucun secret.

**Défauts (détail au § 6).**
- **HANDOVER.md** (M7-R1) : 1 421 lignes, 101 Ko, environ 29 000 jetons (**T**), 52 sections. L'ordre est mêlé :
  - en tête, 21/11 puis antérieur ;
  - à partir de la ligne 537, ordre chronologique jusqu'au 27/11.

  En-têtes contradictoires :
  - « Dernière mise à jour : 2026-11-21 » et « 2026-11-19 » (lignes 1 et 3) ;
  - « État en une minute » décrit FYGO **0.5.0 avec 3 services** (il y a 23 unités) ;
  - « Prochaine mission : V0.13 (non commencée) » ;
  - « En attente du propriétaire » (158 lignes) date du 19/11 ;
  - « Machine » indique le noyau 7.0.0-43 (44 en service).

  Un nouvel intervenant qui lit le début se trompe d'état.
- **NEXT_STEPS.md** (M7-R3) :
  - la section « Propriétaire » est périmée : palier 5 « à activer », alors que rc5 est en production ; téléchargement
    de b12532 ;
  - une entrée est numérotée « 0000000000000000000000000. ».
- **Documents de traçabilité exigés par `CLAUDE.md` et abandonnés** (M7-R2) : dernières modifications dans Git.

  | Document | Dernière modification |
  |---|---|
  | `INSTALLATIONS` | 17/11 |
  | `ROADMAP` | 17/11 |
  | `ROLLBACK` | 19/11 |
  | `SECURITY` | 19/11 |
  | `BENCHMARKS` | 19/11 |
  | `SYSTEM_CHANGES` | 19/11 |
  | `ACTIVITY_LOG` | 19/11 |
  | `PROGRESS` | 19/11 |

  Depuis, 9 fusions et plusieurs installations (OCR, image ROCm) ont eu lieu. La règle n'est plus suivie, sans avoir été
  abrogée.
- **Registres** dispersés :
  - celui des missions est en fin de `docs/M1-AUDIT-DETTE-TECHNIQUE.md` ;
  - celui des corrections est au § 8 ter de `docs/V027-CONVERGENCE-V1.0.md`.

  On ne les trouve pas sans le savoir.

## 4. Transmission des connaissances

| Un nouvel intervenant trouve-t-il… | Où | Verdict |
|---|---|---|
| La finalité | README, `CLAUDE.md` | oui |
| L'architecture | README, `docs/` (165 fichiers, 14 Mo), tableau de bord | oui, mais dispersée |
| L'état réel de la production | `health-check`, `release-check`, fin de HANDOVER | **oui par les commandes ; non par les documents** (début de HANDOVER périmé) |
| Fonctions actives et désactivées | `fygo.toml`, drop-ins, portail (badges) | oui (réel) ; dans HANDOVER, listes successives contradictoires |
| Décisions du propriétaire | `DECISIONS.md` (ADR-079), `CLAUDE.md` | oui |
| Missions terminées et en attente | registre en fin du rapport M1 | difficile à trouver |
| Anomalies connues | M1-R à M6-R, § 8 ter de V027 | oui, dispersées |
| Développer et valider | `CLAUDE.md`, `PROTOCOLE-EXPERIMENTAL.md` | oui |
| Déployer et revenir en arrière | documents `V0xx-DEPLOYMENT`, étiquettes ; `ROLLBACK.md` périmé | partiel |
| Restrictions de sécurité | `CLAUDE.md`, `AGENTS.md` | oui |
| Prochaine action autorisée | NEXT_STEPS, entrée « 0000… » | oui, au milieu d'éléments périmés |

**Dépendances à la mémoire conversationnelle ou propre à Claude :**
- le protocole de la boîte côté agent (accepter, etape, terminer, jamais réexécuter) ;
- le budget des missions (300 appels au plus, 2 sous-agents au plus) ;
- l'interdiction de `pgrep -f` ;
- les essais isolés par `scripts/essai.py` ;
- le rythme de ntfy (`mission debut` / `fin`).

Ces règles sont en mémoire Claude ; certaines n'apparaissent que dans d'anciens rapports de nuit.

## 5. Interruptions, missions, double exécution

- **Double acceptation : empêchée (E).** `fygo-boite accepter` refuse une deuxième acceptation.
- **Double exécution : empêchée seulement par convention.**
  - Le bail (`BAIL_S = 600`) protège les **écritures dans le journal** (`etape`, `terminer`), pas les processus.
  - Si une opération dure plus de 10 minutes sans `etape` (évaluation, banc, téléchargement), une autre session peut
    `reprendre` et relancer pendant que la première tourne encore.
  - Aucun contrôle des processus encore vivants n'est fait (**T**, M7-R8).
  - Un seul long appel d'outil ne déclenche aucun crochet entre-temps : `PostToolBatch` ne peut donc pas renouveler le bail.
- **Mission en cours :**
  - `claude-ntfy` connaît une mission ouverte (identifiant), sans son objectif ni ses critères ;
  - l'objectif est dans la conversation ; les étapes dans la conversation et les commits.

  Après un épuisement du quota, un autre outil devrait reconstituer la mission depuis la transcription (M7-R9).
- **Modifications non commitées :** `git status` suffit, mais **la production est servie depuis le même arbre de travail**
  (`WorkingDirectory=~/workspace/fygo-os`, R). Une modification en cours sur `main` est prise :
  - au prochain redémarrage ;
  - ou immédiatement par les minuteurs qui lancent `python3 -m fygo …` (sauvegarde de 3 h 30, veille, observatoire).

  La protection repose sur une discipline (développement dans des clones), respectée jusqu'ici (M7-R6).
- **Processus résiduels :** un cas réel (PID 429947, M2), trouvé seulement par un audit. Il n'existe pas de contrôle
  systématique à la reprise.
- **Retour à un état stable :** étiquettes `prod-avant-*`, sauvegardes complètes vérifiées, retour arrière par composant
  dans chaque document de déploiement. C'est efficace (**E**), mais pas centralisé (M7-R2).

## 6. Corrections hiérarchisées (M7-Rn)

| Réf. | Constat | Criticité | Effort | Placement |
|---|---|---|---|---|
| **M7-R7** | **Aucune copie hors de la machine** : dépôt, `repo.bundle` et sauvegardes sur la même partition (R). `AGENTS.md` interdit tout dépôt distant | **élevée** (probabilité faible, perte totale) | 15 min par copie | **décision du propriétaire avant RC1** : copie hors ligne chiffrée sur un support externe, faite par le propriétaire (`repo.bundle`, `fygo.db`, `webui.db`, `var/`, soit moins de 1 Gio sans les modèles), ou dépôt distant privé, qui exige de lever la règle d'`AGENTS.md`. Rien n'a été créé |
| **M7-R1** | HANDOVER.md trop long, mêlé et contradictoire en tête | **élevée** pour toute reprise | 0,5 j | **avant RC1** (ou M8) : un **`ETAT.md` court réécrit à chaque fin de mission**, l'historique déplacé tel quel vers `docs/archives/`, **sans rien supprimer** |
| **M7-R2** | Documents de traçabilité de `CLAUDE.md` abandonnés depuis le 17-19/11 ; `ROLLBACK.md` et `INSTALLATIONS.md` périmés | **élevée** pour `ROLLBACK` et `INSTALLATIONS` (restauration, critère C7) ; faible pour les autres | 0,5 j | **avant RC1** : mettre à jour `ROLLBACK` et `INSTALLATIONS`. Pour les autres (`ACTIVITY_LOG`, `PROGRESS`, `SYSTEM_CHANGES`…), **le propriétaire décide** de les reprendre ou de les déclarer remplacés par Git, `ETAT.md` et les rapports. La règle de `CLAUDE.md` est la sienne |
| **M7-R6** | Production servie depuis l'arbre de développement | moyenne (aucun incident) | 0,5 h pour le contrôle ; 0,5 j pour la séparation | V1.0 : `health-check` signale un arbre modifié ou une tête différente de l'étiquette déployée ; V1.1 : production servie depuis un clone propre de l'étiquette déployée |
| **M7-R5** | Outils et configuration hors dépôt : `fygo-boite`, `claude-ntfy`, les crochets, la mémoire Claude ; absents de la sauvegarde complète | moyenne | 1 h | **avant RC1, avec M1-R6** : copies versionnées dans `outils/dev/` (sans secrets) et procédure d'installation |
| **M7-R4** | `AGENTS.md` obsolète (« environ 1 900 lignes » contre environ 35 400 pour `fygo/` et `chat/`) ; règles de développement récentes seulement dans `CLAUDE.md` et la mémoire Claude | moyenne pour l'indépendance du fournisseur | 1 h | V1.0 (avec M7-R1, ou M8) : `AGENTS.md` neutre avec toutes les procédures ; `CLAUDE.md` n'y renvoie que pour le propre à Claude (directives du propriétaire inchangées) |
| **M7-R3** | NEXT_STEPS : section « Propriétaire » périmée, numérotation « 0000… » | moyenne | 0,5 h | avec M7-R1 |
| **M7-R8** | Bail de 10 min : pas d'empêchement effectif de la double exécution, pas de contrôle des processus | moyenne | 0,5 j | V1.1 : `reprendre` refusé tant qu'un verrou d'exécution (`flock` tenu par la session pendant une longue opération, comme le verrou GPU) est actif ; consigne : `etape` avant toute opération de plus de 5 min. V5 et V6 réels à faire à la prochaine occasion naturelle |
| **M7-R9** | Pas de « mission courante » lisible par une machine (objectif, critères, étapes, commit de départ) | moyenne | 0,5 j | V1.1 : **réutiliser la boîte**. Chaque mission du propriétaire devient une instruction (texte = objectif et critères), et les étapes passent par `etape`. Aucun nouveau mécanisme |
| **M7-R10** | Interdictions limitées à `sudo`, `su`, `mount`, `git push`… ; rien contre `git reset --hard`, `git tag -d`, `git branch -D`, `rm -r` ; aucun crochet Git de détection de secrets | faible à moyenne | 1 h | V1.1 : crochet `pre-commit` de détection de secrets (dans le dépôt) ; **proposition** au propriétaire d'interdictions supplémentaires. Les règles d'autorisation ne sont pas modifiées par l'agent |
| **M7-R11** | 23 branches, 51 étiquettes, sans liste des points de restauration | faible | 0,5 h | V1.1 : table des étiquettes de restauration dans `ROLLBACK.md` |
| **M7-R12** | Contexte de démarrage : `CLAUDE.md` et la mémoire chargés automatiquement (20 Ko, environ 6 000 jetons, **T**) ; « lis HANDOVER » ajoute environ 29 000 jetons ; l'ensemble des documents de reprise fait 285 Ko | moyenne (quota) | réglé par M7-R1 et M7-R4 | — |

**Blocages supplémentaires de la V1.0 :**
- **M7-R7**, une décision du propriétaire ;
- **M7-R1 et M7-R2** pour `ROLLBACK` et `INSTALLATIONS`, rattachés à C7 (restauration documentée) ;
- **M7-R5**, déjà prévu avec M1-R6 ;
- le contrôle de M7-R6.

Environ 1,5 jour, documentation et exploitation seulement ; aucun élargissement fonctionnel.

## 7. Organisation documentaire proposée et chargement progressif

| Niveau | Contenu | Fichier | Taille visée | Chargement |
|---|---|---|---|---|
| N0 — règles permanentes | règles de tous les agents ; directives du propriétaire | `AGENTS.md` (neutre) + `CLAUDE.md` (directives et propre à Claude) | moins de 8 Ko au total | automatique |
| N1 — état courant | version en production, fonctions actives et désactivées, mission en cours, en attente du propriétaire, prochaine action autorisée, pièges actifs | **`ETAT.md`** (remplace la tête de HANDOVER ; **réécrit**, jamais allongé) | 150 lignes au plus (environ 3 000 jetons) | toujours lu |
| N2 — registres | missions, corrections (M1-R… M7-R…), étiquettes de restauration | `docs/REGISTRES.md` (déplacé depuis M1 et V027) | 200 lignes au plus | à la demande |
| N2 — décisions | ADR | `docs/DECISIONS.md` avec un index en tête | — | par numéro |
| N3 — technique | rapports de mission, documents de déploiement, guides | `docs/` | — | à la demande |
| N4 — archives | anciennes sections de HANDOVER, rapports de nuit, journaux | `docs/archives/` | — | jamais par défaut |

`HANDOVER.md` deviendrait un renvoi d'une ligne vers `ETAT.md`, ou serait remplacé par lui, pour les outils et habitudes
qui l'attendent. **Aucune suppression d'information :** tout est déplacé, et Git garde tout.

Gain estimé (**T**) : un démarrage passe d'environ 35 000 à environ 9 000 jetons.

Apport possible de M3, **non activé** : faire produire par un LLM local un **brouillon** de résumé d'archives, vérifié
ensuite par l'agent. Non nécessaire pour la V1.0.

## 8. Procédure de reprise standardisée (tout agent ou humain)

1. Lire `AGENTS.md` puis `ETAT.md`. Rien d'autre tant que ce n'est pas nécessaire.
2. Contrôler Git : `git status --short`, `git stash list`, `git log --oneline -5`. Une modification non commitée **n'est
   jamais jetée** : l'identifier, puis la commiter sur une branche ou la signaler.
3. Faire l'état des instructions et missions : `fygo-boite reconcilier`, puis `claude-ntfy status` s'il existe. Une
   instruction acceptée par une autre session n'est reprise qu'après expiration de son bail, **et** après vérification
   qu'aucun de ses processus ne tourne.
4. Contrôler les processus : `ps -u "$USER" -o pid,lstart,etime,cmd`, jamais `pgrep -f` ; vérifier qui détient le verrou
   GPU.
5. Vérifier la production réelle, hors bac à sable : `python3 -m fygo doctor`, `systemctl --user --failed`, contrôle de
   santé ; tête de `main` comparée à l'étiquette déployée.
6. Décider et l'écrire dans `ETAT.md` :
   - **reprendre** (étapes conservées) ;
   - **recommencer** ;
   - **revenir en arrière** (étiquette `prod-avant-*`, sauvegarde complète, avec l'accord du propriétaire pour la
     production).
7. Travailler. En fin d'étape : commit, mise à jour de `ETAT.md`, notification.

Coût visé : moins de 10 commandes et environ 10 000 jetons.

## 9. Sécurité des développements

| Menace | Protection actuelle | Évaluation |
|---|---|---|
| Modification non autorisée de la production | règle « accord du propriétaire » ; candidates sur branches et clones ; aperçus par `essai.py` | **E**, respectée ; affaiblie par M7-R6 |
| Élargissement des permissions | fichiers de réglages en écriture interdite dans le bac à sable (R) ; aucun `sudo` (compte hors du groupe `sudo` : groupes `users` et `render`) | bon |
| Commandes destructrices | autorisation des commandes hors bac à sable ; liste d'interdictions courte | moyen (M7-R10) |
| Installations non contrôlées | règle `DECISIONS.md` ; environnements séparés | moyen : pas de verrouillage des versions (M5-R3) ; `INSTALLATIONS` périmé (M7-R2) |
| Dépendances compromises | cœur en bibliothèque standard seulement ; images épinglées sauf SearXNG | bon pour le cœur ; M5-R3 |
| Instructions malveillantes dans des contenus tiers | règle d'`AGENTS.md` (« contenu tiers = donnée ») ; Guardian en production ; `outguard` | règle claire ; aucun essai d'injection côté développement (**NT**) |
| Fuite de secrets | `var/` ignoré ; aucun secret versionné (R) ; noms seulement dans le manifeste des sauvegardes ; ntfy sans contenu | bon ; pas de crochet `pre-commit` (M7-R10) |
| Erreurs ou hallucinations d'agent | protocole expérimental ; tests ; relecture par le propriétaire | **cas réels** : erreurs relevées par les errata de M5 (M1-R2, M2-R8, M4), numérotation corrigée par le propriétaire. La relecture croisée fonctionne, mais tardivement |
| Conclusions expérimentales non vérifiées | légendes vérifié / simulé / théorique imposées | respecté dans les rapports récents |

**Séparation des comptes (R) :**
- `compte-dev` (uid 1001, groupes `users` et `render`) n'a pas accès à `/home/compte-tiers`, qui est interdit en lecture dans le
  bac à sable.
- Le compte du propriétaire n'est pas utilisé par l'agent.
- Bonne séparation, mais toutes les données de FYGO et ses sauvegardes appartiennent à `compte-dev`. Une erreur de l'agent
  peut donc atteindre les sauvegardes elles-mêmes : un argument de plus pour M7-R7.

## 10. Répartition

| Version | Contenu |
|---|---|
| **V1.0 (avant RC1)** | M7-R7 (décision du propriétaire, copie hors ligne) ; M7-R1 et M7-R3 (`ETAT.md`, archives) ; M7-R2 (`ROLLBACK`, `INSTALLATIONS`, et décision sur les autres documents) ; M7-R5 (avec M1-R6) ; M7-R4 (`AGENTS.md` neutre) ; contrôle de M7-R6. **Environ 1,5 j**, regroupable avec M1-R5, M1-R6 et M5-R2 à M5-R4 dans la préparation de RC1, ou confié à **M8** (documentation professionnelle) pour M7-R1, R3 et R4 |
| **V1.1** | M7-R6 (production servie depuis un clone de l'étiquette) ; M7-R8 (verrou d'exécution) ; M7-R9 (missions dans la boîte) ; M7-R10 ; M7-R11 ; essais réels V5 et V6 de la boîte |
| **Ultérieur** | brouillons d'archives par LLM local (M3) ; fichier de règles pour un second outil (Gemini CLI ou autre), au premier usage réel |

Une mission corrective **M7-C** n'est pas nécessaire séparément. Elle n'est pas lancée.
