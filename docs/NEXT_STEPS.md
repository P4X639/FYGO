# NEXT_STEPS — par ordre de priorité (mis à jour le 2026-11-16, directive V1.2)

## Propriétaire
1. Trancher l'expérience `discovery-score` (remesurée « eligible », non promue — HANDOVER.md).
2. Regarder l'interface dans un navigateur : http://127.0.0.1:8090 (cliquer une mission).
3. Facultatif : étudier une réservation de VRAM plus faible au BIOS (ADR-019) — non touché.

## Prochain agent
1. **Améliorer la boucle d'agent sur la suite longue** (21 à 36 % de réussite, BENCHMARKS.md).
   Pistes tirées des échecs : outil d'édition partielle ou `apply_patch` (les modèles gpt-oss
   en écrivent le format spontanément) ; contrôle final « les fichiers demandés existent-ils ? » ;
   relecture de la consigne avant de conclure. Chaque piste = une expérience Evolution mesurée
   avec `fygo eval MODELE --suite agentic_long` (80 min par modèle pour 2 essais).
2. **Juger chaque changement de la boucle d'agent comme expérience Evolution** :
   `evolve propose`, puis `evolve measure NOM --metric "python3 evals/metric.py gpt-oss-20b controle 2"`.
   Premier candidat : borner le raisonnement (`--reasoning-budget`).
3. **Relecteur** : vérifier en mission réelle qu'il ouvre bien un livrable (consigne ajoutée
   après la mission n°7, où il avait validé sans rien lire).
4. Décodage spéculatif : options `--spec-draft-*` (synthèse de la mission n°7) — non essayé. (b12430 mesuré le 16/11 : aucun gain, pas de bascule.)
5. Missions : le recoupement Web cite parfois la source d'origine (circulaire, mission n°11) ; les tests écrits par l'agent ne couvrent pas toute la demande (mission n°9) ; le planificateur multiplie les recherches en mémoire (11 pour un plan). Lire les résultats de `fygo-eval-long2` (`var/eval-long2-*.json`).
6. **Ingestion** : essayer un DOCX réel et un PDF numérisé ; relire les licences des modèles de Docling (ADR-040).
7. **Mission réelle sur dépôt** (`--repo`, ADR-038) : jamais faite avec un vrai modèle. Prendre un petit projet à tests (par exemple `evals/long/c2/files`).
7 ter. **Premier `evolve develop` réel** (ADR-039) : proposer une petite expérience sur le code de FYGO OS, la faire développer par les modèles locaux, mesurer ; ne pas promouvoir sans le propriétaire.
7 bis. Exercer `fygo mission --resume N` sur une vraie interruption (tuer le processus au milieu) ; étapes indépendantes en parallèle.
8 bis. Mémoire : le balayage vectoriel coûte 18 µs par morceau (mesuré) ; au-delà d'environ 5 000 morceaux, évaluer sqlite-vec (vérifier d'abord que le sqlite3 de Python charge les extensions).
8. Vérifier le lancement automatique des services et des minuteries après un redémarrage.
9. Passerelle : pas de second essai en diffusion progressive (les jetons, eux, sont comptés depuis le 16/11).
10. Débit : Qwen3.6-35B en Q6 ou Q8, `parallel = 2` avec contexte doublé.

## Questions ouvertes pour le propriétaire
- Des points d'accès distants (modèles payants) sont-ils souhaités ? Aucun n'est configuré.
- L'image ROCm (6 Go, licence non indiquée) est conservée sans redistribution, comme demandé.
