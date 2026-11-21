# Mission V0.14 — Observatoire IA exploitable : rapport (21/11/2026, 14 h 20 → 15 h 40)

Le détail technique est dans docs/V014-OBSERVATOIRE.md. Le journal de mission est dans `~/experiments/MISSION-V014.md`.

**Statut :**

- Candidate **`v014-rc1`** (branche `v014`, clone `~/experiments/fygo-v014`), **non déployée**.
- La production reste en V0.13 (`main` a855a75). Santé VERTE, aucun service redémarré.
- Collecte automatique, notifications, identification web et palier 5 : rien n'a été activé.

## 1. Palier 2 : première collecte réelle en production

| | |
|---|---|
| Horaire | 21/11, de 14 h 22 à 14 h 25 |
| Durée | 140 s |
| Volume | 66 requêtes, 7,4 Mo |
| Code | V0.13 de production |
| Sauvegarde préalable | `~/backups/v014/intel-avant-collecte.db` |
| Résultat | état « partiel », 854 entrées |

Répartition des entrées : GitHub 158, évolutions 160, benchmarks 60, tarifs 476.

Deux défauts réels sont apparus, tous deux corrigés dans la V0.14 :

1. **JSON SWE-bench tronqué** : 3,87 Mo lus sur 4,09 Mo.
   - Cause : `read(n)` peut renvoyer moins de `n` octets.
   - Effet aggravant : le corps tronqué était mis en cache avec son ETag, puis resservi à chaque collecte.
   - **La veille avait le même défaut** et il est corrigé aussi.
2. **Quatre recherches GitHub abandonnées** au lieu d'attendre la réinitialisation du quota de 10 recherches par minute.

La production affiche donc un Observatoire alimenté, mais sans SWE-bench ni LMArena. Il faut la V0.14 pour ces
classements.

## 2. Bilan des sources (audit réel, `fygo intel sources`)

| | Sources | En échec | Diagnostic |
|---|---|---|---|
| Observatoire | 38 | **0** (après correctifs) | 4 sources « rétablies » : 3 recherches GitHub et SWE-bench |
| Veille : flux, Hugging Face, releases, SearXNG | 40 | 1 | DeepMind : changement de format ponctuel ; le flux est valide le 21/11, panne passagère |
| Veille : arXiv | 5 | **5** | limitation de débit (429) et délais dépassés depuis 3 jours. Le rythme de 3,2 s est déjà conforme : le blocage vient d'arXiv |
| Veille : recherche GitHub | 11 | **5** | limitation de débit (403) chaque matin à 6 h 18. Corrigé en V0.14 : attente de la réinitialisation, puis une reprise |

L'audit porte sur 100 sources, veille et Observatoire réunis. Collectes de validation dans le clone : 4 de plus.

| Collecte | Résultat |
|---|---|
| Complète, à 14 h 36 | 1 avertissement de quota « core », sur une collecte de plus dans l'heure (usage normal : 1 par jour) |
| Benchmarks | **terminée sans erreur** |
| GitHub, à 15 h 31 | **terminée sans erreur**, 52 requêtes |

Contrôles de cohérence sur les données réelles : **1 377 enregistrements, 2 anomalies**. Ce sont deux prix nuls hors
offre gratuite, signalés pour vérification. Aucune contradiction entre sources.

Liens officiels vérifiés (44) :

- aucun lien mort ;
- des redirections fonctionnelles : lmarena.ai vers arena.ai, platform.moonshot.ai vers platform.kimi.ai ;
- un blocage des robots sur la page Perplexity Pro ;
- **Copilot n'a aucune source lisible** : flux supprimé (HTTP 410) et blog sans flux valide. C'est affiché tel quel.

## 3. Fonctionnalités améliorées et réellement testées

Les tests ciblés sont dans `tests/test_v014_observatoire.py` (17 tests). Chaque point a aussi été vérifié sur les
données réelles du clone.

