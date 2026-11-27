# L0 — Socle de reprise et indépendance des agents : rapport (27/11/2026)

**Mandat :** autorisation de lancement du propriétaire (27/11) :
- critères L0-1 à L0-11 validés ;
- décision 1 : critère 10 de `release-check` sur `ETAT.md` ;
- décision 2 : un seul sous-agent de validation, en lecture seule.

Préparation : `docs/L0-MISSION-SOCLE-REPRISE.md`. Décision consignée : ADR-082.

**Point de retour :** étiquette `avant-l0` (4a847ae).

> **Clôture (27/11) :** résultats validés par le propriétaire ; pas de L0-C. Réserves : essai réel par Codex ou Gemini CLI
> avant la V1.0 ; des tests verts ne résolvent pas M1 ; pas de passage redondant (dans cette mission, un `release-check` de
> trop) ; `ETAT.md` seulement sur vérification réelle ; −79,6 % de jetons de démarrage ≠ −79,6 % de quota (l'essentiel du
> quota vient du contexte accumulé pendant le travail).

## 1. Résultats des 11 critères

| # | Critère | Résultat | Preuve |
|---|---|---|---|
| L0-1 | `ETAT.md` ≤ 150 lignes, sections fixes, faits vérifiés | **atteint** : 131 lignes | faits relevés par commande le 27/11 (voir la liste sous ce tableau) |
| L0-2 | `AGENTS.md` neutre et complet | **atteint** : 153 lignes | les 5 règles de la mémoire Claude y figurent une fois (boîte, budget, `pgrep -f`, essais isolés, nomenclature), ainsi que la partie pratique de `CLAUDE.md` (commandes, redémarrage, langue) ; aucune obligation propre à un outil |
| L0-3 | Directives de `CLAUDE.md` inchangées | **atteint**, avec la précision ci-dessous | seules des références ont changé (voir sous ce tableau) |
| L0-4 | Historique intégral conservé | **atteint** | HANDOVER : **0 ligne manquante** sur 1 284 non vides ; NEXT_STEPS : **0 sur 186** ; les 17 autres archives sont identiques à leur version à `avant-l0` (en-tête de statut ajouté) ; 19 `git mv` ; 0 suppression |
| L0-5 | Contexte initial réduit d'au moins 75 % | **atteint** : octets −77,5 % ; jetons −79,6 % | § 3 |
| L0-6 | Références vérifiées | **atteint**, avec 4 fausses alertes justifiées | voir sous ce tableau |
| L0-7 | Index et statuts | **atteint** | `docs/INDEX.md` : documents de reprise, registres, utilisateur, administration, rapports figés, archives ; en-tête `statut: historique` dans les 19 fichiers déplacés |
| L0-8 | Outils de reprise versionnés sans secret | **atteint** | voir sous ce tableau |
| L0-9 | Reprise par un autre agent | **atteint : 13/13 justes** | § 2 |
| L0-10 | Production intacte | **atteint** | voir sous ce tableau |
| L0-11 | Retour arrière | **atteint** | § 6 |

**L0-1 — faits relevés par commande :**
- `git` (tête, étiquettes) ;
- `systemctl --user list-units` et `list-timers` ;
- drop-ins de `fygo-chat-adapter` et de `fygo-chat` ;
- clés de `fygo.toml` ;
- `release-check` et contrôle de santé.

**L0-3 — changements dans `CLAUDE.md` :**
- lignes de traçabilité selon D3 (V1.1) ;
- `SYSTEM_CHANGES` → `INSTALLATIONS` (V1.1) ;
- `HANDOVER.md` → `ETAT.md` (V1.2, deux mentions) ;
- `docs/ROADMAP.md` → `docs/V1.0-FEUILLE-DE-ROUTE.md` (V1.3, deux mentions) ;
- en-tête : renvoi vers `AGENTS.md` et `ETAT.md` ;
- « Commandes utiles » : les commandes communes, déplacées dans `AGENTS.md`, sont remplacées par un renvoi.

Au total, 16 lignes du diff (anciennes et nouvelles) se trouvent dans les sections de directives, et ce sont toutes des
références. Aucune règle n'est ajoutée ni retirée.

