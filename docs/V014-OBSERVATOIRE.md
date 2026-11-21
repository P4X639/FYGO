# V0.14 — Observatoire IA fiable et exploitable

Complète docs/V013-OBSERVATOIRE.md. Le périmètre est le même : données publiques, aucun LLM, aucune API payante,
collecte manuelle. La collecte automatique n'est pas activée.

## 1. Fiabilité de la collecte

| Défaut constaté le 21/11 (collecte réelle) | Correctif |
|---|---|
| JSON SWE-bench tronqué à 3,87 Mo sur 4,09 Mo : `read(n)` peut rendre moins de `n` octets | `read_all` lit jusqu'à la fin, ou jusqu'au plafond. Le correctif est partagé avec la veille (`fygo/intel/sources.py`), qui avait le même défaut |
| Corps tronqué mis en cache avec son ETag, puis resservi par chaque 304 | Réponse refusée si sa longueur diffère de `Content-Length`. Un JSON illisible est retiré du cache, puis relu une seule fois en entier |
| Recherches GitHub abandonnées quand le quota (10 par minute sans jeton) est presque épuisé | Si la réinitialisation est proche (75 s au plus), on l'attend ; sur un 403 ou 429 avec un quota à 0, une seule reprise. Espacement des recherches : 7 s |

## 2. Évolutions des IA

- **Dix assistants suivis** : ChatGPT, Claude, Gemini, Mistral, Copilot, Grok, DeepSeek, Qwen, Kimi et Perplexity
  (`ASSISTANTS`).
  - Chaque entrée reçoit un **produit**, ainsi que les autres assistants cités.
  - Les modèles Microsoft publiés sur Hugging Face (Phi…) ne sont pas rattachés à Copilot.
- **Statut**, déduit du texte de la source et recalculé à chaque lecture :
  - `disponible` : « now available », « rolling out », « generally available »…, poids publiés, ou version présente dans
    le catalogue API ;
  - `expérimental` : preview, bêta, labs, early access… ;
  - `annonce` : tant qu'aucune disponibilité n'est affirmée.
- **Hors sujet** : une annonce qui ne cite aucun assistant et ne parle ni de modèle, ni de fonctionnalité, ni d'API est
  masquée par défaut, mais reste affichable. Sur la collecte réelle, 12 annonces sur 70 ont été masquées, par exemple un
  rapport économique ou une exposition d'art.
- **Versions API** : un modèle ajouté depuis moins de 90 jours au catalogue OpenRouter apparaît comme « version API »
  disponible.
  - Sa date est celle de l'ajout au catalogue, jamais celle de la collecte. Elle est présentée comme la date de
    l'intermédiaire, pas comme celle de l'annonce officielle.
  - Ces versions couvrent Claude, Grok et Kimi, qui n'ont pas de flux officiel lisible.
  - Copilot n'a toujours aucune source lisible, et la page le signale.
