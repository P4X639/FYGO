# V0.17 — Observatoire IA : cadrage et critères d'acceptation (rédigés avant le développement, 22/11/2026, 23 h 30)

Branche `v017`, clone `~/experiments/fygo-v017`, partie de `main` 129997f (V0.16 en production).

## 1. État des lieux (code réellement présent sur `main`)

| Domaine | Existe et fonctionne (vérifié en production) | Incomplet |
|---|---|---|
| Collecte | 4 rubriques, liste fermée d'hôtes, ETag, quotas GitHub, verrou, `--dues`, `obs_collects` | Minuteur non installé ; code de sortie 0 même si tout échoue |
| GitHub | Recherche par 13 domaines, enrichissement par rotation (contributeurs, commits 30 j, 5 releases), popularité / maturité / maintenance / pertinence séparées, croissance 7/30/90 j datée, signaux d'anomalie | Pas de domaine « évaluation » ; fréquence des versions non calculée (seul le nombre est gardé) ; aucun verdict distinguant « émergence légitime » et « seule croissance d'étoiles » ; pas de classement par croissance récente |
| Assistants | 10 assistants, statut annonce / disponible / expérimental, type application / API / modèle, versions API OpenRouter, dédoublonnage des reprises | Offre, pays et plateforme non extraits ; changements de tarifs et de limites non repérés ; statut de vérification implicite |
| Classements | SWE-bench, Open LLM Leaderboard (archivé), 6 tableaux LMArena, mesures locales, historique des rangs LMArena | Pas de vue par dimension demandée (raisonnement, programmation, connaissances, multimodal, conversation, inférence, coût) ; nature de la mesure (publique / déclarée / locale) non explicite ; pas de comparaison d'un modèle à travers les tableaux |
| Tarifs | Prix OpenRouter entrée / sortie / cache / batch / audio / image, 0 / 0 non publié, variations 7/30/90 j, abonnements (lien), coût local séparé | Variation calculée même entre observations non comparables (prix non publié, devise ou unité différentes, enregistrement non valide) ; catégorie d'offre (gratuite, API payante, non publiée) non explicite |
| Pistes | Projets et modèles ouverts, critères affichés, aucune adoption | Pas d'intérêt, compatibilité, bénéfice, risque, coût, effort ni méthode de validation par piste ; pas de priorité expliquée |

## 2. Critères d'acceptation

Chaque critère est vérifié par un test automatisé (T), une API sur instance isolée (A) ou Firefox sur instance isolée (F).

1. **Collecte** (T) : `--dues` sort avec un code non nul quand aucune rubrique due n'aboutit (panne réseau), 0 sinon ; les
   dernières données valides restent lisibles après la panne.
2. **GitHub — domaines** (T) : domaine « évaluation » ajouté ; filtres LLM, agents, RAG, inférence, vision, multimodal,
   sécurité, évaluation, outils développeurs disponibles.
3. **GitHub — signaux séparés** (T, A) : chaque dépôt expose popularité absolue, croissance récente, activité des
   contributeurs, fréquence des versions, maturité, maintenance et pertinence, chacun « non disponible » plutôt que 0.
4. **GitHub — tendance** (T) : sans instantané d'au moins 7 jours, « tendance non disponible » ; le classement par croissance
   ne contient que des dépôts avec historique daté.
5. **GitHub — légitimité** (T) : une forte croissance d'étoiles sans activité, contributeurs ni versions n'est jamais
   qualifiée d'« émergence confirmée ».
6. **Assistants** (T) : chaque entrée expose offre, pays et plateforme (ou « non précisé »), la nature (application, API,
   modèle), le repérage des changements de tarifs ou de limites, la source, la date et le statut de vérification.
7. **Classements** (T, A) : une matrice par dimension (raisonnement, programmation, connaissances, multimodal, qualité
   conversationnelle, performances d'inférence, coût) liste des tableaux séparés, chacun avec source, date, méthodologie,
   limites et nature (mesure publique, déclaration du fournisseur, mesure locale FYGO) ; aucun score global ; la comparaison
   d'un modèle donne ses positions tableau par tableau.
8. **Tarifs** (T) : catégorie d'offre explicite ; variation calculée seulement entre deux observations valides, de même
   source, devise et unité, publiées en jetons ; sinon motif affiché ; une donnée absente n'est jamais un 0.
9. **Recommandations** (T, A) : chaque piste donne intérêt, compatibilité matérielle et logicielle, maturité, bénéfice,
   risque, coût, effort, méthode de validation et un score de priorité dont le calcul est affiché ; aucune action
   automatique (aucun appel réseau, aucune écriture hors lecture de la base).
10. **Interface** (F) : séparation À propos / Observatoire conservée ; nouveaux éléments visibles à 1280 et 390 px sans
    débordement horizontal ; états de collecte et liens vers les sources affichés.
11. **Non-régression** (T) : suite complète exécutée une seule fois sur le code final, sans échec.
12. **Sobriété** : au plus une requête de recherche GitHub ajoutée par collecte (domaine « évaluation ») ; aucune autre
    requête réseau nouvelle.
