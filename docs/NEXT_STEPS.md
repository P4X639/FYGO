# NEXT_STEPS — mis à jour le 2026-11-20 à 14 h 20 (V0.10 fusionnée, palier 1) ; avant : 13 h 45 (mission V0.10, release candidate `v010-rc1` ; NIGHT_REPORT_V010.md sur la branche v010)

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
000000. **V0.11 prête sur la branche `v011` (étiquette `v011-rc1`), rien fusionné**.
   - Décisions à obtenir : NIGHT_REPORT_V011.md § A.
   - Après accord : docs/V011-DEPLOYMENT.md, paliers 0 à 4.
   - Ne pas activer l'identité web avant la fusion (faille `--resume` corrigée sur la branche seulement).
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
