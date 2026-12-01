# Chronologie des versions et des évolutions

Les SHA sont ceux de **cette copie publique**. Les dates sont celles enregistrées par Git sur la machine locale : aucun tiers ne les atteste,
et les commits ne sont pas signés. Un tag `rc` ou `prod` ne prouve pas à lui seul un déploiement : voir les [versions](../CHANGELOG.md).

| # | Phase | Dates | Commits | Tags | Documents | Faits vérifiables |
|---|---|---|---|---|---|---|
| 1 | Objectifs et conception initiale | 15/11 | `a4e46e4` (15/11 17:41)<br>`b97077c` (15/11 17:59) | — | [VISION.md](../../docs/VISION.md)<br>[ARCHITECTURE.md](../../docs/ARCHITECTURE.md)<br>[RESEARCH.md](../../docs/RESEARCH.md)<br>[DECISIONS.md](../../docs/DECISIONS.md) | Environnement de recherche local, mesuré, réversible et indépendant d'un fournisseur. Inventaire, recherche et architecture initiale. |
| 2 | Noyau et premiers prototypes | 15/11 → 16/11 | `a46271d` (15/11 17:55)<br>`8b9f784` (15/11 19:12)<br>`7f477fa` (15/11 19:21)<br>`330951f` (15/11 19:31)<br>`cbd22ea` (16/11 17:34) | `fygo-os-v0.1` → `a99a172` | [V0.1.md](../../docs/V0.1.md)<br>[BENCHMARKS.md](../../docs/BENCHMARKS.md)<br>[CHANGELOG.md](../../docs/CHANGELOG.md) | Routage par mesures, agents, mémoire, Guardian, évolution contrôlée, GPU Vulkan, suite agentique à tests cachés, critères objectifs de fin. |
| 3 | V0.2 : RAG, skills, pipelines, MCP, agents, LoRA | 16/11 → 17/11 | `2ece01f` (16/11 22:08)<br>`4bb72db` (16/11 22:50) | `fygo-os-v0.2-pre` → `d13cc24`<br>`v0.6.0` → `d13cc24` | [V0.2.md](../../docs/V0.2.md)<br>[CREATIVE.md](../../docs/CREATIVE.md)<br>[DECISIONS.md](../../docs/DECISIONS.md) | ADR-044 à ADR-051. Les fournisseurs distants sont simulés et l'essai LoRA sur CPU est expérimental. |
| 4 | FYGO Chat et FYGO Assistant | 17/11 → 18/11 | `3538d75` (17/11 08:52)<br>`8d1b9fa` (18/11 18:50) | `v0.7.0` → `b425c03`<br>`prod-2026-11-18` → `321374e` | [CHAT.md](../../docs/CHAT.md)<br>[RAPPORT-VALIDATION-V0.7.md](../../docs/RAPPORT-VALIDATION-V0.7.md)<br>[AUDIT-RAG.md](../../docs/AUDIT-RAG.md) | Open WebUI derrière un adaptateur, sans second RAG (ADR-052), puis audit du RAG de bout en bout. |
| 5 | Missions persistantes, portail et sécurité adversariale | 18/11 → 20/11 | `663a9f3` (19/11 16:18)<br>`e547f04` (19/11 22:57)<br>`6c26880` (20/11 00:33) | `v09-rc1` → `a38df95` | [ARCHITECTURE-V09.md](../../docs/ARCHITECTURE-V09.md)<br>[SECURITE-ADVERSARIALE.md](../../docs/SECURITE-ADVERSARIALE.md)<br>[AUDIT-V08.md](../../docs/AUDIT-V08.md) | ADR-069 à ADR-078. 12 défauts corrigés dans le chantier de sécurité, d'après le message de la fusion 6c26880. |
| 6 | V0.10 à V0.12 : données, documents et sécurité | 20/11 → 21/11 | `6f20c1f` (20/11 14:02)<br>`80d5826` (20/11 17:22)<br>`d94e5f5` (21/11 02:28)<br>`b3280a9` (21/11 07:59) | `v010-rc1` → `628af12`<br>`v011-rc1` → `43e8c99`<br>`v012-rc1` → `ac1fc2a` | [V010-ARCHITECTURE.md](../../docs/V010-ARCHITECTURE.md)<br>[V011-BENCHMARKS.md](../../docs/V011-BENCHMARKS.md)<br>[V012-SECURITY-CAMPAGNE.md](../../docs/V012-SECURITY-CAMPAGNE.md) | Analyse de données traçable, édition d'image expérimentale et attaques automatisées avec un modèle simulé. |
| 7 | Observatoire et surveillance | 21/11 → 23/11 | `a085a9d` (21/11 13:07)<br>`26b14d8` (21/11 15:40)<br>`797afbd` (22/11 22:58)<br>`a980022` (23/11 14:15)<br>`70a02dd` (23/11 15:36) | `v013-rc1` → `3e10c0e`<br>`v014-rc1` → `b44f4df`<br>`v015-rc2` → `ea94090`<br>`v016-rc1` → `ff8b4e0`<br>`v017-rc1` → `4b51da7`<br>`v018-rc1` → `2f47abc` | [V013-OBSERVATOIRE.md](../../docs/V013-OBSERVATOIRE.md)<br>[V018-SURVEILLANCE.md](../../docs/V018-SURVEILLANCE.md) | Veille, matrice des classements et surveillance. |
| 8 | Expérimentation sur la qualité de l'Assistant | 21/11 → 26/11 | `a622843` (21/11 10:48)<br>`f33fabd` (23/11 23:37)<br>`cd0f1ff` (26/11 03:24) | `v019-rc2` → `0032882`<br>`v020-rc1` → `7fcd3e5`<br>`v021-rc1` → `a58cf42` | [V013-PALIER5-PROTOCOLE.md](../../docs/V013-PALIER5-PROTOCOLE.md)<br>[V019-ASSISTANT-PALIER5.md](../../docs/V019-ASSISTANT-PALIER5.md)<br>[V021-ASSISTANT-RC5.md](../../docs/V021-ASSISTANT-RC5.md) | Protocole et jeux figés avant mesure. Palier 5 d'abord NON recommandé (2 critères sur 8 échoués, malgré +22/40), puis rc5 conforme aux 8 critères (37,5/40 ; l'écart avec rc4 n'est pas significatif). |
| 9 | Usage quotidien, sécurité et outils | 26/11 → 27/11 | `7511e00` (26/11 11:22)<br>`265b372` (26/11 16:29)<br>`84a413d` (26/11 21:00)<br>`fa3b8a0` (27/11 08:13)<br>`6926713` (27/11 10:36) | `v022-rc1` → `0f52922`<br>`v023-rc1` → `9b0f35d` | [V022-SECURITE.md](../../docs/V022-SECURITE.md)<br>[V023-OUTILS.md](../../docs/V023-OUTILS.md)<br>[V024-LIVRABLES.md](../../docs/V024-LIVRABLES.md)<br>[V025-LIVRABLES-CHAT.md](../../docs/V025-LIVRABLES-CHAT.md) | Résultat négatif conservé : outils de données NON activés (91,4 % de bout en bout, critères non tenus). |
| 10 | Audits M1 à M8, corrections et gouvernance | 27/11 → 28/11 | `9de43a0` (27/11 12:36)<br>`87739fb` (27/11 15:18)<br>`a58d0d2` (27/11 18:35)<br>`6f947fd` (27/11 23:54)<br>`b8dc854` (28/11 00:02) | `avant-l0` → `cb8d763`<br>`prod-avant-v028` → `1137d6a`<br>`prod-avant-m1c` → `6f947fd` | [SYNTHESE-AUDITS-M1-M8.md](../../docs/SYNTHESE-AUDITS-M1-M8.md)<br>[M1-AUDIT-DETTE-TECHNIQUE.md](../../docs/M1-AUDIT-DETTE-TECHNIQUE.md)<br>[M8-DOCUMENTATION-PROFESSIONNELLE.md](../../docs/M8-DOCUMENTATION-PROFESSIONNELLE.md)<br>[M1C-RAPPORT.md](../../docs/M1C-RAPPORT.md)<br>[INTEGRATION-V028-M1C.md](../../docs/INTEGRATION-V028-M1C.md) | Registre unique des anomalies, périmètre de la V1.0 (ADR-079 à ADR-083) et corrections M1-C. |
| 11 | Bêta 1 | 28/11 | `c31ccd0` (28/11 01:49) | — | [BETA-PREPARATION.md](../../docs/BETA-PREPARATION.md)<br>[BETA1-RAPPORT.md](../../docs/BETA1-RAPPORT.md) | 160 questions. Objectif J1 NON atteint (31 à 34/40) ; mode approfondi sans gain de justesse mesuré (écart 0,0, IC 95 % [−4 ; 4]). |
| 12 | Signalements et recette préparée | 30/11 | `26eb03d` (30/11 20:33)<br>`c9caff2` (30/11 23:35) | — | [ETUDE-SEPARATION-CHAT-DOCUMENTS.md](../../docs/ETUDE-SEPARATION-CHAT-DOCUMENTS.md)<br>[RECETTE-REFERENTIEL.md](../../docs/RECETTE-REFERENTIEL.md)<br>[RECETTE-PLAN-SEPARATION.md](../../docs/RECETTE-PLAN-SEPARATION.md) | 60 signalements figés, tous ouverts. Recette préparée mais NON exécutée ; chantier de séparation suspendu et non livré. |
| 13 | Protections avant publication | 01/12 | `b2c5fa1` (01/12 11:10)<br>`dab2a43` (01/12 15:29)<br>`5435309` (01/12 15:29)<br>`66dab2a` (01/12 15:41)<br>`72a4b82` (01/12 15:41) | `prod-avant-cles-locales` → `b2c5fa1` | [CLES-LOCALES.md](../../docs/CLES-LOCALES.md)<br>[DECISIONS.md](../../docs/DECISIONS.md) | Protections Git, puis LS-6 et LS-7 activées (ADR-084). Un défaut trouvé par release-check (10/11) a été corrigé : 11/11, 1 313 tests. L'audit de confidentialité est privé et hors du dépôt. |

**Commits par jour**, tous les commits de FYGO (date d'auteur) :

| Jour | Commits |
|---|---|
| 15/11 | 36 |
| 16/11 | 48 |
| 17/11 | 37 |
| 18/11 | 34 |
| 19/11 | 61 |
| 20/11 | 147 |
| 21/11 | 61 |
| 22/11 | 19 |
| 23/11 | 39 |
| 24/11 | 18 |
| 25/11 | 43 |
| 26/11 | 82 |
| 27/11 | 83 |
| 28/11 | 4 |
| 30/11 | 2 |
| 01/12 | 13 |
