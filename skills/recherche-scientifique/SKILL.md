---
name: recherche-scientifique
description: Mène une recherche scientifique ou technique - trouver les publications et projets pertinents, lire les sources primaires, recouper les affirmations entre sources indépendantes, distinguer résultat mesuré et affirmation d'auteur. À utiliser pour un état de l'art, une veille ou une question de recherche.
license: Apache-2.0
allowed-tools: web_search web_fetch kb_search
metadata:
  version: "1.0.0"
  fygo-keywords: "publication, publications, article scientifique, état de l'art, arxiv, recherche scientifique, veille"
  fygo-roles: "researcher"
---

# Recherche scientifique

1. Formule deux à quatre requêtes courtes en mots-clés génériques (jamais de nom propre interne, de chemin ni de donnée
   personnelle : la requête part vers des moteurs publics).
2. Préfère la source primaire (article, dépôt officiel, documentation) à l'article qui la commente ; ouvre-la (`web_fetch`).
3. Pour chaque affirmation retenue, note : la source, la date, la nature (mesure reproductible, résultat d'auteur,
   opinion). Une affirmation n'est « recoupée » que si deux sources indépendantes la portent ; une source qui cite
   l'autre ne compte pas.
4. Signale les limites : conditions de mesure, matériel, taille de l'échantillon, conflit d'intérêts de l'auteur.
5. Termine par ce qui reste incertain et par l'expérience qui permettrait de trancher.
