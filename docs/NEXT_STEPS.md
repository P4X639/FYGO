# NEXT_STEPS — mis à jour le 2026-11-19 à 16 h (mission autonome V0.8 ; NIGHT_REPORT.md)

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
- Journalisation des propositions du chat (en production depuis 12 h 17).
- Identité signée des scripts et sécurité vérifiée hors production.
- Premier passage des minuteries de veille observé (6 h 15 : terminé).
- `run_python` avec plafond mémoire (branche v08).
- Outils de chat `mission_history`, `mission_cancel`, `docspace_inventory` (branche v08).

## Rappels
- V0.7.0 reste la version stable ; la V0.8 est sur la branche `v08`, non publiée.
- Une mise à jour ne se propose que sur un verdict « gain mesuré » de `fygo intel compare` (ADR-064).
