<!-- statut: historique ; remplacé par ETAT.md et docs/NEXT_STEPS.md (réécrit) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# NEXT_STEPS — mis à jour le 2026-11-27 (V0.23 + fichiers téléchargeables en production : cbb7550 ; OCR actif)

## Propriétaire (décisions, par ordre d'intérêt)
1. ~~Fusionner la branche `v08`~~ : fait le 19/11 à 16 h 21 (validation 10/10, docs/MISE-EN-SERVICE.md).
2. **Activer l'identité par compte en votre présence** :
   - `python3 scripts/identite-preflight.py --email VOTRE_COURRIEL` (lecture seule, montre le diff de fygo.toml) ;
   - procédure § 0 bis de docs/PROTOCOLE-TEST-OPENWEBUI.md ;
   - ensuite, compte de test et protocole T1–T4 / R1–R5.
3. **Palier 5 (P1–P4 + libellés)** : 10 → 32 / 35 sur le jeu n° 3. Palier 4 : à activer avec le palier 5.
4. Téléchargement de llama.cpp b12532 pour une mesure candidate, MTP compris (docs/VEILLE-V08.md, pistes 1 et 2).
5. Réindexation sur base parallèle pour la récupération contextuelle (piste 4).

## Prochain agent (dans l'ordre)
0000000000000000000000000. **État au 27/11 13 h 40 — rien en cours, rien lancé.** Ordre convenu : **V0.28 (alpha) → M1-C → mesures
   beta → RC1 → campagne J6**, chaque mission sur instruction du propriétaire seulement.
   - Décisions V1.0 D1–D5 validées (ADR-079 ; `docs/V027-CONVERGENCE-V1.0.md` § 8 et 8 bis) ; V0.28 préparée
     (`docs/V028-MISSION-ALPHA.md`) ; le bandeau Open WebUI → portail existe (`FYGO_CHAT_NAV`), non activé.
   - M1 (audit de la dette) fait : `docs/M1-AUDIT-DETTE-TECHNIQUE.md` ; **M1-C** (M1-R1 à M1-R4, M1-R7) validée dans son principe,
     non lancée, avant les mesures beta ; M1-R5 et M1-R6 au plus tard avant la validation RC1.
   - M2 (performances) fait : `docs/M2-AUDIT-PERFORMANCES-RESSOURCES.md` ; M2-R2 → V0.28, M2-R4 → jeu 14, M2-R1/M2-R5 et
     le harnais de M2-R3 → avant RC1 ; processus résiduel 429947 **arrêté** (SIGTERM, 27/11) ; pas de M2-C. Registre :
     `docs/V027-CONVERGENCE-V1.0.md` § 8 ter. Références d'anomalies toujours préfixées (M1-Rn, M2-Rn) ; recette U1–U12.
   - M3 (délégation aux LLM locaux) : étude faite, `docs/M3-DELEGATION-LLM-LOCAUX.md` ; réalisation en V1.1/V1.2, hors chemin V1.0.
   - M4 (veille) fait : `docs/M4-EXPLOITATION-VEILLE-TECHNOLOGIQUE.md` ; pour la V1.0, seulement M4-R4 (= M2-R1) et M4-R5
     (contrôle manuel des avis de sécurité à RC1) ; le reste en V1.1 (M4-C éventuelle, non lancée).
   - M5 (portabilité) fait : `docs/M5-PORTABILITE-MATERIELLE-LOGICIELLE.md` ; avant RC1 : M5-R2 (installateur obsolète : 6 unités
     sur 23), M5-R3 (verrouillage des environnements, SearXNG épinglé), M5-R4 (bases WAL sauvegardées par l'API) ; errata
     M5-R8 appliqués (M4 ROCm, M1-R2, M2-R8 clos).
   - M6 (expérience utilisateur) fait : `docs/M6-EXPERIENCE-UTILISATEUR.md` ; compléments V0.28 (§ 7 de
     `docs/V028-MISSION-ALPHA.md`) et M6-R6 à J5 ; OCuLink NVIDIA : possibilité seulement, rien de prévu.
   - M7 (résilience des développements) fait : `docs/M7-RESILIENCE-DEVELOPPEMENTS.md`. **En attente du propriétaire** :
     M7-R7 (copie hors machine : support externe chiffré, ou dépôt distant privé qui lèverait la règle d'AGENTS.md) ;
     M7-R2 (reprendre ou déclarer remplacés ACTIVITY_LOG, PROGRESS, SYSTEM_CHANGES, SECURITY, BENCHMARKS, ROADMAP).
     Attention : le début de HANDOVER.md (lignes 1 à 536) et la section « Propriétaire » ci-dessus sont périmés (M7-R1, R3) ;
     l'état courant est dans les dernières sections de HANDOVER.md.
   - **Décisions de clôture prises (ADR-081).** **Prochaine mission : L0** (`docs/L0-MISSION-SOCLE-REPRISE.md`, 11 critères,
     60 à 80 appels), **à lancer sur instruction du propriétaire seulement**. Puis V0.28 → M1-C → bêta et préparation de RC1 →
     RC1 → J6. L7 (sauvegarde LUKS) : en attente de la validation du support. Pas de M9.
   - **M8 fait ; phase d'audits M1–M8 terminée.** Registre unique, chemin critique, calendrier et décisions en attente :
     `docs/SYNTHESE-AUDITS-M1-M8.md` (§ 6 : 7 décisions du propriétaire). Orientations post-M7 : ADR-080 (principe validé,
     non mis en œuvre). Rien n'est engagé avant les décisions et instructions du propriétaire.
   - Nomenclature : M1, M1-C, M2 (fait), M3 (étude faite), M4 à M8 (faits) ; correctifs éventuels : suffixe -C ; suffixe -C pour
     toute mission corrective issue d'un audit.
00000000000000000000000. **Mission V0.27 terminée (27/11) — convergence V1.0**, `docs/V027-CONVERGENCE-V1.0.md` :
   - production saine, inchangée ; usage réel quasi nul (blocage B1) ;
   - en attente du propriétaire : décisions D1–D5 (§ 8) ;
   - prochaine mission recommandée (après la réinitialisation du quota, mardi 1/12 17 h) : **V0.28 « Alpha : une seule
     plateforme »** (§ 9) ; puis jeu 14 (B2), outils de données (B3), missions (B5), livrables neufs (B6).
0000000000000000000000. **Boîte d'instructions en service (27/11)** — `fygo-boite`, hooks dans ~/.claude/settings.json ;
   V1, Stop, ntfy réels réussis ; V2 (réveil), V3 (compaction), V4 (reprise) : procédure § 12 de
   docs/V026-BOITE-INSTRUCTIONS.md (geste du propriétaire) ; V5 au prochain quota naturel ; page du portail : plus tard.
000000000000000000000. **Fichiers téléchargeables en production (27/11)** — docs/V025-LIVRABLES-CHAT.md : suivre les
   évènements `chat_livrable` (refus, durée, nombres non vérifiés) ; faire vérifier par le propriétaire le clic dans
   Open WebUI et l'ouverture dans un tableur ; pistes : liens de plus d'une heure, gabarits, graphiques (non demandés).
00000000000000000000. **V0.23 fusionnée et OCR activé (27/11)** — HANDOVER « Mission du 27/11 ». En attente du propriétaire :
   - **livrables** : choisir (a) garder désactivé ; (b) petit développement : transmettre les résultats d'outils dans rc5
     (`chat/experimental.py`) **et** autoriser `document_tableaux` sans les outils de données, puis essai réel de bout en
     bout (Open WebUI → lien → relecture du fichier) ; (c) attendre l'activation des outils de données ;
   - outils de données (4e jeu ou abandon du planificateur), mode « approfondi » qwen3.6 (jeu 14), identité, campagne J6 ;
   - observer l'OCR en usage réel (mémoire, durée) ; appliquer `docs/PROTOCOLE-EXPERIMENTAL.md` à toute mesure.
0000000000000000000. **Mission V0.23 / V0.24 terminée (27/11)** — reprise : `~/experiments/REGISTRE-CHANTIERS.md`, puis
   `git -C ~/experiments/fygo-v023-integ show v023-rc1:NIGHT_REPORT_V023_V024.md` (10 décisions du propriétaire) :
   - candidate `v023-rc1` (A à E intégrés, tout désactivé) : à vérifier dans Firefox sur ordinateur et sur mobile (instance
     d'essai), puis fusion avec l'accord du propriétaire ;
   - Assistant : 88,3 % sur le jeu 13 (objectif 90 % non tenu) ; piste : mode « approfondi » qwen3.6, à valider sur un jeu 14
     neuf ;
   - outils de données : 91,4 % sur 65 scénarios. Correctifs proposés : couverture complète de la demande, pas de
     regroupement par une colonne d'identifiants. Ensuite, un 4e jeu neuf, ou l'abandon du planificateur par règles ;
   - livrables : essai avec le vrai modèle et Open WebUI ; campagne J6 de 14 jours, à lancer sur décision du propriétaire.
000000000000000000. **Mission V0.22 terminée (26/11)** — HANDOVER « Fin de mission V0.22 », NIGHT_REPORT_V022.md :
   - décisions : fusion de v022-rc1 (recommandée), outils de données, XLSX et PPTX, J5, durcissement des unités ;
   - observer : rc5 en usage réel, documents et web, fygo-watch (6 h 15), garder chaud ;
   - suite technique : jeu neuf pour la garde des chiffres, outil git en lecture seule, OCR, J5-a.
00000000000000000. **Mission V0.21 terminée (26/11)** — HANDOVER « Fin de mission V0.21 », `git show v021-rc1:NIGHT_REPORT_V021.md` :
   - décisions du propriétaire : fusion de v021-rc1, palier 5 rc5, documents et web dans le chat, minuteur fygo-watch ;
   - observer pendant 7 jours le garder chaud (VRAM, refus d'admission) et fygo-docs basculé ;
   - suite : outils de données (arguments déterministes), choix automatique de base, J4.
0000000000000000. **Mission V0.20 terminée (25/11, 22 h 45)** — HANDOVER « Fin de mission V0.20 », `git show v020-rc1:NIGHT_REPORT_V020.md` :
   - décisions du propriétaire : fusion de v020-rc1, bascule de fygo-docs, garder chaud, chantier suivant de l'Assistant (p95), J3 ;
   - observer pendant 7 jours `ubatch = 2048` (refus d'admission, VRAM) et les collectes du matin (attente DNS) ;
   - suivant de l'Assistant : budget de bout en bout de la revérification v2, indice de base dès la 1re recherche vide, validation sur un jeu n° 11 gelé.
000000000000000. **Reprise du 25/11 faite** (HANDOVER « Reprise après redémarrage, 25/11 ») : production saine ; anomalies mineures : veille au boot avant le DNS (16/56), bilan sur fenêtre vide ; décisions du 24/11 toujours en attente, plus le retrait de `fygo-surveillance-bilan.timer`.
00000000000000. ~~Reprise après l'arrêt du 24/11~~ (fait le 25/11) : vérifier les 5 services, `fygo doctor` et la surveillance (HANDOVER « Arrêt programmé ») ; aucune activation sans accord.
0000000000000. **V0.19 fusionnée le 24/11 (HANDOVER « Fusion V0.19 du 24/11 »)** ; suivre docs/FEUILLE-DE-ROUTE-QUOTIDIEN.md :
   - J1 : réduire les refus injustifiés de rc3 (§ 8 de docs/V020-ASSISTANT-JEU9.md sur `v020-lat`), puis valider sur
     un jeu n° 10 gelé avant la mesure ;
   - J1 : réindexer `fygo-docs` (périmée depuis le 18/11) ;
   - en attente du propriétaire : `v020-obs`, `ubatch = 2048`.
000000000000. **Mission de 12 h terminée le 24/11 vers 1 h 40** (NIGHT_REPORT_12H.md, HANDOVER « Mission de 12 h ») :
   - décisions du propriétaire, § 12 du rapport : fusion de `v019-rc2` (palier 1), sort de rc2 (p95 +5,8 s), `ubatch = 2048`,
     liens LMArena, grille tarifaire officielle, veille thermique ;
   - après fusion seulement : revérifier `release-check` sur main, routes `/api/surveillance/efficacite` et
     `/api/observatoire/qualite` ;
   - piste suivante de l'Assistant : réduire la latence de rc2 sur les jeux 1 à 8 consommés, valider sur un jeu n° 9 ;
   - aperçu `essai v019` (port 8098) à nettoyer une fois la décision prise.
00000000000. **Reprise après le 24/11 à 16 h — bilan de l'observation de 24 h de la surveillance** (HANDOVER, « Fusion V0.18 ») :
   - lire le dernier `var/reports/surveillance-bilan-*.md` (ou `python3 scripts/surveillance-bilan.py --heures 24`) ;
   - présenter : incidents, faux positifs probables, anomalies, ressources, passages manquants, propositions de seuils ;
   - ne rien modifier sans accord ; ntfy reste inactif ; retirer ensuite `fygo-surveillance-bilan.timer` (ponctuel) ;
   - vérifier aussi le passage de l'Observatoire du 24/11 vers 7 h 45 (premier avec le code V0.18 : migration de la
     colonne `obs_collects.diagnostic`, nouvelle règle d'échéance).
0000000000. **État au 23/11, 15 h 20** (HANDOVER, « Mission V0.18 ») :
   - V0.17 en production depuis le 23/11 à 14 h 16 (étiquette de retour arrière `prod-avant-v017`) ;
   - V0.18 prête : branche `v018`, étiquette `v018-rc1`, rapport `docs/V018-SURVEILLANCE.md` sur la branche ;
     fusion, minuteur de surveillance et ntfy : chacun sur accord distinct du propriétaire ;
   - contrôler le passage du minuteur de l'Observatoire du 24/11 vers 7 h 45 (`journalctl --user -u fygo-observatoire --since today`) ;
   - propositions suivantes : docs/V018-SURVEILLANCE.md § 10.
000000000. **État au 23/11** (HANDOVER, « Mission nocturne V0.16 + V0.17 ») :
   - V0.16 en production depuis le 22/11 à 23 h ;
   - minuteur `fygo-observatoire.timer` actif (7 h 40, `--dues`) : contrôler son premier passage du 23/11 ;
   - V0.17 prête : branche `v017`, étiquette `v017-rc1`, rapport `docs/V017-OBSERVATOIRE.md` sur la branche. Fusion
     seulement sur accord ;
   - restent ouverts :
     - jeton GitHub en lecture seule ;
     - grille tarifaire officielle saisie à la main ;
     - Copilot (aucune source lisible) ;
     - analyseurs LiveCodeBench, MMMU et LongBench (HTML ou JSON non documenté).
00000000. **Avant toute mission : règles d'économie du quota Claude**
   - Source : `git show v012:docs/V012-AUDIT-EFFICACITE.md`, § 4 et § 5.
   - Démarrer une session neuve.
   - Au plus 2 sous-agents.
   - Aucune surveillance répétée de la progression.
   - Diagnostic local avant tout passage GPU.
   - Budget par chantier ; plafond d'environ 300 appels par mission.
0000000. **V0.12 FUSIONNÉE sur main le 21/11 à 8 h 21 (palier 1)**. Surveillance pendant 24 h ; palier 2 seulement sur accord. Avant : V0.12 prête sur la branche `v012` (étiquette `v012-rc1`, inclut la V0.11), rien de fusionné.**
   - Décisions à obtenir : NIGHT_REPORT_V012.md § 5.
   - Après accord : docs/V012-DEPLOYMENT.md, paliers 0 à 5.
   - Priorités suivantes : docs/V012-ROADMAP.md.
     1. Mention serveur des lignes exclues par les outils de données.
     2. Fausses prémisses : contrôle serveur des chiffres de la question.
     3. File d'attente GPU des images.
000000. **V0.11 candidate : branche `v011`, étiquette `v011-rc1`, non fusionnée.**
   - Décisions : `git show v011-rc1:NIGHT_REPORT_V011.md` § A.
   - Procédure : `git show v011-rc1:docs/V011-DEPLOYMENT.md`.
   - L'identité web ne doit pas être activée avant cette fusion.
00000. **V0.10 fusionnée sur main le 20/11 à 14 h (palier 1)**. Contrôler pendant 24 h l'absence d'erreur `ui_error`
   (`python3 scripts/health-check.py`).
   - Palier 2 sur accord du propriétaire : palier 5 de l'Assistant, variables d'environnement de fygo-chat-adapter.
   - Retour arrière : étiquette `prod-avant-v010`.
0000. **Mission V0.10 (20/11)** : la release candidate est la branche `v010` (étiquette `v010-rc1`). Elle **inclut la V0.9**.
   - Décisions : `NIGHT_REPORT_V010.md` § 7. Plan par paliers : `docs/V010-DEPLOYMENT.md`. Il remplace l'ordre de fusion de la V0.9.
   - Restent ouverts (`docs/V010-ROADMAP.md`) :
     - relecteur des missions complaisant : lui donner les extraits sources, puis mesurer ;
     - CLARIFY à mesurer sur plus de questions ambiguës ;
     - y-doc-10 et y-doc-11 (récupération) ;
     - n-grammes sur la charge réelle de l'Assistant ;
     - `media_edit` et `mission_pause` à essayer dans le chat.
000. **Nuit du 19 au 20/11** : la release candidate V0.9 est la branche `v09` (étiquette `v09-rc1`).
   - Décisions et plan : `NIGHT_REPORT_V09.md` § 12 et 13. Après accord, suivre le plan palier par palier.
   - Chaque palier a son critère et son retour arrière.
   - Restent ouverts (§ 7 et 14 du rapport) :
     - x-abs-03 et x-multi-01 du jeu n° 3 ;
     - indexation web à placer dans une unité systemd ;
     - points d'arrêt des missions ;
     - page web de `fygo data` ;
     - contrôle de santé actif ;
     - décodage spéculatif (banc ADR-064) ;
     - limitation de débit des codes de connexion.
00. Soirée du 19/11 : reprendre depuis la branche `v09` (docs/RAPPORT-SOIREE-2026-11-19.md, § 8 et 9). Après décision :
    fusion de `v09` (contient `portail` et `fix-annulation`), redémarrage de fygo-ui ; contrôle `python3 scripts/health-check.py`.
0. Après décision :
   - fusion de `portail` (redémarrage de fygo-ui) et de `fix-annulation` ;
   - relancer `scripts/validate-v08-cancel.py` (rendre le second tour robuste : refaire la proposition si le modèle la
     redemande) ;
   - import : détecter les doublons entre fichiers de la boîte, et laisser un doublon dans la boîte ;
   - consigne « suppression » à mesurer (h12 : 2/5 en production, 4/5 avec P1–P4).
1. Observer en usage réel l'annulation de mission depuis le chat et un premier `fygo kb import` (non exercés en production).
2. Interface de dépôt de documents dans fygo-ui, sur la boîte `var/kb-inbox` (ADR-076). Commencer par l'authentification
   du navigateur auprès de fygo-ui.
3. Banc corrigé : budget de raisonnement propre aux modèles qui raisonnent, retrait des balises de code. Prévoir une
   nouvelle série de bancs. Puis banc à deux modèles simultanés (`concurrency_bench.py --mix`, à écrire).
4. Routage en mode conseil (E4) : pénalité de file = requêtes en cours × durée médiane mesurée (docs/ROUTAGE-V08.md).
5. Provenance des sorties d'outils entre étapes d'une mission (« blanchiment » entre outils, docs/VEILLE-V08.md).
6. Jeu figé V0.8, défaut h10 : le contrôle automatique attend une mission hors des dix dernières. Le corriger dans un
   **nouveau** jeu (le jeu figé ne se modifie pas).
7. Toujours ouverts : confusions d'entités (w-fren-06, w-prem-04, w-prem-01) ; recherche multi-bases pour les questions
   en français sur des documents anglais.

## Fait le 19/11 (ne pas refaire)
- Prototype `fygo data` (analyse de données vérifiable, branche `donnees` du clone ~/experiments/fygo-donnees, non fusionné) :
  suites possibles = outil du chat avec confirmation, page web en lecture seule (docs/DONNEES.md § 9).
- Journalisation des propositions du chat (en production depuis 12 h 17).
- Identité signée des scripts et sécurité vérifiée hors production.
- Premier passage des minuteries de veille observé (6 h 15 : terminé).
- `run_python` avec plafond mémoire (branche v08).
- Outils de chat `mission_history`, `mission_cancel`, `docspace_inventory` (branche v08).

## Rappels
- V0.7.0 reste la version stable ; la V0.8 est sur la branche `v08`, non publiée.
- Une mise à jour ne se propose que sur un verdict « gain mesuré » de `fygo intel compare` (ADR-064).