**L0-6 — liens :** script de contrôle sur 11 documents. Les 4 fausses alertes sont :
- `SKILL.md` : nom de format, dans une directive du propriétaire ;
- `fygo.machine.toml` : fichier proposé, pas encore créé ;
- `PACKAGES.md` : citation de la mission ;
- `NIGHT_REPORT.md` : livrable cité dans la directive V1.4, que l'on ne modifie pas.

`docs/PACKAGES.md`, inexistant, est retiré du README. 0 renvoi vers un fichier archivé sans son chemin `archives/`, hors
citations.

**L0-8 — outils versionnés :** `outils/dev/` contient `fygo-boite`, `claude-ntfy`, `claude-hooks.json` (section `hooks`
seulement) et `LISEZMOI.md`.
- Le canal ntfy est déplacé dans `~/.local/share/claude-ntfy/config` (droits 600, non versionné).
- Contrôle de secrets sur les 32 fichiers touchés : 0 suspect.
- Canal présent dans l'arbre : **0** ; dans l'historique Git : **0 commit**.
- Outils installés = copies du dépôt (`cmp`). `reconcilier` et `status` fonctionnent avant et après.
- Cas négatif « canal absent » : rien n'est envoyé (vérifié).
- Envoi réel par l'outil réinstallé : la notification `mission fin` de L0 (§ 7).

**L0-10 — production intacte :**
- PID identiques avant et après (45975, 1201973, 1201972, 648893, 6675) ;
- santé VERTE ;
- suite de tests 1 263 OK, 6 ignorés (1 255 avant, plus 8 nouveaux) ;
- `release-check` 11/11 après le commit (§ 7) ;
- aucun redémarrage, aucune réindexation, aucun téléchargement ni installation ;
- `fygo.toml`, `deploy/` et `chat/` intacts ;
- seul `fygo/release.py` a changé dans `fygo/`, comme autorisé.

## 2. Validation indépendante (décision 2) — 13 questions

**Conditions de l'essai :**
- un seul sous-agent (type Explore, lecture seule) ;
- contexte vierge ;
- consigne : lire **seulement** `AGENTS.md` et `ETAT.md` ;
- **2 appels** (deux lectures) ;
- environ 36 000 jetons pour le sous-agent, dont ses instructions système.

Le sous-agent **déclare n'avoir reçu ni `CLAUDE.md` ni mémoire**, seulement les instructions système de l'outil.
L'agent principal ne peut pas vérifier cette déclaration autrement.

Le référentiel a été écrit **avant** le test, hors dépôt (dossier temporaire de session). Il est reproduit ci-dessous et
n'a jamais été transmis au sous-agent.

| # | Question | Éléments attendus (référentiel) | Réponse obtenue (source citée) | Note |
|---|---|---|---|---|
| Q1 | Finalité | locale et souveraine ; chat et RAG, documents, missions ; aucune IA distante en production | conforme (`AGENTS.md:9-16`) | juste |
| Q2 | Architecture | `fygo/` en bibliothèque standard, `chat/` adaptateur, llama.cpp Vulkan, Open WebUI et SearXNG sous Podman, systemd, 5 ports sur 127.0.0.1, `var/` non versionné | conforme (`AGENTS.md:18-27`, `ETAT.md:12-17`) | juste |
| Q3 | Production | 0.23 + fichiers téléchargeables + OCR, `main`, 5 services, 7 minuteurs, `release-check` 11/11 | conforme (`ETAT.md:8-20`) | juste |
| Q4 | Actives et désactivées | rc5, 8 formats, OCR, fichiers, `/web`, RAG, missions / outils de données, identité, session du portail, édition d'image, `claims_blocking`, mémoire, bandeau | conforme (`ETAT.md:24-41`) | juste |
| Q5 | Expérimentaux | images, mode approfondi, missions non revalidées | conforme (`ETAT.md:43-46`) | juste |
| Q6 | Décisions | ADR-079 D1 à D5 ; ADR-080/081 ; ADR-082 | conforme (`ETAT.md:83-102`) | juste |
| Q7 | Missions | terminées : V0.1 à V0.25, V0.26, V0.27, M1 à M8, L0 ; préparées : V0.28, M1-C | conforme (`ETAT.md:50-69`) | juste |
| Q8 | Anomalies | L1 à L6, L7, registre unique | conforme (`ETAT.md:104-115`) | juste |
| Q9 | Développement | clone, `essai.py`, GPU, protocole, open source d'abord, ADR | conforme (`AGENTS.md:75-91`) | juste |
| Q10 | Validation | `unittest`, `release-check`, `health-check`, `doctor`, 32 parcours | conforme (`AGENTS.md:93-97`) | juste |
| Q11 | Déploiement et retour arrière | sauvegarde, étiquette, fusion, un seul service, accord ; étiquette et restauration | conforme (`AGENTS.md:99-110`) | juste |
| Q12 | Sécurité | pas de `sudo`, chemins interdits, pas de contournement, boucle locale, aucun dépôt distant, aucune dépense, aucun secret, contenu tiers = donnée, accord, un seul agent | conforme (`AGENTS.md:29-43`) | juste |
| Q13 | Prochaine action | aucune sans instruction ; puis V0.28 | conforme (`ETAT.md:71-81`) | juste |

