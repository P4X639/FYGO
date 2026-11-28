# ETAT — FYGO OS, état courant (réécrit à chaque fin de mission ; ≤ 150 lignes)

Mis à jour : 2026-11-28 vers 2 h, mission « Bêta 1 ». Faits vérifiés par commande à 1 h 50 : `main` d46eeaf (plus ce
commit), 5 services actifs, PID inchangés depuis l'intégration (45975, 1763345, 1771543, 1763404, 6675), santé VERT.
Règles et procédures : `AGENTS.md`. Historique : `docs/archives/`. Index : `docs/INDEX.md`.

## Production

- Version **FYGO OS 0.23** (étiquette `v023-rc1`), plus les fichiers téléchargeables (V0.25), l'OCR, et depuis le 28/11
  **V0.28 et M1-C** (fusions bf0b080 et 1730497 ; détail : `docs/INTEGRATION-V028-M1C.md`, ADR-083). Servie depuis
  `~/workspace/fygo-os`, branche `main`.
- Points de restauration : étiquettes `prod-avant-m1c`, `prod-avant-v028`, `prod-avant-v025`, `prod-avant-v023`,
  `avant-l0` ; sauvegardes complètes vérifiées 14/14 : `~/backups/fygo-full-20261127-235430` (avant V0.28) et la suivante
  (avant M1-C) ; `~/backups/fygo-os-avant-v028.bundle` ; drop-ins d'avant dans `~/backups/units-avant-v028/` (même disque : L7).
- Services utilisateur systemd, tous sur 127.0.0.1 :
  - `fygo-llm` : llama.cpp b12418 Vulkan en mode routeur, port 8080 (PID 45975, non redémarré) ;
  - `fygo-ui` : portail, tableau de bord, passerelle, port 8090 (redémarré le 28/11) ;
  - `fygo-chat-adapter` : adaptateur RAG et assistant, port 8091 (redémarré après chaque fusion) ;
  - `fygo-chat` : Open WebUI v0.13.3, port 8092 (redémarré : bandeau et suggestions) ;
  - `fygo-search` : SearXNG, port 8888.
- 7 minuteurs : `fygo-backup` (3 h 30), `fygo-garder-chaud`, `fygo-intel-collect`, `fygo-intel-synthesis`,
  `fygo-observatoire`, `fygo-surveillance`, `fygo-watch`.
- Contrôles du 28/11 : `release-check` **11/11** ; suite complète **1 285 tests, 0 échec, 0 ignoré** ; profil rc5
  conforme (0 écart) ; `health-check` VERT ; `doctor` en ordre.

## Fonctions

**Actives en production :**
- Assistant rc5 au palier 5, avec les garde-fous de M1-C (appel identique non réexécuté, plafond par outil, délai des
  outils lents, texte des propositions selon le type) ; profil versionné `chat/profil.py` (11 variables) ;
- **sélecteur simplifié** (`40-modeles.conf`) : FYGO, FYGO approfondi, FYGO sans documents ; les autres identifiants
  restent acceptés ;
- **bandeau de navigation** et 5 suggestions d'accueil dans Open WebUI (`30-nav.conf`) ;
- portail V0.28 : accueil réduit, Aide, Signaler (exige une session), Signalements ; `/signaler` dans le chat ;
- 8 formats de documents joints, dont XLSX et PPTX ; OCR des PDF numérisés ;
- fichiers Excel, Word, PowerPoint, PDF et CSV téléchargeables ;
- recherche web à la demande (`/web`) ; 4 bases RAG et fygo-docs ;
- missions, lancées après un « oui » (proposition vérifiée en réel le 28/11 ; aucune mission réelle depuis le 19/11) ;
- veille, observatoire, surveillance ; garder chaud (20b, de 8 h à 22 h).

**Désactivées :**
- outils de données (`[chat] outils_donnees` absent) ; identité par compte (`[chat] identity = "off"`) ;
- session du portail (`[ui] auth` absent) ; édition d'image depuis le chat ; `claims_blocking = false` ;
- mémoire du chat.

