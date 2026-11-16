---
name: verification-sources
description: Vérifie les sources d'un texte - chaque renvoi ou adresse cités doit correspondre à une source réellement consultée, et les affirmations chiffrées doivent porter un renvoi. À utiliser en validation d'un rapport, d'une synthèse ou d'une réponse fondée sur des documents.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-stages: "validate post"
  fygo-context: "sources"
  fygo-keywords: "sources, citations, vérifier, vérification, références, fidélité"
  fygo-roles: "reviewer verifier researcher librarian"
---

# Vérification des sources

Règles de relecture : une affirmation factuelle ou chiffrée sans renvoi est suspecte ; un renvoi vers une source qui
n'a pas été consultée est une erreur ; deux sources qui se citent l'une l'autre ne font qu'une source.

Le script compare les renvois du texte (`[n]`, `[base · document #i/N]`, adresses web) aux sources fournies par le
pipeline (`context.sources` : liste de citations et d'adresses réellement consultées) et compte les phrases chiffrées
sans renvoi. Paramètre `annotate` : ajoute une note de vérification à la fin du texte.
