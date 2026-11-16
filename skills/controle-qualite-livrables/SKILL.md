---
name: controle-qualite-livrables
description: Contrôle la qualité d'un livrable avant remise - longueur, sections attendues, restes de brouillon, artefacts de modèle, blocs de code non fermés, liens vides, paragraphes répétés, langue. À utiliser en dernière étape de validation de tout document produit.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-stages: "validate"
  fygo-keywords: "qualité, contrôle qualité, livrable, validation, relecture finale"
  fygo-roles: "reviewer verifier supervisor tester"
---

# Contrôle qualité des livrables

Avant de valider un livrable, vérifie dans l'ordre : il répond à la demande entière (relis la consigne point par point) ;
il ne contient ni reste de brouillon ni artefact ; ses chiffres sont sourcés ; sa longueur respecte la limite demandée.
Un livrable qui échoue à un contrôle bloquant est renvoyé à son auteur avec la liste précise des défauts.

Le script applique les contrôles mécaniques. Paramètres : `min_words`, `max_words`, `sections` (titres attendus),
`lang` (`fr` : vérifie que le texte est bien en français). Le texte est rendu inchangé ; le verdict est dans le rapport.
