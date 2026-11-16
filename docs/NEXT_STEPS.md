# NEXT_STEPS — par ordre de priorité (mis à jour le 2026-11-15, session 3)

## Propriétaire
1. Trancher l'expérience `discovery-score` (remesurée « eligible », non promue — HANDOVER.md).
2. Regarder l'interface dans un navigateur : http://127.0.0.1:8090 (cliquer une mission).
3. Dire si la recherche web par moteurs publics convient pour vos missions (SECURITY.md),
   ou s'il faut la couper par défaut.
4. Facultatif : étudier une réservation de VRAM plus faible au BIOS (ADR-019) — non touché.

## Prochain agent
1. **Durcir la suite agentique** : elle plafonne vers 90 % et ne départage pas les modèles
   (BENCHMARKS.md). Ajouter des tâches longues (plusieurs fichiers, plus de 20 appels
   d'outils, reprise d'un projet existant) — c'est là que gpt-oss-120b doit prouver son intérêt.
2. **Juger chaque changement de la boucle d'agent comme expérience Evolution** :
   `evolve propose`, puis `evolve measure NOM --metric "python3 evals/metric.py gpt-oss-20b controle 2"`.
   Premier candidat : borner le raisonnement (`--reasoning-budget`).
3. **Relecteur indépendant** : vérifier en mission réelle que le juge n'a écrit aucune étape
   (corrigé après la mission n°6, couvert par les tests seulement).
4. **Chercheur outillé** : mission réelle utilisant `web_search` puis `web_fetch` ;
   remplacer le nettoyage HTML par expressions régulières par une extraction plus propre.
5. **Passerelle** : la diffusion progressive est réelle (relais SSE) mais sans second essai ni comptage des jetons ; à compléter si un client en a besoin.
6. **MCP** : brancher un vrai client (Claude Code) et consigner le résultat ; envisager
   un transport HTTP local si plusieurs clients.
7. Vérifier le lancement automatique des trois services après un redémarrage de la machine.
8. Suite agentique : viser 30 tâches et plus, dont des tâches à gros fichiers et des
   tâches de recherche web ; trois répétitions.
9. Débit : décodage spéculatif, Qwen3.6-35B en Q6 ou Q8 (la VRAM le permet), effet de
   `parallel = 2` avec un contexte doublé.

## Questions ouvertes pour le propriétaire
- Des points d'accès distants (modèles payants) sont-ils souhaités ? Aucun n'est configuré.
- L'image ROCm (6 Go, licence non indiquée) est conservée sans redistribution, comme demandé.
