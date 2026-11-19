# NEXT_STEPS — mis à jour le 2026-11-19 à midi (journée du 19/11 ; docs/CORRECTIONS-P1-P4.md § 9)

## Propriétaire
0. Mise en service : **paliers 1 à 3 faits le 19/11** (journal dans docs/MISE-EN-SERVICE.md). Décider des paliers 4 et 5.
   - Jeu de validation n° 3 : P1–P4 + libellés 32 / 35 (production 10), 0 hallucination, +4,3 s médians.
   - Chaque correction P1 à P4 a un effet propre (ablation, § 9) ; les libellés n'agissent qu'avec P1–P4.
   - Pour `chat.validate` (via Open WebUI) : créer le compte de test (`python3 -I scripts/openwebui-test-account.py create`).
1. Outils de chat proposés (docs/AUDIT-CHAT-CLI.md) : `mission_history`, `mission_cancel`, `docspace_inventory`.

## Propriétaire (rappels du 19/11 matin)
0. **Lire NIGHT_REPORT.md**, section 8 (propositions de mise en production) — rien n'est activé ni redémarré.
   - Assistant P1–P4 complet : 9 → 22 / 35 sur le jeu indépendant n° 2 (p = 0,002), confirmé sur deux jeux ; +5,6 s
     médians ; hallucinations non réduites. P1 / P2 seuls : pas de gain significatif (recommandation « P1 + P2 d'abord »
     abandonnée). RAG expérimental : ne pas déployer.
   - Missions persistantes, routage explicable, espace documentaire, section Exploitation du dashboard : code sur `main`,
     actif dans les services au prochain redémarrage seulement (à décider).
1. Relire la page « Découvrir FYGO » ; essayer « Demander à FYGO » (inchangé depuis le 18/11).
2. Décisions d'expérimentation (docs/VEILLE-EXPERIMENTATIONS.md) : llama.cpp b12511, Open WebUI v0.13.4, ROCm utilisateur,
   routage en mode conseil — chacune demande un téléchargement ou une activation.

## Prochain agent (dans l'ordre)
- ~~Journaliser l'événement `tool` des propositions réussies du chat~~ : fait le 19/11 (code + 4 tests), en production
  depuis 12 h 17, vérifié en réel (propositions de mission et de reprise ; image non exercée).
- Compte de test Open WebUI **suspendu** : séparation des droits non garantie (docs/PROTOCOLE-TEST-OPENWEBUI.md § 0).
  Identité signée des scripts : faite (3 points d'appel). Sécurité vérifiée hors production. Sur accord explicite et
  courriel du propriétaire : activation (procédure § 0 bis), puis protocole du compte de test.
0. ~~Collision de renvois~~ : fait le 19/11 (ADR-073, mesuré sur le jeu n° 3, désormais consulté ; un jeu n° 4 sera
   nécessaire pour toute nouvelle validation).
0b. Confusions d'entités proches (w-fren-06 Lemonade / routeur, w-prem-04 communicate / run, w-prem-01 chat / Web) :
   échec commun aux 7 configurations, non détecté par P4.
1. Recherche multi-bases de l'Assistant pour les questions sur des documents anglais (w-fren-04 / 05) ; confusion d'entités
   (w-fren-06) : étudier une consigne « nommer l'entité demandée ».
2. ~~Mesurer chaque correction séparément~~ : fait (ablation, § 9).
3. Missions : `run_python` sans limite mémoire (prlimit) ; outil Assistant `docspace_inventory` en lecture (proposition).
4. Observer l'exécution planifiée du 19/11 (6 h 15 / 7 h) — premier passage des minuteries avec le code de la nuit.
5. RAG bilingue (ADR-067), banc qwen3.6, utilité de la veille : inchangés depuis le 18/11.

## Rappels
- V0.7.0 reste la version stable ; V0.8 en développement, non publiée sans accord.
- Une mise à jour ne se propose que sur un verdict « gain mesuré » de `fygo intel compare` (ADR-064).
