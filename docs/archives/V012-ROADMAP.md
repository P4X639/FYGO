<!-- statut: historique ; remplacé par docs/V1.0-FEUILLE-DE-ROUTE.md ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# FYGO OS — feuille de route après la V0.12 (par utilité réelle mesurée)

## Les trois améliorations prioritaires suivantes

1. **Mettre en service ce qui est déjà prouvé.** Ce gain dépend seulement de décisions du propriétaire.
   - Fusionner `v012-rc1` (palier 1) : correctifs de sécurité, réparation du bloc de documentation ignoré par gpt-oss,
     mise en veille des modèles rétablie, import guidé, données, portail.
   - Puis activer le palier 5 de l'Assistant : +50 points de réponses justes sur 95 questions neuves, deux modèles, trois
     jeux.
2. **Fausses prémisses et questions à deux volets.** Ce sont les échecs qui restent au palier 5 : environ 3 questions
   sur 32. Les candidats « recherche plus large » sont mesurés et rejetés ; il faut autre chose.
   - Vérifier, côté serveur, toute valeur chiffrée de la question contre l'extrait trouvé avant de répondre.
   - Exiger un renvoi par volet.
   - Faire un jeu dédié d'au moins 40 questions, construit avant le développement.
3. **Mémoire GPU pilotée.**
   - Le correctif `/slots` rend la veille effective.
   - L'étape suivante est la file d'attente des générations d'image, puis l'exécution réelle des déchargements proposés.
     Cette exécution demande une décision du propriétaire avant même le développement.
   - À mesurer sur la vraie charge après fusion : `fygo resources etat`, refus d'image par jour.

## Ensuite

| Sujet | État V0.12 | Prochaine étape | Condition |
|---|---|---|---|
| Mémoire de conversation | prototype : 7/8 contre 3,5/8 sur un banc fabriqué | conversations réelles ; décider si ce que l'utilisateur a dit prime sur la documentation | accord avant tout essai sur de vraies conversations |
| Édition d'images | remplacer une zone pleine : réussi ; ajouter dans le ciel ou la mer, retirer, changer de style : échec | modèle d'édition guidée (FLUX.2 klein) et agrandissement réel (Real-ESRGAN) | téléchargements à autoriser |
| Outils de données dans le chat | 880/880 en ligne de commande ; dans le chat, outils 3/3 mais chiffres faux sans avertissement (§ 7 bis) | mention serveur des lignes exclues et de la règle appliquée, puis remesure, puis essai sur un fichier du propriétaire | développement, puis accord |
| Import documentaire | 18/18, navigateur 10/10 | OCR des PDF scannés (proposé, non installé) ; formats anciens .doc / .xls | accord pour un moteur OCR |
| Missions | plan avant exécution, SIGKILL 180/180, cloisonnement web | `[missions] plan_confirmation = true` ; constat d'effet au-delà de `fs_write` et `fs_edit` | décision du propriétaire |
| Identité web multi-comptes | correctifs prêts (V0.11 + V0.12) | activer seulement après la fusion | fusion préalable |
| Lien de retour depuis Open WebUI | étudié (bannière `WEBUI_BANNERS`) | une ligne + redémarrage de fygo-chat | accord |
| llama.cpp récent (b1255x) | b12430 : aucun gain le 18/11 | procédure candidate isolée | téléchargement à autoriser |

## Abandonné, sur mesure

- **Second regard, garde anti-boucle, élargissement de recherche, réparation des renvois, précision automatique.** Aucun
  gain sur 63 à 95 questions.
- **Décodage spéculatif n-grammes.** Aucun gain de latence de bout en bout dans l'Assistant.
- **Arrêt « preuve insuffisante » fondé sur le score de reclassement.** Le score vaut 1,0 même sans réponse (V0.11).
