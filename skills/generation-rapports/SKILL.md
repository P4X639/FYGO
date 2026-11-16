---
name: generation-rapports
description: Rédige un rapport technique structuré à partir de résultats et de sources - résumé décisionnel, méthode, résultats chiffrés et sourcés, limites, recommandations. À utiliser quand le livrable d'une mission est un rapport, une synthèse ou une note.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-keywords: "rapport, synthèse, note technique, rédiger, compte rendu"
  fygo-roles: "developer researcher analyst writer assistant"
---

# Génération de rapports

Structure à suivre (modèle : `assets/modele-rapport.md`) :

1. **Résumé** — cinq lignes au plus : la conclusion d'abord, puis ce qui la fonde.
2. **Méthode** — ce qui a été fait, avec quoi, et ce qui n'a pas été fait.
3. **Résultats** — un tableau quand il y a plus de trois chiffres ; chaque chiffre avec son unité et sa source.
4. **Limites** — ce qui est mesuré, ce qui est repris d'une source, ce qui est supposé.
5. **Recommandations** — actions concrètes, classées, chacune avec le critère qui dira si elle a réussi.

Règles : phrases courtes ; pas d'adjectif à la place d'un chiffre ; distinguer « testé », « simulé », « envisagé » ;
respecter la limite de longueur demandée ; écrire le rapport dans un fichier Markdown de l'espace de travail.