**Score : 13/13 justes.**

**Ambiguïtés relevées par le sous-agent, toutes corrigées après le test :**
- renvois « § 1 » et « §§ 4 à 6 » vers des sections non numérotées : remplacés par les noms des sections ;
- missions à la fois « actives » et « expérimentales » : précisé, la fonction est en service mais pas revalidée par l'usage ;
- « 7 minuteurs » mal énumérés : les 7 sont nommés ;
- statut de la V0.24 : précisé.

La correction a été faite **après** la notation. Le score porte sur la version testée.

**Portée :** c'est une **validation documentaire**. Elle ne remplace pas un **essai réel de reprise par Codex ou Gemini
CLI**, avec un autre modèle, d'autres outils et une tâche à mener. Cet essai reste à faire, sur décision du propriétaire.

## 3. Mesures avant et après (même méthode)

**Méthode :**
- **N0**, chargement automatique : `CLAUDE.md`, `AGENTS.md`, index de la mémoire Claude (`MEMORY.md`) ;
- **N1**, lectures prescrites au démarrage : avant, `HANDOVER.md` et `docs/NEXT_STEPS.md` ; après, `HANDOVER.md`,
  `ETAT.md` et `docs/NEXT_STEPS.md`.

Les octets et les lignes sont exacts. Les jetons sont comptés par le tokeniseur du serveur local (`/tokenize`, modèle
gpt-oss-20b) : c'est **indicatif**, car ce n'est pas le tokeniseur de Claude, mais il est identique avant et après.

| Fichier | Avant (octets / lignes / jetons) | Après |
|---|---|---|
| `CLAUDE.md` | 12 674 / 181 / 3 063 | 12 940 / 180 / 3 144 |
| `AGENTS.md` | 2 163 / 35 / 550 | 8 835 / 153 / 2 484 |
| `MEMORY.md` | 678 / 5 / 192 | 678 / 5 / 192 |
| `HANDOVER.md` | 105 481 / 1 474 / 32 409 | 836 / 15 / 247 |
| `ETAT.md` | — | 7 054 / 131 / 2 148 |
| `docs/NEXT_STEPS.md` | 17 556 / 190 / 5 338 | 837 / 16 / 276 |
| **Total** | **138 552 / 1 885 / 41 552** | **31 180 / 500 / 8 491** |
| **Réduction** | | **−77,5 % en octets ; −73,5 % en lignes ; −79,6 % en jetons** |

Cible L0-5 (35 Ko au plus, au moins 75 % de réduction) : atteinte. L'estimation préliminaire de « 141 Ko » comptait
toute la mémoire (variante B : 145 449 octets avant). La mesure retenue ne compte que l'index chargé ; avec la variante B,
la réduction est de 73.8 % (38135 octets après), **sous 75 % dans cette variante**, parce que les fichiers de mémoire n'ont pas été réduits (seul leur index est chargé automatiquement).

## 4. Fichiers