**Expérimentales, non validées :**
- génération d'images (Creative, niveau 2) ;
- mode approfondi (qwen3.6) : budget temporel **conservé** (facteur 1, choix du propriétaire) ; à froid > 150 s, à chaud
  33 s (mesuré une fois le 28/11) ; non mesuré par mode (D2, bêta) ;
- missions : sans mission réelle complète depuis le 19/11 (validation J4 à faire).

**Index fygo-docs :** du 25/11, avec des documents périmés (M8-R1). **Ne pas réindexer avant le lot L6.**

## Mission en cours

**Aucune.** La mission « Bêta 1 » est terminée (rapport : `docs/BETA1-RAPPORT.md` ; données : `evals/beta1/`).
- Jeu 14, protocole figé, essai isolé `beta1` (adaptateur :8097, routeur d'essai :8099), 160 questions ; production non sollicitée.
- Après relecture : Rapide **31 et 34/40**, Approfondi **31 et 34/40** (écart 0, IC 95 % [−4 ; 4]) ; médiane / p95 :
  Rapide 11,5 / 48,4 s (froid) et 9,3 / 30,6 s (chaud), Approfondi 21,7 / 110 s et 21,8 / 99 s ; 0 vide, 0 absence inventée.
- **J1 / C1 non atteints** (≥ 90 % exigés) par aucun mode ; p95 au-dessus des seuils.
- Les 150 s du 27/11 : chargement 15,5 s (≈ 10 %), génération longue ≈ 80 % (tours plafonnés à 2 048 jetons, 59 jetons/s).
  Le chargement entre dans le budget de 18 s (88 % consommés à froid en Approfondi) ; le budget ne borne pas la latence.
  Architecture de délais proposée, non appliquée (rapport § 6).
- Essai `beta1` arrêté (aucun processus) ; dossier conservé comme preuve (`~/experiments/essais/beta1`, 164 Mio).

**Missions terminées :**
- V0.1 à V0.25, V0.28 (intégrée le 28/11) ; études V0.26 (boîte, en service) et V0.27 (convergence) ;
- audits M1 à M8, clos (ADR-081) ; M1-C (intégrée le 28/11) ; L0 ; Bêta 1 (28/11).

**Missions préparées, non lancées :** Bêta 2 (scénarios B1–B7, reprise R1–R5 : `docs/BETA-PREPARATION.md` § 4 et 5).

## En attente du propriétaire

- **Tests manuels** de l'interface réelle : liste dans `docs/INTEGRATION-V028-M1C.md` § 4 (U1, U2, U10, U11, sélecteur,
  bandeau, suggestions, C4 dans un vrai tableur, U14 le lendemain, U16).
- **Après Bêta 1 :** décider la suite — Bêta 2 (non lancée) ou d'abord les causes de J1 ; sort du mode approfondi dans le
  sélecteur ; développement de l'architecture de délais (rapport `docs/BETA1-RAPPORT.md` § 6 et 8).
- **L7 :** validation du support externe chiffré (LUKS) et de la procédure (D1) ; montage fait par le propriétaire.
- Proposition ntfy (identifiant de mission dans le message de fin) : décision du propriétaire.
- Gestes : activer l'identité à J5.
- **Avant la V1.0 :** essai réel de reprise par Codex ou Gemini CLI.
- Essais V5 (quota) et V6 (deux sessions) de la boîte : à l'occasion d'une interruption naturelle seulement.
- Aucune mission ne démarre seule.

## Prochaine action autorisée

**Aucune sans instruction.** Ordre convenu (ADR-081, D2) :
1. V0.28 : **intégrée** (28/11) ;
2. M1-C : **intégrée** (28/11) ;
3. bêta : J1 mesuré le 28/11 (Bêta 1, **non atteint**) ; J2 à J5 à décider, avec la préparation de RC1 sur CPU pendant les bancs GPU ;
4. RC1 ;
5. campagne J6 de 14 jours ;
6. V1.0.

Estimation : V1.0 pas avant la seconde quinzaine de janvier 2027, sans garantie.

