# ETAT — FYGO OS, état courant (réécrit à chaque fin de mission ; ≤ 150 lignes)

Mis à jour : 2026-11-27 19 h, mission autonome « Convergence V1.0 ». Faits vérifiés par commande à 18 h 35 : `main`
6f3789a, arbre propre, 5 services actifs, PID inchangés (45975, 1201973, 1201972, 648893, 6675), santé VERT.
Règles et procédures : `AGENTS.md`. Historique : `docs/archives/` (dont `docs/archives/HANDOVER-2026-11.md`). Index : `docs/INDEX.md`.

## Production

- Version **FYGO OS 0.23** (étiquette `v023-rc1`), plus les fichiers téléchargeables (V0.25) et l'OCR, activés le 27/11
  avec l'accord du propriétaire. Servie depuis `~/workspace/fygo-os`, branche `main`.
- Points de restauration : étiquettes `prod-avant-v025`, `prod-avant-v023`, `avant-l0` ; sauvegardes complètes vérifiées
  dans `~/backups/fygo-full-*` (même disque : voir L7).
- Services utilisateur systemd, tous sur 127.0.0.1 :
  - `fygo-llm` : llama.cpp b12418 Vulkan en mode routeur, port 8080 ;
  - `fygo-ui` : portail, tableau de bord, passerelle, port 8090 ;
  - `fygo-chat-adapter` : adaptateur RAG et assistant, port 8091 ;
  - `fygo-chat` : Open WebUI v0.13.3, port 8092 ;
  - `fygo-search` : SearXNG, port 8888.
- 7 minuteurs : `fygo-backup` (3 h 30), `fygo-garder-chaud`, `fygo-intel-collect`, `fygo-intel-synthesis`,
  `fygo-observatoire`, `fygo-surveillance`, `fygo-watch`.
- Contrôles du 27/11 : `release-check` 11/11 ; suite de tests 1 263 OK (6 ignorés) ; services actifs, mêmes PID avant et
  après L0.

## Fonctions

