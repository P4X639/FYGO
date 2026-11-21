# Mission V0.13 — Portail de présentation et Observatoire IA (reçue le 21/11)

Énoncé du propriétaire, conservé tel quel pour une reprise en session neuve. Plan d'exécution et budgets : voir
« Cadrage d'exécution » à la fin.

---

# FYGO OS V0.13 — Portail de présentation et Observatoire IA

## 0. Objectif général

Faire évoluer FYGO OS sur deux axes complémentaires mais **strictement indépendants** :

**Chantier A — À propos de FYGO :** refondre la présentation de FYGO en une interface moderne, pédagogique, interactive et techniquement vérifiable.

**Chantier B — Observatoire IA :** créer une plateforme de veille structurée sur les projets GitHub émergents, les évolutions des principales IA, les classements indépendants et les prix des modèles.

L'objectif n'est pas d'accumuler des informations, mais de construire un outil permettant de comprendre les évolutions de l'IA, de les comparer et d'identifier les opportunités concrètes pour FYGO.

Conserver les fonctionnalités existantes et respecter les règles de sécurité, de mesure, d'autonomie contrôlée et d'économie du quota Claude.

# CHANTIER A — REFONTE « À PROPOS DE FYGO »

## A1. Audit de l'existant
Étudier intégralement la rubrique actuelle, son code, ses données et sa documentation. Identifier : les informations historiques présentées comme actuelles ; les incohérences entre versions stable, candidate, déployée et activée ; les tableaux trop volumineux ; les données qui devraient être dynamiques ; les fonctionnalités obsolètes ou incorrectement classées. Ne pas supprimer les preuves, les références, l'historique ou les guides.

## A2. Nouvelle organisation
Trois niveaux. **Découvrir :** présentation synthétique, vision, capacités, démonstrations, indicateurs essentiels. **Comprendre :** architecture interactive, RAG, modèles, agents, skills, MCP, pipelines, GPU, sécurité, optimisation. **Explorer :** documentation technique, inventaire exhaustif, historique Git, benchmarks, licences, preuves, feuille de route. Navigation claire, responsive, accessible.

## A3. Architecture interactive
Schéma navigable : cheminement des requêtes, composants, interactions. Chaque composant affiche sa fonction, son état réel, sa version, ses dépendances, ses performances mesurées lorsqu'elles existent, les liens vers sa documentation. Aucune donnée simulée présentée comme une mesure réelle.

## A4. Fiabilité
Séparer : version publiée ; code sur `main` ; code réellement déployé ; fonctionnalité activée ou désactivée ; fonction expérimentale ou simulée. Dates de mesure et références aux preuves. Livrer sur une branche isolée, sans activation automatique.

# CHANTIER B — OBSERVATOIRE IA

Rubrique principale **« Observatoire IA »**, indépendante de « À propos », quatre nouvelles sections en complément de la veille et de l'optimisation existantes.

## B1. GitHub — projets émergents et populaires
Identifier les projets open source IA qui gagnent réellement en popularité et présentent un intérêt technique, sans se limiter au nombre d'étoiles. Indicateurs lorsque disponibles : étoiles totales et nouvelles sur 7 et 30 jours ; évolution relative et absolue ; contributeurs actifs ; commits et releases ; issues et PR ; ancienneté ; téléchargements ou adoption documentée ; licence ; compatibilité matérielle et logicielle. Score de popularité crédible, documenté, explicable. Distinguer popularité, maturité, maintenance et pertinence pour FYGO. Détecter les anomalies (croissance artificielle possible, doublons, forks, emballements, abandons) sans jamais prétendre prouver une manipulation à partir des seules étoiles. Interface : tendances 7/30/90 j, émergents, confirmés, filtres par domaine (LLM, agents, RAG, MCP, inférence, quantification, multimodal, vision, audio, vidéo, sécurité, optimisation GPU, outils développeurs), graphiques, liens GitHub, fiches détaillées, indicateur « Pertinence FYGO » distinct.

## B2. Évolutions des IA et de leurs modèles
Suivre nouvelles fonctionnalités, versions, capacités et limitations : OpenAI, Google, Anthropic, Mistral AI, Microsoft, xAI, DeepSeek, Alibaba (Qwen), Moonshot (Kimi), Perplexity, Meta (Llama), NVIDIA (Nemotron), Cohere, et autres découverts ; registre extensible. Par nouveauté : fournisseur, produit et famille, version exacte, dates d'annonce et de disponibilité, capacités, contexte maximal annoncé, outils / raisonnement / multimodalité / agentique, disponibilité locale / API / application, licence et accès, limitations, sources officielles. Distinguer application, API et modèle sous-jacent. Chronologie filtrable, fiches fournisseur, avant/après, « Nouveautés importantes », conséquences potentielles pour FYGO sans installation ni modification automatique.

## B3. Classements IA et benchmarks
Vue comparative avec accès direct aux benchmarks originaux. Sources à évaluer : Artificial Analysis, LMArena, LiveCodeBench, SWE-bench, GPQA, AIME, MMLU-Pro, MMMU, LongBench, Hugging Face ; ne retenir que des résultats accessibles et une méthodologie documentée. Classements par usage (raisonnement, code, agents, maths, connaissances, vision, contexte long, rapidité, performance/coût, open weights, inférence locale). Par résultat : modèle et version, score et unité, date, organisme, méthodologie, conditions, lien direct, réserves. Ne pas comparer des benchmarks différents ; pas de classement global arbitraire (composite optionnel, explicable, paramétrable). Instantanés datés ; distinguer changement de performance et changement de méthodologie.

