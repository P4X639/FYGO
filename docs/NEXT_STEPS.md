# NEXT_STEPS — mis à jour le 2026-11-18 (journée, suite du chantier Intelligence & Optimization)

## Propriétaire
0. **Audit RAG / FYGO Assistant (docs/AUDIT-RAG.md, section 5)** : choisir les corrections à engager (P1 conclusion forcée et signal « rien trouvé », P2 choix de la base, P3 renvois, P4 fausses prémisses). Rien n'est modifié avant cette décision.
1. Relire la page « Découvrir FYGO » (http://127.0.0.1:8090/dashboard/decouvrir) : textes de présentation, FAQ ; renseigner
   au besoin `[project] git_remote` / `license` dans fygo.toml (information seulement, rien n'est publié).
2. Essayer « Demander à FYGO » depuis une page de veille, connecté à Open WebUI : la question arrive préremplie, il
   reste à l'envoyer. Pour interroger la veille dans le chat : `@veille-ia votre question`.
3. Décisions (HANDOVER.md, 16) : télécharger llama.cpp b12499 et l'image Open WebUI v0.13.4-slim pour les mesurer à côté de la
   production ; runtime ROCm en espace utilisateur (docs/ROCM-ANALYSE.md) ; relecture des sources et des pondérations.

## Prochain agent (dans l'ordre)
0. Après décision du propriétaire sur l'audit : corrections ciblées P1 à P4 hors production (variante de chat/assistant.py et de la consigne RAG), mesurées sur evals/audit_set.json (sans réglage dessus), v1/v2 et evals/rag_negatives.json ; ne pas lancer de banc sur gpt-oss-20b pendant les essais du propriétaire.
1. Observer l'exécution planifiée du 19/11 (6 h 15 / 7 h) avec la nouvelle phase « base » (`python3 -m fygo intel status`) ;
   vérifier que la base veille-ia ne fait qu'ajouter les nouveautés (incrémental).
2. RAG : requête bilingue intégrée en option **désactivée** (ADR-067, docs/RAG-BILINGUE.md). Récupération v2 +11/−1 (p = 0,006), v1 40/40 ; garanties vérifiées. **En attente du propriétaire** : activation, selon les conditions de docs/BENCHMARKS.md ; correctif proposé pour les réponses sans renvoi (une regénération). Chantier distinct : 22 fausses abstentions sur 160.
3. Banc complet de qwen3.6-35b-a3b (référence pour le second modèle en service).
4. Si accord : `fygo intel candidate` sur b12499, puis sur un build ROCm ; résultat lié aux recommandations.
5. Mesurer l'utilité de la veille sur quelques jours : part d'éléments gardés / ignorés ; ajuster les intérêts par défaut.

## Rappels
- V0.7.0 reste la version stable ; V0.8 en développement, non publiée sans accord.
- Une mise à jour ne se propose que sur un verdict « gain mesuré » de `fygo intel compare` (ADR-064).
