# L0 — Socle de reprise et indépendance des agents : préparation de la mission (27/11/2026, NON lancée)

**Statut :** préparée, non lancée. Lancement sur instruction du propriétaire.
**Décisions de référence :**
- ADR-081 : D2 (L0 avant V0.28), D3 (consolidation documentaire), D7 (indépendance dès la V1.0, pas de concurrence avant
  V1.1) ;
- ADR-080 (orientations post-M7).

**Constats traités :** M7-R1, R3, R4, R5 (en partie), R12 ; M1-R7 ; M1-R6 (versionnement des outils) ; M8-R4, R5 (index).

## 1. Objectif

N'importe quel intervenant reprend FYGO **à partir du dépôt seul**, sans historique conversationnel ni mémoire propre à un
outil, avec un contexte initial réduit d'au moins 75 % et sans perte d'information. Peuvent reprendre :
- Claude Code ;
- Codex ;
- Gemini CLI ;
- un LLM local ;
- un développeur humain.

## 2. Contraintes établies avant la mission (relevées le 27/11)

- **`release-check` (critère 10)** exige l'existence de `README`, `AGENTS`, `CLAUDE`, `HANDOVER`, `docs/V0.1`,
  `docs/ROADMAP`, `docs/SECURITY`, `docs/ROLLBACK`, `docs/DECISIONS`, `docs/BENCHMARKS`, `docs/INSTALLATIONS` et
  `docs/LICENSES`, ainsi qu'un `HANDOVER.md` modifié depuis moins de 24 h (`fygo/release.py:17`, `:104-105`).
  - Ces fichiers **restent en place**.
  - `HANDOVER.md` devient l'**entrée courte** qui renvoie à `ETAT.md`.
  - Les critères de `release-check` ne sont **pas** modifiés. Remplacer la condition « HANDOVER modifié depuis moins de
    24 h » par « ETAT.md » est une **proposition** au propriétaire, à décider séparément.
- **fygo-docs** indexe `docs/ROADMAP.md`, `docs/SECURITY.md`, `docs/INSTALLATIONS.md` et d'autres
  (`scripts/kb-fygo-docs.py:40-44`). L0 ne modifie **ni** ces fichiers **ni** l'index. Leur traitement relève du lot L6,
  avec M8-R1 : réécriture de `SECURITY`, `ROADMAP` remplacée, fusion de `SYSTEM_CHANGES` dans `INSTALLATIONS`.
  - Exception : `SYSTEM_CHANGES.md`, qui n'est pas indexé, est archivé en L0. Sa fusion rédigée dans `INSTALLATIONS`
    attend L6.
- **Les tests** (`tests/test_admin_docs.py:40`) vérifient que `ACTIVITY_LOG`, `HANDOVER` et `NIGHT_REPORT` ne sont pas
  indexés. Ils doivent rester verts.
- **`claude-ntfy`** contient l'identifiant du canal ntfy en clair. Avant tout versionnement, cette valeur va dans un
  fichier non versionné (`~/.config/claude-ntfy/canal` ou `var/`, droits 600). Elle ne doit jamais entrer dans le dépôt.
- **Aucun fichier de `fygo/`, `chat/`, `deploy/`, ni `fygo.toml`** n'est modifié. Aucun service n'est redémarré.

## 3. Critères de réussite (fixés avant toute réalisation)

