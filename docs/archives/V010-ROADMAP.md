<!-- statut: historique ; remplacé par docs/V1.0-FEUILLE-DE-ROUTE.md ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# FYGO OS — étapes suivantes après la V0.10 (rien de ceci n'est fait)

Classement : d'abord ce qui rend la plateforme plus fiable et plus simple, ensuite les capacités nouvelles.

## Court terme (après décision du propriétaire, sans téléchargement)

1. **Déployer par paliers** la V0.9 puis la V0.10 (docs/V010-DEPLOYMENT.md), avec la mesure prévue à chaque palier.
2. **Assistant** :
   - activer le palier 5 avec le correctif des réponses vides ;
   - n'activer les candidats V0.10 (précision, élargissement, réparation des renvois) que si leur gain est confirmé
     (docs/V010-BENCHMARKS.md) ;
   - restent ouverts : récupération manquée sur des extraits rares (y-doc-11) ; ambiguïtés sans pronom (« Quelle
     commande faut-il lancer ? »), que l'heuristique ne détecte pas.
3. **Missions** :
   - retirer `net` au vérificateur quand la mission a des données : **fait** au niveau de Guardian en V0.10 ;
   - relecteur trop complaisant (cas réel n° 1 : deux erreurs factuelles acceptées) : lui donner les extraits sources
     et une liste de contrôle ;
   - une étape en échec (HTTP 500 du serveur d'inférence) ne doit pas laisser la mission « terminée ».
4. **Édition d'images** : mesurer `media_edit` dans le chat sur une instance d'essai, avec le vrai modèle, avant toute activation.
5. **Décodage spéculatif n-grammes** : banc sur la charge réelle de l'Assistant (invites RAG longues), puis option par modèle.

## Moyen terme (téléchargements à autoriser)

| Proposition | Taille | Licence | Pourquoi |
|---|---|---|---|
| FLUX.2 klein 4B (édition guidée par instructions) | ≈ 2,9 Go | Apache-2.0 | « remplace le mouton par une chèvre » : impossible avec Z-Image Turbo |
| Real-ESRGAN x4plus | 64 Mo | BSD-3 | vrai agrandissement par IA (aujourd'hui : Lanczos + raffinement) |
| Tête MTP de Qwen3.6-35B-A3B | à vérifier | Apache-2.0 | décodage spéculatif natif (fiche « haute » de la veille) |
| llama.cpp b12556 | ≈ 50 Mo | MIT | correctifs et performances ; banc avant / après sur la même machine |

## Plus tard

- Segmentation d'objet pour les masques d'édition (aujourd'hui : zones rectangulaires nommées).
- Audio (transcription locale) : aucune brique installée ; à étudier dans la veille.
- Page web de `fygo data`, sur le modèle de `/import` (dépôt, analyse, rapport).
- Dashboard dynamique : relier la matrice de capacités (docs/V010-FEATURES.md) aux données réelles.