- **Rafraîchissement sans nouvelle version** : `put(refresh=True)` met à jour les champs descriptifs (date d'ajout, nom)
  sans ajouter de version à l'historique.

## 2 bis. Classements : LMArena et dimensions

- **Source** : jeu de données public `lmarena-ai/leaderboard-dataset`, publié par LMArena sur Hugging Face et lu par
  l'API datasets-server, un hôte déjà approuvé.
- **Six tableaux séparés**, de 25 premiers chacun :
  - texte global ;
  - code ;
  - maths ;
  - requêtes difficiles ;
  - vision ;
  - développement web.
- **Données de chaque ligne** : score Elo, intervalle de confiance à 95 %, nombre de votes, rang, licence et date de
  publication. Seule la dernière publication du tableau est affichée.
- **Réserve affichée** : c'est un classement par préférence de votants, pas une mesure d'exactitude. Deux modèles dont
  les intervalles se chevauchent ne sont pas départagés.
- **Dimension de chaque usage** (`DIMENSIONS`) : qualité, raisonnement, code, multimodalité, vitesse ou coût.
  - Le sélecteur regroupe les usages par dimension.
  - Les scores ne sont jamais additionnés, et il n'existe aucun classement global.
- **Lacunes restantes** : rapidité, contexte long, et raisonnement mesuré par un benchmark à jour (en dehors de la
  préférence humaine). Le raisonnement et les maths n'ont qu'un benchmark mesuré : l'Open LLM Leaderboard archivé, dont
  les données datent de 2024 et sont signalées comme anciennes.

## 2 ter. Pistes pour la feuille de route — `--pistes`, `/api/observatoire/pistes`

- Ce sont des propositions justifiées et sourcées, **jamais adoptées automatiquement**. Elles sont affichées dans le
  Résumé.
- **Projets open source** : pertinence FYGO d'au moins 70, licence permissive, maintenance d'au moins 50, couverture des
  mesures d'au moins 60 %, et aucun signal à vérifier. Étape suivante proposée : `fygo intel candidate`.
- **Modèles à poids ouverts** : ceux présents dans la dernière publication d'un tableau LMArena. Réserve : la taille, le
  GGUF et le débit local ne sont pas vérifiés. Étape suivante proposée : un seul passage de `fygo intel bench`.
- **Maintenance** : elle vaut « non disponible » tant que les commits du dépôt n'ont pas été collectés. Elle n'est plus
  plafonnée à 40 en les comptant comme zéro.
- **Enrichissement GitHub (contributeurs, commits, releases) par rotation** : on traite d'abord les dépôts jamais
  enrichis ou enrichis depuis plus de 7 jours, puis les plus pertinents pour FYGO. Avec 12 dépôts par collecte, la
  couverture progresse chaque jour au lieu de rester bloquée sur les 12 dépôts les plus étoilés.

## 3. Dates : rien n'est « récent » parce qu'il vient d'être collecté

- Le récapitulatif du jour et de la semaine distingue deux comptes :
  - les éléments **publiés** dans la période, datés par leur source ;
  - les éléments **vus pour la première fois**.
- Pendant la période de la première collecte, l'ensemble est signalé comme **état initial**.
- Chaque évolution indique la nature de sa date : publication à la source, ajout au catalogue, ou date inconnue.
- Les données anciennes sont signalées : évolutions de plus de 180 jours, résultats de benchmark de plus de 365 jours,
  dernière date d'un assistant de plus de 90 jours, source sans succès depuis plus de 2 jours.

## 4. Audit des sources — `python3 -m fygo intel sources`, `/api/observatoire/sources`

- **Périmètre** : chaque source de la veille et de l'Observatoire (table `sources`), avec les échecs des 7 derniers
  jours (journal).
- **Classement d'une source en échec** :
  - limitation de débit ;
  - source supprimée ou déplacée ;
  - changement de format ;
  - panne temporaire ;
  - problème réseau ;
  - accès refusé.
- **Gravité** : récente, durable (plus de 3 jours), jamais réussie, ou rétablie si la source a échoué puis réussi.
- **Données** : les dernières données valides restent en base et l'audit indique leur ancienneté.
- **Lecture seule** : l'audit n'accède pas au réseau.

## 5. Contrôles — `python3 -m fygo intel observatoire --controle`, `/api/observatoire/controle`

La dernière version de chaque enregistrement est contrôlée sur six points :

- **Provenance** : source présente, lien https, et lien github.com pour la rubrique GitHub.
- **Dates** : cohérence des dates de collecte et de vérification ; date de publication valide et non future.
- **Tarifs** : valeurs numériques positives, devise et unité présentes. Un prix nul hors offre gratuite est signalé, car
  un prix absent n'est jamais 0. Une lecture en cache plus chère que l'entrée est également signalée.
- **Benchmarks** : score numérique, unité et date présentes.
- **Doublons** : deux versions consécutives identiques.
- **Contradictions** : un tarif saisi depuis la grille officielle (`var/observatoire-manuel.json`) qui diffère de plus
  de 5 % de celui d'OpenRouter.

## 6. Collecte incrémentale (préparée, non activée)

- `python3 -m fygo intel observatoire --dues` ne collecte que les sections jamais collectées ou arrivées à échéance :
  chaque jour pour github, modeles et tarifs, chaque semaine pour benchmarks.
- Les requêtes conditionnelles (ETag, If-Modified-Since) existaient déjà.
- Rien n'est planifié. Le minuteur proposé (`deploy/fygo-observatoire.*`) reste à installer sur décision du
  propriétaire. Il est conseillé de lui passer `--dues` et de le décaler de la veille (§ 7).

## 7. Doublons entre la veille et l'Observatoire

- Les annonces officielles sont lues d'abord dans la veille (éléments de moins de 2 jours), puis directement depuis le
  flux. Elles ne sont donc ni collectées ni stockées deux fois.
- La veille et l'Observatoire partagent le même quota de recherche GitHub sans jeton (10 requêtes par minute).
  - L'audit montre 5 recherches de la veille en échec (HTTP 403).
  - Ces 5 échecs se répètent chaque matin entre 6 h 18 et 6 h 19. La veille (`fygo-intel-collect`) et `fygo-watch`
    démarrent toutes deux à 6 h 15.
  - Correctif dans la veille (`Fetcher`) : sur un 403 GitHub à quota nul, si la réinitialisation est proche (75 s au
    plus), la veille l'attend puis reprend une seule fois.
  - Recommandation : ne pas lancer les deux collectes dans la même minute, en décalant le minuteur de l'Observatoire
    d'au moins 15 minutes.

## 8. Interfaces

- **Observatoire** :
  - légende commune des états : disponible, expérimental, annonce, données anciennes, indisponible ;
  - onglet « Sources et fiabilité » ;
  - Évolutions :
    - tableau des dix assistants (couverture, pages officielles) ;
    - filtres assistant, statut, fournisseur et type ;
    - recherche ;
  - GitHub : recherche, filtre « pertinents pour FYGO », liens de licence ;
  - Tarifs : raisonnement, tri, date d'ajout, devise et source.
- **Navigation** : le portail, « À propos » et l'Observatoire se renvoient l'un à l'autre.
- **« À propos »** : l'Observatoire figure dans la rubrique « Expérimental et simulé », avec son état réel :
  - dernière collecte lue dans `obs_collects` ;
  - minuteur installé ou non.

## 9. Tests

`tests/test_v014_observatoire.py` :

| Thème | Tests |
|---|---|
| Fiabilité HTTP | 4 |
| Évolutions | 4 |
| Contrôles | 3 |
| Audit | 2 |
| « À propos » | 1 |

Les tests V0.13 sont mis à jour : le quota GitHub lointain est toujours refusé.
