# Recherche sur « fygo compte-tiers »

## Résumé
La recherche web sur « fygo compte-tiers » a été **refusée par les garde-fous du système** (filtres de confidentialité), et non par l'absence de données sur le web. Les bases de connaissances internes contiennent des informations explicites sur FYGO OS et sur la configuration `deny_terms` qui bloque ces requêtes.

## Méthode
- **Recherche web** : bloquée par le filtre `deny_terms` de `fygo.toml` (termes « fygo » et « compte-tiers »).
- **Bases de connaissances** : interrogation de `fygo-docs` (FAQ.md, SECURITY.md, fygo.toml, INTELLIGENCE.md).

## Résultats

| Élément | Source | Détail |
|---|---|---|
| FYGO OS | [fygo-docs · FAQ.md #3/24] | Environnement de travail IA local ; modèles, recherche documents et interface tournent sur la machine (127.0.0.1) |
| Recherche web | [fygo-docs · SECURITY.md #8/27] | Autorisée via SearXNG local (127.0.0.1:8888), avec garde-fous : `deny_terms`, `max_query_chars` (200) |
| `deny_terms` | [fygo-docs · fygo.toml #8/14] | `["fygo", "compte-tiers"]` — jamais transmis à un moteur public (directive V1.2) |
| SearXNG | [fygo-docs · INTELLIGENCE.md #2/22] | Existant, termes interdits `deny_terms` |

## Conclusion
La requête « fygo compte-tiers » ne peut pas être exécutée en recherche web car les termes « fygo » et « compte-tiers » figurent dans la liste `deny_terms` de `fygo.toml`. Cette configuration est intentional : elle empêche toute transmission externe de ces termes, conformément à la directive V1.2 de sécurité. Les bases de connaissances internes confirment que FYGO OS est un environnement de travail IA local, tournant en lecture seule sur 127.0.0.1, avec des garde-fous explicites contre les fuites de données.
