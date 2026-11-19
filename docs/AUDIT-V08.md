# Audit global des capacités de FYGO OS — mission V0.8 (19/11/2026)

Méthode : lecture du code (`fygo/`, `chat/`, 12 757 lignes Python au début de la mission), des tests (301 au départ), des
rapports existants (docs/AUDIT-CHAT-CLI.md, CORRECTIONS-P1-P4.md, PROTOCOLE-TEST-OPENWEBUI.md, BENCHMARKS.md) et du
**journal réel** de la base de production (lecture seule, 7 derniers jours). « Opérationnel » veut dire exécuté en réel
et vérifié, pas seulement couvert par un test unitaire.

## 1. Usage réel sur 7 jours (journal de production)

- Appels de modèles : 12 809. Événements d'outils : 6 349. Réponses de l'Assistant : 1 457. Réponses RAG directes : 1 398.
  Ajouts documentaires : 1 216 (surtout la base `veille-ia`, alimentée chaque jour).
- Outils du chat (verdict « ok ») :

  | Outil | Appels |
  |---|---|
  | `kb_search` | 2 459 |
  | `fygo_catalogue` | 54 |
  | `skill_run` | 19 |
  | `skill_test` | 19 |
  | `pipeline_run` | 16 |
  | `fygo_journal` | 14 |
  | `fygo_plan` | 14 |
  | `mcp__time` | 16 |
  | génération d'image | 11 |
  | `mission_status` | 6 |
  | `mission_propose` | 4 |

  La recherche documentaire domine très largement. Les missions sont peu demandées depuis le chat.
- Bases : python-docs (81 documents), fygo-docs (36), ia-recherche (26), defi-inference (21), inference-locale (20),
  veille-ia (422).
- Erreurs : 41 `llm_error` en 7 jours. `mission_resume` a 5 erreurs : ce sont des refus attendus (missions non reprenables).

## 2. Cartographie fonctionnelle