**Actives en production :**
- Assistant rc5 au palier 5 (drop-ins `FYGO_CHAT_EXPERIMENTAL` et suivants) ;
- 8 formats de documents joints, dont XLSX et PPTX (`FYGO_CHAT_DOCS`, `FYGO_CHAT_OFFICE`) ;
- OCR des PDF numérisés (`[chat] documents_ocr = true`) ;
- fichiers Excel, Word, PowerPoint, PDF et CSV téléchargeables (`[chat] livrables = true`) ;
- recherche web à la demande, par `/web` (`FYGO_CHAT_WEB`) ;
- 4 bases RAG et fygo-docs ;
- missions, lancées après un « oui » dans le chat (en service, mais non revalidées par l'usage : voir ci-dessous) ;
- veille, observatoire, surveillance ;
- garder chaud (20b, de 8 h à 22 h).

**Désactivées :**
- outils de données (`[chat] outils_donnees` absent) ;
- identité par compte (`[chat] identity = "off"`) ;
- session du portail (`[ui] auth` absent : portail sans authentification) ;
- édition d'image depuis le chat (`[creative.edit] chat = false`) ;
- `claims_blocking = false` ;
- mémoire du chat, bandeau de navigation (`FYGO_CHAT_NAV`).

**Expérimentales, non validées :**
- génération d'images (Creative, niveau 2) ;
- mode approfondi (entrée qwen3.6 non nommée, non mesurée par mode) ;
- missions : fonction en service, sans mission réelle depuis le 19/11 (validation J4 à faire).

**Index fygo-docs :** du 25/11. Il contient des documents périmés (M8-R1). **Ne pas réindexer avant le lot L6.**

## Mission en cours

**Convergence V1.0** (autonome, propriétaire absent jusqu'à minuit le 27/11). **Rien n'est fusionné ni activé.**
- **V0.28 techniquement close** : clone `~/experiments/fygo-v028`, branche `v028` (ecac401). A1–A7 consolidés
  (`docs/V028-RAPPORT.md`) ; A7 **31/32** après relecture ; mode approfondi : facteur ×2,5 **non retenu** (mesuré) ;
  Open WebUI vu sur une instance d'essai :8098 (captures) ; ressources temporaires supprimées.
- **M1-C réalisée** : clone `~/experiments/fygo-m1c`, branche `m1c` (partie de `v028` 593377f), rapport
  `docs/M1C-RAPPORT.md`. Les tests servent le parcours de production rc5 ; 5 défauts réels de rc5 corrigés ; profil
  versionné et contrôle de dérive ; base d'évaluation obligatoire, jamais la production ; tests ignorés publiés.
  32 scénarios sur le code M1-C : **32/32** après relecture ; mutations détectées. Suite : 1 285 tests, 1 échec
  dépendant de l'ordre, corrigé (vérification ciblée).
- **Bêta préparée, non lancée** : jeu n° 14 figé (`evals/validation_set_14.json`), protocole `docs/BETA-PREPARATION.md`
  (branche `m1c`).

**Missions terminées :**
- V0.1 à V0.25 (développées ; en production : la 0.23 plus les fichiers téléchargeables de la V0.25 et l'OCR) ;
- études V0.26 (boîte d'instructions, en service) et V0.27 (convergence) ;
- audits M1 à M8, clos (ADR-081) ;
- L0.

**Missions préparées, non lancées :** campagne de bêta (protocole figé, branche `m1c`).

## En attente du propriétaire

- **L7 :** validation du support externe chiffré (LUKS) et de la procédure (D1). Le déverrouillage et le montage sont
  faits par le propriétaire.
- **V0.28 :** décider la fusion et l'activation (`docs/V028-PREPARATION-ACTIVATION.md` dans le clone ; drop-ins séparés
  `40-modeles.conf`, `30-nav.conf`) ; après fusion, `release-check` 11/11 sur la production.
- **M1-C :** décider l'intégration, **après** V0.28 (`git merge --no-ff`, puis redémarrage de l'adaptateur : le
  parcours rc5 servi gagne ses garde-fous). La suite complète sans échec est à constater à l'intégration.
- **Bêta :** décider le lancement de la campagne (jeu n° 14 figé).
- `claude-ntfy` v3 (messages identifiables, catégorie « étape ») est installé dans `~/.local/bin` ; sa copie versionnée
  n'est que dans `v028`. Réception des notifications du 27/11 sur le téléphone à confirmer.
- Aucune mission ne démarre seule.
- Gestes à faire par le propriétaire : ouvrir un fichier téléchargé dans un tableur (C4) ; activer l'identité à J5.
- **Avant la V1.0 :** essai réel de reprise par Codex ou Gemini CLI. La validation documentaire de L0 (13/13) ne le remplace pas.
- Essais V5 (quota) et V6 (deux sessions) de la boîte : à l'occasion d'une interruption naturelle seulement.

## Prochaine action autorisée

**Aucune sans instruction.** Ordre convenu (ADR-081, D2) :
1. V0.28 : close, activation en attente ;
2. M1-C : faite, intégration en attente ;
3. bêta (préparée) (J1 à J5), avec la préparation de RC1 sur CPU pendant les bancs GPU ;
4. RC1 ;
5. campagne J6 de 14 jours ;
6. V1.0.

Estimation : V1.0 pas avant la seconde quinzaine de janvier 2027, sans garantie.

## Décisions en vigueur (détail : `docs/DECISIONS.md`)

- **ADR-079 (périmètre V1.0) :**
  - D1 : identité obligatoire (J5) ;
  - D2 : modes Rapide et Approfondi mesurés séparément ; modèle rapide inchangé sans preuve ;
  - D3 : dernière tentative pour les outils de données (95 % sur un jeu neuf) ;
  - D4 : graphiques Excel et PowerPoint, documents structurés ;
  - D5 : usage exploratoire, puis campagne de 14 jours.
- **ADR-080 / 081 (clôture des audits) :**
  - sauvegarde LUKS hors machine, après validation ;
  - aucun dépôt distant ;
  - `AGENTS.md` comme référentiel commun ;
  - deux bases documentaires (aide et administration) à J5, contrôle côté serveur ;
  - identité visuelle propre, licence d'Open WebUI respectée ;
  - smartphone en V1.1 par le réseau local, aucun changement réseau maintenant ;
  - indépendance de Claude Code dès la V1.0 ;
  - **pas d'agents simultanés** avant validation des mécanismes de concurrence ;
  - pas de mission M9.
- **ADR-082 (L0) :** le critère 10 de `release-check` porte sur `ETAT.md` (fraîcheur de moins de 24 h, 150 lignes au
  plus, sections obligatoires).

## Anomalies connues (registre unique : `docs/SYNTHESE-AUDITS-M1-M8.md`)

**Réserve :** des tests verts ne règlent pas les anomalies de M1 (M1-R1 à M1-R4 : le parcours de production est peu
couvert). Seule M1-C les traite.

**Blocages de la V1.0 :**
- L1 : V0.28 (accueil, sélecteur, messages, guide) ;
- L2 : M1-C (tests du parcours réel, profil de production versionné) ;
- L3 : bêta J1 à J4 ;
- L4 : J5, avec le portail sous session (M6-R6) et la base d'administration réservée (M8-R2) ;
- L5 : exploitation et restauration (installateur 6/23 unités, verrouillage des environnements, bases WAL, rotation) ;
- L6 : `ROLLBACK`, `INSTALLATIONS`, `ADMINISTRATION`, `SECURITY`, `ARCHITECTURE` à réécrire, `ROADMAP` à remplacer,
  fygo-docs à assainir.

**Risque majeur :** L7, aucune copie hors machine. Reportés en V1.1 et après : lots L8 et L9.

## Pièges actifs

- La production lit l'arbre de travail : développer dans un clone (`~/experiments/…`) et faire les aperçus **seulement**
  par `scripts/essai.py` ; jamais de modification non commitée sur `main` (M7-R6).
- **`ETAT.md` doit être réécrit à chaque fin de mission** : `release-check` échoue au-delà de 24 h.
- Lus par le code, donc **à ne pas déplacer** :
  - `docs/ROADMAP.md` (tableau de bord) ;
  - les documents `docs/` dont le nom commence par `RAPPORT`, `AUDIT`, `NIGHT_REPORT`, `PROTOCOLE`… (page « À propos ») ;
  - la liste de `release.DOCS`.
- Ne jamais réindexer fygo-docs ni modifier un document indexé (`scripts/kb-fygo-docs.py`, liste `INCLUDE`) hors du lot
  prévu.
- GPU, systemd et services locaux ne sont joignables que **hors bac à sable** (Claude Code) ; verrou GPU
  `~/experiments/.gpu-bench.lock`.
- Canal ntfy hors dépôt : `~/.local/share/claude-ntfy/config` (`NTFY_TOPIC=`, droits 600). Sans ce fichier, les notifications sont muettes.
