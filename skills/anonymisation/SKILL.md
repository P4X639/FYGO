---
name: anonymisation
description: Masque les données personnelles d'un texte avant son envoi à un modèle - adresses électroniques, téléphones, IBAN, adresses IP, numéros de carte, numéros de sécurité sociale, noms fournis. À utiliser en prétraitement quand le texte contient des données personnelles ou confidentielles.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-stages: "pre"
  fygo-keywords: "anonymiser, anonymisation, données personnelles, rgpd, confidentiel, masquer"
  fygo-inject: "false"
---

# Anonymisation

Script de prétraitement. Chaque valeur détectée est remplacée par un jeton stable (`[EMAIL_1]`, `[TEL_1]`, …) :
la même valeur reçoit toujours le même jeton, ce qui garde le texte exploitable.
La table de correspondance est rendue dans le champ `private`, qui n'est **jamais journalisé** ; elle
permet au pipeline de rétablir les valeurs dans la réponse finale (`restore`).

Paramètres : `names` (liste de noms à masquer), `restore` (table jeton → valeur : opération inverse).
Limite : détection par motifs ; un nom de personne non fourni dans `names` n'est pas détecté.
