# NEXT_STEPS — mis à jour le 2026-11-17 à 12 h 40 (mission V0.7 : intégration, orchestration, expérience utilisateur)

## Propriétaire
1. **FYGO Chat** : se connecter sur http://127.0.0.1:8092 avec `var/openwebui/admin-credentials`, changer le mot de passe,
   supprimer le fichier. Essayer « FYGO Assistant » (sélecteur de modèles) : « que peux-tu faire ? », « anonymise ce texte… »,
   « exécute le pipeline extraction-json sur… », « confie aux agents : écris note.md… » puis « oui ».
2. Ouvrir http://127.0.0.1:8090/dashboard : sections « RAG », « Chat », colonne « Contrôles des livrables » des missions.
3. Décider : statut des missions n°14, 19 et 21 (`done` d'origine, contrôles en échec a posteriori — docs/BENCHMARKS.md, V0.7) ;
   promotion de `discovery-score` et `tools-by-role` ; fournisseurs distants réels ou non (aujourd'hui : aucun, budget 0 €) ;
   suite de FYGO Creative.

## Prochain agent (dans l'ordre)
1. Qualité des missions : les contrôles indépendants existent (ADR-054). Mesurer leur effet sur une suite : trois tâches
   `agentic_long` à consignes vérifiables (fichier nommé, nombre d'éléments, renvois exigés), avant / après, une mesure.
   Choisir le juge de la confrontation phrase / extrait par la vitesse (16,8 s par phrase aujourd'hui).
2. FYGO Assistant : faire tourner les missions lancées depuis le chat hors du processus de l'adaptateur (unité
   `systemd-run --user` par mission) pour qu'un redémarrage ne les interrompe pas ; afficher la progression dans le chat.
3. Recherche Web et génération d'image depuis l'assistant : aujourd'hui par mission seulement ; à ouvrir sous Guardian
   (rôle `chat` sans `net` : décision du propriétaire, ou passage obligé par une mission confirmée).
4. Chat : ajout de documents sous validation (dépôt → `fygo kb add` après accord) ; cases à cocher pour les bases ; exporter la
   consigne RAG depuis le noyau ; couper l'accès sortant du conteneur au niveau réseau ; vérifier la première sauvegarde
   nocturne `chat.backup`.
5. FYGO Creative vers la V0.3 (secondaire, sans gêner le LLM) : arbitrage mémoire GPU, image → image et agrandissement
   (sd.cpp), puis ComfyUI en service séparé pour la vidéo (docs/CREATIVE.md).
6. Métrique RAG au niveau de l'extrait ; anonymisation des noms propres ; reste de docs/ROADMAP.md.

## Questions ouvertes pour le propriétaire
- Voir HANDOVER.md, « En attente du propriétaire ».