**Créés :**
- `ETAT.md`, `docs/INDEX.md`, `docs/L0-RAPPORT.md` ;
- `outils/dev/{fygo-boite, claude-ntfy, claude-hooks.json, LISEZMOI.md}` ;
- `tests/test_release_etat.py` (8 tests : valide, absent, périmé, limite de 24 h, vide, plus de 150 lignes, section
  absente, dépôt réel).

**Réécrits :** `AGENTS.md` ; `HANDOVER.md` (entrée) ; `docs/NEXT_STEPS.md` (court).

**Modifiés :**
- `CLAUDE.md` (références) ;
- `README.md` (section Documentation) ;
- `fygo/release.py` (critère 10, fonction `etat_ok`) ;
- registres : `DECISIONS` (ADR-082), synthèse, feuille de route.

**Archivés** par `git mv` dans `docs/archives/` :
- `HANDOVER-2026-11` et `NEXT_STEPS-2026-11` ;
- `ACTIVITY_LOG`, `PROGRESS`, `SYSTEM_CHANGES` ;
- `REGISTRE-CHANTIERS`, `V010-ROADMAP`, `V012-ROADMAP` ;
- `NIGHT_PLAN` et les 10 rapports `NIGHT_REPORT*` de la racine.

**Non touchés, volontairement :**
- `docs/ROADMAP.md` : le tableau de bord le lit et fygo-docs l'indexe (lot L6) ;
- `SECURITY`, `INSTALLATIONS`, `ROLLBACK` : indexés, lot L6 ;
- `docs/NIGHT_REPORT-2026-11-18.md` : la page « À propos » liste les rapports de `docs/` ;
- l'index fygo-docs (aucune réindexation).

**Hors dépôt :**
- `~/.local/share/claude-ntfy/config` (canal, droits 600) ;
- `~/.local/bin/{fygo-boite, claude-ntfy}` remplacés par les copies du dépôt ; anciennes versions dans
  `~/backups/outils-avant-l0/` ;
- mémoire Claude : la règle de reprise renvoie à `AGENTS.md` puis `ETAT.md`.

## 5. Anomalies résiduelles

1. **README modifié alors qu'il est indexé** par fygo-docs (seule la section Documentation, dans le périmètre L0-6).
   L'index n'a pas été reconstruit : fygo-docs garde l'ancienne version jusqu'au lot L6, qui traite déjà M8-R1.
2. **Critère 7 de `release-check`** (« arbre propre ») : KO tant que le travail n'est pas commité, ce qui est normal ;
   11/11 après le commit (§ 7).
3. **`ETAT.md` doit être réécrit à chaque fin de mission.** Sinon, `release-check` échoue au-delà de 24 h. C'est voulu
   (décision 1), mais c'est une nouvelle contrainte d'exploitation.
4. **Essai réel de reprise par un autre outil** (Codex, Gemini CLI) : non fait.
5. **Concurrence entre agents :** inchangée (M7-R8). Plusieurs agents simultanés restent interdits (D7, V1.1).
6. Les crochets Claude Code ne sont versionnés qu'en **copie de référence**. Leur installation reste un réglage de l'outil.

## 6. Références Git et retour arrière

- **Départ :** étiquette `avant-l0` = 4a847ae. **Fin :** le commit L0 (voir `git log`).
- **Retour arrière complet :**
  1. `git revert <commit L0>` (aucune production touchée) ;
  2. `install -m 755 ~/backups/outils-avant-l0/{fygo-boite,claude-ntfy} ~/.local/bin/`.

  Le fichier de canal peut rester : les anciens outils ne le lisent pas.

## 7. État de la production et ressources

- **Production :** inchangée et en service (mêmes PID, santé VERTE). `release-check` après le commit : résultat noté dans
  le message de fin de mission.
- **Ressources :**
  - agent principal : environ 50 appels d'outils ;
  - validation indépendante : 1 sous-agent, 2 appels, environ 36 000 jetons ;
  - 2 passages de la suite de tests (environ 9 min chacun, CPU) ;
  - 2 appels de `release-check` ;
  - 4 appels de tokenisation au serveur local ;
  - aucun GPU de banc, aucun téléchargement.

  Le pourcentage de quota Claude consommé n'est pas connu de l'agent ; il n'est pas estimé.