## B4. Tarifs des modèles IA
Trois catégories séparées : API (à l'usage), abonnements, inférence locale (coût d'exploitation sur matériel possédé). Tableau API minimal : fournisseur, modèle exact, entrée / 1M, sortie / 1M, cache, variation 30 j, mise à jour ; et si pertinent : raisonnement, multimodal, batch, remise cache, recherche web et outils, devise, région, taxes, limites de débit, disponibilité. Un tarif absent n'est jamais égal à zéro. Historique horodaté ; Variation (%) = (actuel − précédent) / précédent × 100, entrée et sortie séparément, 7/30/90 j selon données réelles. Simulateur : requêtes, tokens d'entrée et de sortie moyens, part en cache, options ; hypothèses visibles ; scénario de référence reproductible. Sources officielles ; URL, date de collecte, devise et preuve conservées ; information non vérifiée signalée, jamais inventée.

# CHANTIER C — ARCHITECTURE COMMUNE DE LA VEILLE
C1. Auditer FYGO Intelligence et la veille existante ; réutiliser collecte planifiée, registre des sources, stockage, déduplication, classification, historique, tableaux de bord, notifications ; pas de second système concurrent.
C2. Chaque information : source et URL, date de publication, de collecte, de vérification, niveau de confiance, état de validité, identifiant de version ou de modèle. Gérer modifications et suppressions ; dédoublonner annonces, communiqués et reprises.
C3. Collectes : GitHub quotidienne ; nouveautés quotidienne ; benchmarks selon les sources ; tarifs quotidienne ou hebdomadaire. Respecter API officielles, quotas, conditions, cache. En cas d'échec, garder le dernier résultat valide daté et signaler son ancienneté. Aucune modification de FYGO ni téléchargement de modèle sans accord.
C4. Résumé quotidien et bilan hebdomadaire ; notifier seulement l'important (projet émergent très pertinent, capacité majeure, changement de classement, tarif, opportunité directe pour FYGO) ; pas d'alertes répétitives ni d'annonces sans preuve.

# CHANTIER D — VALIDATION ET DÉPLOIEMENT
D1. Branche dédiée ; aucun changement automatique de production ; aucune API payante ; aucun code tiers non approuvé ; aucun secret dans journaux ou notifications ; aucune exposition réseau supplémentaire sans autorisation.
D2. Tests : collecte et déduplication, fraîcheur et traçabilité, variations de prix, exactitude des liens, classements et méthodologies, sécurité des contenus externes, performances et ressources, Firefox, non-régression ; données manquantes, sources indisponibles, tarifs complexes, changements de noms de modèles.
D3. Règles de l'audit V0.12 : session neuve, reprise HANDOVER / NEXT_STEPS, sous-agents seulement pour travaux indépendants, pas de surveillance répétitive, tests locaux avant GPU, arrêt sans gain significatif, budgets par chantier et plafond, points de contrôle courts. Collecte et traitement déterministes sans LLM lorsqu'ils suffisent.
D4. Livrables : audit et plan d'architecture ; prototype « À propos » ; Observatoire IA en quatre sections ; sources, méthodes et calculs documentés ; tests et résultats ; mesures de ressources ; rapport final avec captures, limites et décisions ; déploiement progressif et retour arrière.

**Règle de livraison :** branche candidate, rien d'activé en production. Accord demandé seulement pour le sensible ou l'irréversible. **Priorité :** qualité, fiabilité, maintenabilité, utilité réelle. Commencer par l'audit et la proposition d'architecture, puis avancer en autonomie sur les développements isolés et les tests.

---

## Cadrage d'exécution (proposé par le coordinateur, règles validées le 21/11)

- **Session neuve** obligatoire ; reprise depuis HANDOVER.md, docs/NEXT_STEPS.md et ce fichier.
- **Contexte :** la V0.12 vient d'être fusionnée (palier 1, 21/11 8 h 21) ; surveillance 24 h jusqu'au 22/11 8 h 20 ;
  la V0.13 se développe dans un clone `~/experiments/fygo-v013`, branche `v013`, sans toucher la production.
- **Budgets (≈ 300 appels au total) :**

  | Chantier | Exécutant | Appels max |
  |---|---|---|
  | Audit A1 + C1 et proposition d'architecture | coordinateur | 30 |
  | A — refonte « À propos » | sous-agent 1 | 80 |
  | B + C — Observatoire et collecteurs | sous-agent 2 | 80 |
  | Intégration, suite complète une fois par fusion, Firefox | coordinateur | 40 |
  | Rapport, déploiement, retour arrière, clôture | coordinateur | 25 |
  | Réserve | — | 45 |

- **Collecte :** déterministe (API GitHub publique sans jeton ou avec jeton seulement si le propriétaire en fournit un ;
  pages officielles), mise en cache, jamais de LLM pour extraire un chiffre qu'un analyseur peut lire. Tarifs et scores
  non lus avec certitude → « non vérifié », jamais estimés. Contenus collectés = données non fiables.
- **Points à soumettre au propriétaire :** planification réelle des collectes (timer systemd utilisateur), toute
  notification externe, toute activation dans le portail de production.