| Domaine | Opérationnel (réel, vérifié) | Expérimental | Dans le code, pas dans le chat | Incomplet / non testé |
|---|---|---|---|---|
| Inférence | llama-server routeur Vulkan, 3 modèles de conversation, embedding, reclassement ; passerelle OpenAI :8090 | ROCm (absent) | `fygo bench`, `autotune`, `intel bench` | Concurrence non mesurée avant ce soir (`parallel = 1`) |
| RAG | Hybride + reclassement, 6 bases cloisonnées, renvois vérifiables, citations liées | Requête bilingue (désactivée), libellés de renvois (palier 4, désactivé), P3 / P4 | `fygo kb remove`, `drop` | Confusions d'entités proches (échec commun à toutes les configurations) ; pas de détection de contradictions entre documents |
| Assistant (chat) | 11 outils, propositions confirmées par « oui », journal corrélé, refus des outils non proposés | P1–P4 (32 / 35 sur le jeu n° 3, décision attendue) | `fygo route`, `docspace`, `mission --history / --cancel / --active` → **les trois derniers ajoutés ce soir sur la branche v08** | Pas de garde contre les appels répétés hors P1 → **ajoutée ce soir** ; pas de délai par outil → **ajouté ce soir** |
| Missions | Plan, étapes, relecture, contrôles des livrables, reprise après arrêt (verrou, actions à confirmer), annulation, unité systemd séparée | Délibération `fygo panel`, étapes parallèles | `--history`, `--cancel`, `--active` (CLI) | `run_python` sans limite mémoire ; aucune notification de fin |
| Documents | `fygo ingest`, `kb add` incrémental, espace documentaire (inventaire, analyse isolée) | `docspace` | Aucun import depuis une interface | **Import en deux temps (dépôt, analyse, approbation) prototypé ce soir** ; pas d'interface de dépôt |
| Skills, pipelines, MCP | 10 skills isolés (bwrap), pipelines, client MCP (épinglage, détection d'injection), serveur MCP | — | — | Provenance non marquée entre outils dans une mission |
| Identité | Clé d'adaptateur ; identité par compte prête et vérifiée hors production (6 exigences) | — | — | **Non activée** : en production, tout compte Open WebUI a les droits du propriétaire dans le chat |
| Supervision | Tableau de bord (architecture, RAG, Exploitation, veille, bancs), `health-check.py` | — | — | Pas de synthèse « que faire » → **bloc État général ajouté ce soir** |
| Veille | Collecte 6 h 15 et synthèse 7 h observées le 19/11, recommandations explicables | — | — | Aucune recommandation adoptée sans mesure locale (voulu) |
| Creative | Image (Z-Image Turbo), vidéo courte | Tout le module | — | Qualité vidéo limitée |
| Hybride / budget | Circuit démontré avec un fournisseur **simulé** | — | — | Aucun fournisseur réel (budget 0 €, voulu) |

Modules sans test direct (repérés par import) : `fygo/brain.py`, `budget.py`, `mcp_client.py` (testé via test_v02),
`pipeline.py`, `memory.py`, `store.py`, `release.py`, `chat/backup.py`. La plupart sont couverts indirectement. `brain.py`
(choix du modèle) mériterait des tests propres.

## 3. Dépendances (simplifiées)

Open WebUI (:8092) → adaptateur de chat (:8091, `chat/`) → `fygo.system` (Guardian, Knowledge, Skills, Pipelines,
Orchestrator, Creative, MCP) → llama-server (:8080). Le tableau de bord fygo-ui (:8090) lit la même base `var/fygo.db`.
Les missions lancées depuis le chat tournent dans des unités systemd séparées et chargent le code du disque. Les minuteries
(sauvegarde, veille) font de même. Point d'attention : tout ce qui est commité sur `main` est actif dès le prochain
processus (CLI, minuterie, mission), **même sans redémarrage**. C'est pourquoi le développement de cette nuit est sur
une branche.

## 4. Points faibles

- **Sécurité** :
  - identité par compte non activée (connu, décision du propriétaire) ;
  - le secret d'identité vivra dans l'environnement du conteneur Open WebUI : ne jamais ouvrir les outils ou fonctions
    d'Open WebUI aux comptes « user » ;
  - `run_python` des missions sans plafond mémoire ;
  - **faille trouvée et corrigée ce soir avant commit** : une exécution d'outil dans un fil séparé perdait l'identité du
    compte.
- **Performance** :
  - latence médiane de l'Assistant de 15 à 18 s, p95 autour de 50 s ;
  - `parallel = 1` : les requêtes simultanées font la queue (mesuré ce soir, section Routage) ;
  - gpt-oss-120b n'apporte pas de gain mesuré sur les tâches courtes et longues.
- **Ergonomie** :
  - suivi, historique et annulation des missions absents du chat (corrigé sur la branche) ;
  - aucun moyen de déposer un document sans ligne de commande ;
  - le tableau de bord accumule les sections sans dire quoi faire.

## 5. Comparaison aux objectifs

| Objectif | Atteint | Écart principal |
|---|---|---|
| Polyvalent | Oui : RAG, skills, pipelines, missions, images, MCP | Pas d'entrée vocale ; pas d'import de documents par l'interface |
| Performant | En partie | Latence de l'Assistant ; pas de décodage spéculatif |
| Fiable | Oui sur les missions (reprise, contrôles) | Réponses de l'Assistant : 10 / 35 sans P1–P4 contre 32 / 35 avec |
| Extensible | Oui pour skills, pipelines, MCP | Outils du chat câblés en dur → **registre ce soir** |
| Administrable | Oui (tableau de bord, health-check) | Identité non activée ; pas de synthèse d'actions |

## 6. Les 10 améliorations au meilleur rapport utilité / complexité / risque

| # | Amélioration | Utilité | Complexité | Risque | Cette nuit |
|---|---|---|---|---|---|
| 1 | Activer P1–P4 + libellés (palier 5) | Très forte (10 → 32 / 35) | Nulle (fait, mesuré) | Moyen (+4 s médianes) | Décision du propriétaire |
| 2 | Activer l'identité par compte | Forte (sécurité) | Nulle (prête, vérifiée) | Moyen (reconnexion) | Décision, en présence du propriétaire |
| 3 | Registre d'outils du chat | Forte (extensibilité) | Faible | Faible (schémas identiques vérifiés) | **Fait (branche v08)** |
| 4 | Suivi, historique, annulation des missions dans le chat | Forte | Faible | Faible (annulation après « oui ») | **Fait (branche v08)** |
| 5 | Garde contre les appels répétés et délai par outil | Moyenne | Faible | Faible | **Fait (branche v08)** |
| 6 | État général « que faire » au tableau de bord | Moyenne | Faible | Nul (lecture) | **Fait (branche v08)** |
| 7 | Import documentaire en deux temps | Forte | Moyenne | Moyen (ingestion) | **Moteur et ligne de commande faits** ; interface de dépôt à faire |
| 8 | Inventaire de l'espace documentaire depuis le chat | Moyenne | Faible | Faible (lecture, racines) | **Fait (branche v08)** |
| 9 | Mise à jour llama.cpp + décodage spéculatif MTP mesurés | Moyenne à forte | Moyenne | Moyen | Téléchargement : décision du propriétaire |
| 10 | Plafond mémoire de `run_python` (prlimit) | Moyenne (sécurité) | Faible | Faible | Non fait (temps) — prochaine priorité |