| Domaine | Amélioration | Vérification réelle |
|---|---|---|
| Collecte | lecture complète, refus des réponses incomplètes, JSON illisible jamais resservi, attente des quotas GitHub, rotation de l'enrichissement | SWE-bench : 323 résultats ; recherches GitHub sans erreur ; enrichis 8 → 20 sur 203 |
| Évolutions | 10 assistants suivis ; statut annonce, disponible ou expérimental ; hors-sujet masqué ; versions API datées par le catalogue | 186 entrées ; 12 hors sujet masquées ; Claude, Grok et Kimi couverts ; Copilot : 0, signalé |
| Benchmarks | LMArena en 6 tableaux séparés (IC 95 %, votes, date) ; dimension de chaque usage ; jamais de score global | 150 résultats publiés les 19 et 20/11 |
| GitHub | recherche, filtre « pertinents pour FYGO », liens de licence ; maintenance « non disponible » sans commits (au lieu de 0) | 73 dépôts pertinents ; filtres vérifiés dans Firefox |
| Tarifs | raisonnement, tri, date d'ajout au catalogue, devise et source par ligne | 476 modèles |
| Fiabilité | audit des sources (6 catégories, gravité, ancienneté des données) ; contrôles de provenance et contradictions ; onglet « Sources et fiabilité » | chiffres du § 2 |
| Dates | « publiés » (date de la source) distingués de « vus pour la première fois » ; « état initial » à la première collecte ; données anciennes signalées | Résumé : 24 publiés sur 7 jours, pas 889 « nouveaux » |
| Collecte incrémentale | `--dues` : seulement les sections arrivées à échéance (préparée, **non planifiée**) | testé |
| Feuille de route | pistes justifiées (`--pistes`) : 10 projets et 7 modèles à poids ouverts, avec critères et prochaine étape | non adoptées : propositions |
| Navigation | le portail, « À propos » et l'Observatoire se renvoient l'un à l'autre ; « À propos » montre l'état réel de l'Observatoire | Firefox |

**Interfaces :** vérifiées dans Firefox, sur l'aperçu isolé `essai v014` (:8098), en 1 280 et 390 px.

- Les 2 pages et les 9 onglets s'affichent avec **0 erreur JavaScript** et sans débordement.
- Après capture, un défaut a été trouvé : le sélecteur d'usage des classements n'affichait pas l'usage présenté.
  Il est corrigé dans la candidate.

## 4. Tests, performances, régressions

- **Suite complète, une seule fois, sur la candidate** (806c064) : **908 tests OK** (5 ignorés), en 406 s.
  - La V0.13 en avait 891 : 17 tests ont été ajoutés.
  - Le seul commit suivant ne touche que la documentation.
- **Régressions :** aucune.
  - Un test existant de la veille a été adapté : sa simulation de réponse HTTP ne renvoyait jamais de fin de flux, ce
    qui n'arrive avec aucune vraie réponse.
- **Coût d'une collecte complète :** 150 à 170 s, 55 à 70 requêtes, environ 7 Mo, dont 12 à 23 réponses servies par le
  cache.
  - Collecte des benchmarks seule : 11 requêtes, 44 s.
  - Aucun GPU, aucun LLM.

## 5. Consommation Claude

**Environ 130 appels**, pour un budget de 200 et un plafond de 300.

- Aucun sous-agent.
- Aucune surveillance répétitive : les deux attentes se sont terminées par une notification de fin de tâche.
- Une seule suite complète.

## 6. Décisions qui demandent votre accord

1. **Fusion de `v014-rc1` en production** (palier 1 : sauvegarde, fusion, redémarrage de fygo-ui seul), puis une
   collecte manuelle. Elle apporte les correctifs de collecte, SWE-bench, LMArena, l'audit et les pistes.
2. **Collecte quotidienne automatique** : `deploy/fygo-observatoire.*` avec `--dues`, décalée de la veille d'au moins
   15 minutes (par exemple à 7 h 40).
3. **arXiv** : réduire les 5 requêtes de la veille à 2, ou changer d'horaire. arXiv les bloque depuis 3 jours.
4. **Jeton GitHub en lecture seule.** Il lèverait les quotas, soit 5 000 requêtes par heure au lieu de 60, et permettrait
   d'enrichir tous les dépôts. Inchangé depuis la V0.13.
5. **Copilot** : accepter qu'il reste sans source, ou alimenter une saisie manuelle datée
   (`var/observatoire-manuel.json`).

Rien d'autre n'a été activé. Les notifications de l'Observatoire restent préparées, jamais envoyées.