| # | Critère | Mesure |
|---|---|---|
| L0-1 | **`ETAT.md` ≤ 150 lignes**, sections fixes : production (version, commit, étiquette déployée), fonctions actives et désactivées, mission en cours, en attente du propriétaire, prochaine action autorisée, pièges actifs, renvois | `wc -l` ; chaque fait de production **vérifié par une commande** dont la sortie est notée dans le rapport (`git`, `systemctl --user`, `release-check`, contrôle de santé) |
| L0-2 | **`AGENTS.md` neutre et complet** : règles permanentes, procédures de développement, de validation et d'essai, protocole de la boîte, nomenclature, budget, interdits (`pgrep -f`…), commandes ; aucune obligation propre à un outil | liste de contrôle : chaque règle de la mémoire Claude (5) et de `CLAUDE.md` (partie pratique) **présente une fois** dans `AGENTS.md`, avec sa référence |
| L0-3 | **`CLAUDE.md` : directives du propriétaire inchangées.** Seuls changent les références (liste de traçabilité selon D3) et le renvoi vers `AGENTS.md` ; le propre à Claude (bac à sable, crochets) reste | `git diff CLAUDE.md` : aucun changement dans les textes des directives V1.1 à V1.4 ni dans les directives complémentaires |
| L0-4 | **Historique intégral conservé** : sections historiques de HANDOVER → `docs/archives/HANDOVER-2026-11.md` ; `ACTIVITY_LOG`, `PROGRESS` (après report dans `ETAT.md`), `SYSTEM_CHANGES`, `REGISTRE-CHANTIERS`, `V010-` et `V012-ROADMAP`, `NIGHT_REPORT*.md` → `docs/archives/` par `git mv` | **contrôle automatique** : toute ligne non vide de l'ancien `HANDOVER.md` se retrouve dans l'archive ou dans `ETAT.md` (0 ligne manquante) ; `git log --follow` fonctionne pour chaque fichier déplacé ; 0 suppression sans déplacement |
| L0-5 | **Réduction du contexte initial ≥ 75 %** | avant / après, en **octets et lignes** (mesure exacte) du chargement automatique (N0 : `CLAUDE.md`, `AGENTS.md`, mémoire) et des lectures obligatoires (N1). Avant : environ 141 Ko (`CLAUDE` 12,7 + `AGENTS` 2,2 + mémoire 7,6 + `HANDOVER` 101,6 + `NEXT_STEPS` 17,3). Cible : **≤ 35 Ko**. En complément indicatif, jetons comptés par le tokeniseur du serveur local (`/tokenize`, à préciser : tokeniseur gpt-oss, pas celui de Claude) |
| L0-6 | **Références vérifiées** : 0 lien relatif cassé dans `README`, `AGENTS`, `CLAUDE`, `ETAT`, `HANDOVER`, `NEXT_STEPS`, `docs/INDEX.md`, `V1.0-FEUILLE-DE-ROUTE`, `SYNTHESE` (dont `PACKAGES.md`, corrigé) ; 0 renvoi vers un fichier archivé sans le chemin `archives/` | script de contrôle des liens (sortie dans le rapport) |
| L0-7 | **Index des documents** `docs/INDEX.md` : chaque document de référence avec son public et son statut (actif, remplacé, historique) ; en-tête de statut dans les documents déplacés | relecture ; nombre de documents classés sur le total |
| L0-8 | **Outils de reprise versionnés sans secret** : `fygo-boite`, `claude-ntfy` (canal sorti du script), copie de la configuration des crochets (sans `permissions` modifiées) dans `outils/dev/`, avec une procédure d'installation | contrôle de secrets sur les fichiers ajoutés (même balayage que `kb-fygo-docs`) : 0 ; les outils installés restent **identiques** en fonctionnement (exécution de `fygo-boite reconcilier` et `claude-ntfy status` avant et après) |
| L0-9 | **Procédure de reprise par un autre agent** (7 étapes, M7 § 8) dans `AGENTS.md`, avec les 13 questions de M7 § 4 | pour chacune des 13 questions, la réponse est trouvée dans `AGENTS.md` ou `ETAT.md` (fichier et ligne notés). **Option, sur autorisation explicite :** un seul sous-agent à contexte vierge répond aux 13 questions à partir de ces deux fichiers seulement, avec une notation contre l'état réel |
| L0-10 | **Production intacte** | suite de tests complète verte ; `release-check` identique à avant (11/11) ; santé VERTE ; mêmes PID de services ; `git diff --stat` limité aux documents, à `outils/dev/` et à `docs/archives/` |
| L0-11 | **Retour arrière** | étiquette `avant-l0` posée au départ ; retour = `git revert` des commits de L0 (aucune production touchée) |

Ces critères ne seront pas assouplis pendant la mission. Un critère non atteint est **rapporté tel quel**.

## 4. Déroulement

1. **Préparation :**
   - étiquette `avant-l0` ;
   - mesures « avant » (L0-5) ;
   - `release-check`, tests, santé, PID ;
   - inventaire des règles à transférer (mémoire, `CLAUDE.md`).
2. **`ETAT.md`** : rédigé à partir de l'état **vérifié** (et non recopié de HANDOVER).
3. **`AGENTS.md`** : règles et procédures neutres, procédure de reprise et 13 questions ; `CLAUDE.md` réduit à ses
   directives, au propre à Claude et aux références.
4. **Archives :**
   - `git mv` des documents de L0-4 ;
   - HANDOVER : historique déplacé, puis entrée courte vers `ETAT.md` ;
   - NEXT_STEPS : section « Propriétaire » périmée archivée, numérotation corrigée.
5. **`docs/INDEX.md`** et en-têtes de statut ; correction des liens.
6. **`outils/dev/`** : outils et configuration, canal ntfy sorti du script ; installation inchangée.
7. **Contrôles L0-1 à L0-10** ; mesures « après ».
8. Rapport `docs/L0-RAPPORT.md` ; mise à jour de la synthèse (L0 → fait) ; commit ; ntfy.

## 5. Budget et garde-fous

- **Environ 60 à 80 appels d'outils**, sans sous-agent (plus 1 sous-agent si l'option de L0-9 est autorisée).
- Aucun GPU, aucun banc, aucune installation, aucun redémarrage, aucune modification de configuration ou de production.
- Durée estimée : une demi-journée à une journée (**T**).
- Un seul agent sur le dépôt pendant la mission (D7). Ni M1-C ni V0.28 ne sont lancés à la suite.
- `claude-ntfy mission debut` / `fin`. Les commits portent l'attribution habituelle.

## 6. Hors périmètre de L0 (rappel)

Ces points relèvent du lot L6 :
- réécriture de `SECURITY` ;
- `ROADMAP` remplacée ;
- fusion rédigée de `SYSTEM_CHANGES` dans `INSTALLATIONS` ;
- documentation fygo-docs.

La sauvegarde hors machine (L7, D1) et le verrou d'exécution pour plusieurs agents (V1.1, D7) restent également hors de L0.
