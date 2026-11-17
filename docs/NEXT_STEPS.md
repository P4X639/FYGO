# NEXT_STEPS — mis à jour le 2026-11-17 à 8 h 55 (préversion V0.2 livrée, extension Creative, prototype FYGO Chat validé)

## Propriétaire
1. Lire `NIGHT_REPORT.md`, puis ouvrir http://127.0.0.1:8090/dashboard (sections V0.2).
2. Décider : promotion de `discovery-score` et `tools-by-role` ; fournisseurs distants réels ou non ; suite de FYGO Creative.
3. Relire un livrable de mission multi-agents (`var/workspace/mission-13/rapport.md`) pour juger du niveau réel.

4. **FYGO Chat** : lire docs/CHAT.md (captures dans docs/img/chat/), puis décider la mise en service (section 7 : deux commandes, création de votre compte, fermeture des inscriptions).

## Prochain agent (dans l'ordre)
1. Qualité des rapports de mission : la tuyauterie est corrigée (renvois transmis et rétablis, missions n°16 et 18) ; restent
   la tenue des consignes par le rédacteur (nom de fichier, nombre de recommandations) et les erreurs du relecteur. Ne plus
   corriger au coup par coup : en faire trois tâches de la suite `agentic_long` avec contrôle automatique, puis mesurer.
2. FYGO Creative vers la V0.3 : arbitrage mémoire avec llama-server, image → image et agrandissement (sd.cpp les
   propose), mesure de la mémoire GPU par le dashboard pendant une génération, puis ComfyUI en service séparé pour la vidéo.
3. Métrique RAG au niveau de l'extrait ; anonymisation des noms propres.
4. Mesurer l'apport de `panel` sur une suite ; mesurer `models_max = 4` sous charge.
5. FYGO Chat, si le propriétaire l'adopte : inclure `var/openwebui/data` dans la sauvegarde ; cases à cocher pour les bases (fonction « filtre » d'Open WebUI) ; brancher le serveur MCP de FYGO pour les agents, la recherche web et Creative ; ajout de documents sous validation ; exporter la consigne de réponse depuis le noyau pour ne plus la recopier.
6. Reste de docs/ROADMAP.md.

## Questions ouvertes pour le propriétaire
- Voir HANDOVER.md, « En attente du propriétaire » (points 1 à 7).
