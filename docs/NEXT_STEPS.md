# NEXT_STEPS — mis à jour le 2026-11-19 à 16 h (mission autonome V0.8 ; NIGHT_REPORT.md)

## Propriétaire (décisions, par ordre d'intérêt)
1. **Fusionner la branche `v08`** puis redémarrer `fygo-chat-adapter` et `fygo-ui`. Procédure et retour arrière :
   NIGHT_REPORT.md § 9 ; contenu : docs/V08.md.
2. **Activer l'identité par compte en votre présence** :
   - `python3 scripts/identite-preflight.py --email VOTRE_COURRIEL` (lecture seule, montre le diff de fygo.toml) ;
   - procédure § 0 bis de docs/PROTOCOLE-TEST-OPENWEBUI.md ;
   - ensuite, compte de test et protocole T1–T4 / R1–R5.
3. **Palier 5 (P1–P4 + libellés)** : 10 → 32 / 35 sur le jeu n° 3. Palier 4 : à activer avec le palier 5.
4. Téléchargement de llama.cpp b12532 pour une mesure candidate, MTP compris (docs/VEILLE-V08.md, pistes 1 et 2).
5. Réindexation sur base parallèle pour la récupération contextuelle (piste 4).

## Prochain agent (dans l'ordre)
1. Après la fusion : `python3 -m chat.validate_assistant` sur le service réel, puis
   `python3 evals/assistant_v08_run.py --code . --label prod`.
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
