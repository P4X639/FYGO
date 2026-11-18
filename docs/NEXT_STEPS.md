# NEXT_STEPS — mis à jour le 2026-11-18 (journée, suite du chantier Intelligence & Optimization)

## Propriétaire
1. Relire la page « Découvrir FYGO » (http://127.0.0.1:8090/dashboard/decouvrir) : textes de présentation, FAQ ; renseigner
   au besoin `[project] git_remote` / `license` dans fygo.toml (information seulement, rien n'est publié).
2. Essayer « Demander à FYGO » depuis une page de veille, connecté à Open WebUI : la question arrive préremplie, il
   reste à l'envoyer. Pour interroger la veille dans le chat : `@veille-ia votre question`.
3. Décisions (HANDOVER.md, 16) : télécharger llama.cpp b12499 et l'image Open WebUI v0.13.4-slim pour les mesurer à côté de la
   production ; runtime ROCm en espace utilisateur (docs/ROCM-ANALYSE.md) ; relecture des sources et des pondérations.

## Prochain agent (dans l'ordre)
1. Observer l'exécution planifiée du 19/11 (6 h 15 / 7 h) avec la nouvelle phase « base » (`python3 -m fygo intel status`) ;
   vérifier que la base veille-ia ne fait qu'ajouter les nouveautés (incrémental).
2. RAG : production conservée ; sélection des bases (7 méthodes) et taille du pool (24 à 80) comparées, aucune adoptée (docs/BENCHMARKS.md). Cause principale mesurée : recherche translinguistique (questions en français, documents en anglais) sur ia-recherche et inference-locale, plus que fygo-docs. Piste : requête doublée en anglais ou modèle d'embedding multilingue, mesurée sur v1 et v2.
3. Banc complet de qwen3.6-35b-a3b (référence pour le second modèle en service).
4. Si accord : `fygo intel candidate` sur b12499, puis sur un build ROCm ; résultat lié aux recommandations.
5. Mesurer l'utilité de la veille sur quelques jours : part d'éléments gardés / ignorés ; ajuster les intérêts par défaut.

## Rappels
- V0.7.0 reste la version stable ; V0.8 en développement, non publiée sans accord.
- Une mise à jour ne se propose que sur un verdict « gain mesuré » de `fygo intel compare` (ADR-064).
