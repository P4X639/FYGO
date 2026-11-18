# NEXT_STEPS — mis à jour le 2026-11-19 (fin de la mission nocturne du 18 au 19/11 ; NIGHT_REPORT.md)

## Propriétaire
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
0. **Collision de renvois** (docs/CORRECTIONS-P1-P4.md § 8) : renvois « SKILL.md #2/2 » ambigus entre fichiers homonymes →
   libellé avec chemin relatif ou identifiant d'extrait ; mesurer sur le jeu de développement, puis UNE fois sur un
   nouveau jeu indépendant n° 3 (le n° 2 est désormais consulté).
1. Recherche multi-bases de l'Assistant pour les questions sur des documents anglais (w-fren-04 / 05) ; confusion d'entités
   (w-fren-06) : étudier une consigne « nommer l'entité demandée ».
2. Mesurer P1 + P2 + P3 sans P4 (non mesuré cette nuit).
3. Missions : `run_python` sans limite mémoire (prlimit) ; outil Assistant `docspace_inventory` en lecture (proposition).
4. Observer l'exécution planifiée du 19/11 (6 h 15 / 7 h) — premier passage des minuteries avec le code de la nuit.
5. RAG bilingue (ADR-067), banc qwen3.6, utilité de la veille : inchangés depuis le 18/11.

## Rappels
- V0.7.0 reste la version stable ; V0.8 en développement, non publiée sans accord.
- Une mise à jour ne se propose que sur un verdict « gain mesuré » de `fygo intel compare` (ADR-064).
