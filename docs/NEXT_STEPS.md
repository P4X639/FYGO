# NEXT_STEPS — par ordre de priorité

## Propriétaire
1. Trancher l'expérience `discovery-score` (HANDOVER.md).
2. Regarder l'interface dans un navigateur : http://127.0.0.1:8090.
3. Facultatif : étudier une réservation de VRAM plus faible au BIOS (ADR-019).

## Prochain agent
1. **Fiabiliser la mesure agentique** : répéter chaque modèle trois fois, passer à 30 tâches
   ou plus (ajouter dans `evals/build_agentic.py`, toujours avec solution de référence),
   séparer un jeu de réglage et un jeu de contrôle. Tant que ±1 tâche est du bruit, ni le
   routage fin ni Evolution ne peuvent s'appuyer dessus.
2. **Brancher Evolution sur cette métrique** : permettre à un clone d'expérience
   d'utiliser le service et la clé du dépôt principal (aujourd'hui son `var/` est vide),
   puis rejouer ADR-023 comme expérience mesurée avant/après.
3. **Appels d'outils mal formés de gpt-oss-20b** : essayer un outil d'écriture par blocs
   ou un encodage du contenu ; mesurer sur a5.
4. **Borner le raisonnement** (`--reasoning-budget`) et mesurer l'effet sur les réponses
   vides, le score et la durée.
5. **Recherche web** : SearXNG en conteneur Podman rootless, outil `web_search` pour le
   rôle chercheur (Podman est validé ; licence AGPL : service séparé non modifié).
6. **Interopérabilité** : serveur MCP exposant mémoire et missions ; diffusion
   progressive réelle dans la passerelle.
7. Vérifier le lancement automatique des services après un redémarrage de la machine.
8. Pistes de débit non explorées : variantes MTP, décodage spéculatif (`eagle3-*`),
   requêtes parallèles (`--parallel`), Qwen3.6-35B en Q6 ou Q8 (la VRAM le permet).

## Questions ouvertes pour le propriétaire
- Des points d'accès distants (modèles payants) sont-ils souhaités ? Aucun n'est configuré.
- L'image communautaire ROCm (6 Go, licence non indiquée) peut-elle rester, ou faut-il la supprimer ?
