---
name: extraction-donnees-structurees
description: Extrait des données structurées d'un texte - dates, montants, pourcentages, adresses, paires clé-valeur - et valide ou répare une sortie JSON de modèle. À utiliser pour transformer un texte libre en JSON ou pour vérifier qu'une réponse est un JSON valide.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-stages: "pre post validate"
  fygo-keywords: "extraire, extraction, json, données structurées, valider json, montants, dates"
---

# Extraction de données structurées

Deux modes (paramètre `mode`) :
- `entities` (défaut) : rend un JSON listant dates, montants, pourcentages, courriels, adresses web et paires « clé : valeur » trouvés dans le texte.
- `json` : isole le premier objet ou tableau JSON d'une réponse de modèle (balises de code retirées), le valide et le rend sous forme canonique.
  `required` (liste de clés) fait échouer la validation si une clé manque. En cas d'échec le texte est rendu inchangé et `rapport.valide` vaut `false`.

Quand tu produis toi-même du JSON : uniquement l'objet, sans commentaire autour, guillemets doubles, pas de virgule finale.