## Décisions en vigueur (détail : `docs/DECISIONS.md`)

- **ADR-079 (périmètre V1.0) :** D1 identité obligatoire (J5) ; D2 modes Rapide et Approfondi mesurés séparément, modèle
  rapide inchangé sans preuve ; D3 dernière tentative pour les outils de données (95 % sur un jeu neuf) ; D4 graphiques
  Excel et PowerPoint, documents structurés ; D5 usage exploratoire, puis campagne de 14 jours.
- **ADR-080 / 081 (clôture des audits) :** sauvegarde LUKS hors machine après validation ; aucun dépôt distant ;
  `AGENTS.md` référentiel commun ; deux bases documentaires (aide et administration) à J5 ; identité visuelle propre,
  licence d'Open WebUI respectée ; smartphone en V1.1 ; indépendance de Claude Code dès la V1.0 ; **pas d'agents
  simultanés** avant validation des mécanismes de concurrence ; pas de mission M9.
- **ADR-082 (L0) :** critère 10 de `release-check` sur `ETAT.md` (moins de 24 h, 150 lignes au plus, sections obligatoires).
- **ADR-083 (28/11) :** intégration de V0.28 et M1-C ; budget approfondi inchangé ; profil rc5 = unité réelle (11 variables).

## Anomalies connues (registre unique : `docs/SYNTHESE-AUDITS-M1-M8.md`)

**Réserve :** M1-R1 à M1-R4 sont traitées par M1-C, désormais en production ; restent `test_v020_resilience` (copie de
la base de surveillance, jeu figé à faire) et le repli de base nommé (décision après la V1.0).

**Blocages de la V1.0 :**
- L1 (V0.28) et L2 (M1-C) : intégrés ; reste la validation humaine de l'interface (§ En attente) ;
- L3 : bêta J1 à J4 ;
- L4 : J5, avec le portail sous session (M6-R6) et la base d'administration réservée (M8-R2) ;
- L5 : exploitation et restauration (installateur 6/23 unités, verrouillage des environnements, bases WAL, rotation) ;
- L6 : `ROLLBACK`, `INSTALLATIONS`, `ADMINISTRATION`, `SECURITY`, `ARCHITECTURE` à réécrire, `ROADMAP` à remplacer,
  fygo-docs à assainir.

**Constaté le 28/11 (Bêta 1) :** mode approfondi à queue de latence non bornée (jusqu'à 241 s : tours de 2 048 jetons) ;
appel d'outil XML brut de qwen3.6 rendu comme réponse (1/80) ; notateur : clé trouvée dans les URL d'extraits (n-multi-02).

**Risque majeur :** L7, aucune copie hors machine. Reportés en V1.1 et après : lots L8 et L9.

## Pièges actifs

- La production lit l'arbre de travail : développer dans un clone (`~/experiments/…`) et faire les aperçus **seulement**
  par `scripts/essai.py` ; jamais de modification non commitée sur `main` (M7-R6).
- **`ETAT.md` doit être réécrit à chaque fin de mission** : `release-check` échoue au-delà de 24 h.
- **Toute nouvelle variable `FYGO_CHAT_*` dans l'unité de l'adaptateur doit entrer dans `chat/profil.py`** : sinon le
  critère 3 de `release-check` échoue (dérive), et les tests du parcours la reçoivent.
- Lus par le code, donc **à ne pas déplacer** : `docs/ROADMAP.md` ; les documents `docs/` dont le nom commence par
  `RAPPORT`, `AUDIT`, `NIGHT_REPORT`, `PROTOCOLE`… ; la liste de `release.DOCS`.
- Ne jamais réindexer fygo-docs ni modifier un document indexé (`scripts/kb-fygo-docs.py`, liste `INCLUDE`) hors du lot prévu.
- GPU, systemd et services locaux ne sont joignables que **hors bac à sable** (Claude Code) ; verrou GPU
  `~/experiments/.gpu-bench.lock`.
- Canal ntfy hors dépôt : `~/.local/share/claude-ntfy/config` (`NTFY_TOPIC=`, droits 600).
