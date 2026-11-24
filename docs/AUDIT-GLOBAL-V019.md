# Audit global de FYGO OS — 24/11/2026 (après la fusion de la V0.19)

Périmètre : dépôt `~/workspace/fygo-os`, branche `main` (commit 1415634, « FYGO OS 0.19 en production (v019-rc2) ·
dernière version publiée 0.7.0 »). Audit **en lecture seule** : aucun fichier du dépôt modifié, aucun service redémarré,
requêtes locales en GET uniquement, bases SQLite ouvertes en `mode=ro`.

Légende des preuves : **mesuré** (constaté pendant cet audit, le 24/11 entre 10 h 45 et 11 h), **documenté** (chiffre
repris d'un rapport du dépôt, non refait ici), **configuré** (lu dans `fygo.toml`, une unité systemd ou le code).
Rien de ce qui suit n'a été simulé par l'audit ; les capacités « simulées » le sont dans FYGO lui-même.

---

## 1. Synthèse (une page)

**Socle solide et réellement en service.** Mesuré ce matin : `fygo doctor` « Tout est en ordre » ; 5 services actifs
(fygo-llm, fygo-ui, fygo-chat-adapter, fygo-chat, fygo-search) et 6 minuteurs actifs ; aucun redémarrage intempestif
(NRestarts = 0) ; toutes les interfaces n'écoutent que sur 127.0.0.1 ; la passerelle et l'adaptateur répondent 401 sans
clé ; toutes les pages du portail répondent 200 en moins de 2 ms (`/api/ressources` 0,79 s). La machine a redémarré le
18/11 à 11 h 49 et fygo-chat / fygo-search sont repartis seuls à 11 h 49 m 36 s : **le démarrage automatique, noté
« jamais observé » dans V0.1 et la ROADMAP, a en fait eu lieu**. Sauvegardes quotidiennes présentes jusqu'au 24/11 3 h 30,
plus des sauvegardes complètes vérifiées 14/14 avant chaque fusion, retours arrière par étiquettes `prod-avant-*`.

**Les automatismes tournent ; l'usage humain, presque pas.** Ce qui fonctionne chaque jour sans intervention : veille
Intelligence (11 exécutions « terminé », 17/11 → 24/11 ; 761 documents dans la base `veille-ia`), Observatoire IA
(4 collectes, dont 3 partielles, une journée manquée le 23/11), Surveillance (209 passages depuis le 23/11 15 h 43, aucun
trou > 400 s, 0,11 s de CPU, ≈ 40 Mio), sauvegarde. En revanche, dans `var/fygo.db` :
- **dernière mission : 19/11** (33 missions au total : 18 terminées, 10 « à relire », 3 échouées, 2 annulées — 55 % de
  réussite nominale) ;
- **dernier événement d'Assistant : 21/11 10 h 32** (2 499 réponses, presque toutes produites par les scripts de validation) ;
- dernière recherche RAG du chat : 19/11 ; derniers skills, pipelines, MCP : 19/11 ; dernière image : 20/11 ;
- Open WebUI : **1 compte, 23 conversations au total, dont 19 le 17/11, puis une par jour jusqu'au 21/11, aucune depuis**.

Depuis le 21/11, l'énergie de développement est allée à l'Observatoire et à la Surveillance (V0.13 → V0.19), c'est-à-dire
à des fonctions de supervision, pas aux fonctions d'usage.

**Le maillon faible de l'usage quotidien est l'Assistant.** En production (palier 4), sur le jeu de validation n° 8 gelé
(documenté, docs/V019-ASSISTANT-JEU8.md) : **12 réponses justes sur 40**, 8 fausses, 6 vides, 15 « sans fondement »,
8 réponses justes avec renvoi invalide ; latence médiane 17,6 s, p95 35,9 s. Le palier 5 / rc2 atteint 32/40 mais reste
**désactivé** (refus injustifiés ou p95 hors critère). À l'inverse, le RAG direct par base (modèles `fygo-rag-*` d'Open
WebUI) est solide : 27/28 exactes, 40/40 renvois fidèles, aucune fuite entre bases (documenté, 17/11).

**Beaucoup de fonctions sont construites puis laissées éteintes** : 17 interrupteurs de fonctionnalité recensés
(variables `FYGO_CHAT_*` absentes de l'unité de l'adaptateur — `Environment=` vide —, et clés `fygo.toml` à `false`/`off`).

**Décompte par catégorie (51 capacités, détail au § 2)** :

| Catégorie | Nombre |
|---|---|
| 1. Opérationnelle et validée | 15 |
| 2. Opérationnelle mais insuffisamment testée / peu utilisée | 14 |
| 3. Développée mais désactivée | 11 |
| 4. Expérimentale | 6 |
| 5. Simulée | 2 |
| 6. Non développée | 3 |

(Le détail des fonctions non développées citées par les ambitions — GraphRAG, audio, ComfyUI, OCR, QLoRA GPU, édition
par instruction, super-résolution IA, cluster, recherche web dans le chat — est regroupé en trois lignes au § 2.6.)

---

## 2. Tableau des capacités

Colonnes : capacité · catégorie (1 à 6) · preuve · dernière mesure / dernier usage réel · limite principale.

### 2.1 Assistant, chat, RAG, mémoire

| Capacité | Cat. | Preuve | Dernière mesure / usage | Limite principale |
|---|---|---|---|---|
| Open WebUI + adaptateur (`chat/adapter.py`), service permanent | 1 | fygo-chat et fygo-chat-adapter actifs (mesuré) ; adaptateur 401 sans clé (mesuré) ; historique relu après redémarrages (docs/V0.2.md) | service actif depuis le 21/11 8 h 20 ; dernière conversation 21/11 | 1 seul compte, quasi aucun usage humain constaté |
| RAG direct par base (`fygo-rag-<base>`) avec renvois | 1 | 27/28 exactes, 40/40 liens fidèles, 0 fuite (docs/CHAT.md, 17/11) ; 1 398 événements `chat_rag` | 19/11 (dernier `chat_rag`) | base `fygo-docs` figée au 18/11 (voir écarts) |
| Bases multiples cloisonnées, hybride lexical + sémantique, reclassement | 1 | 6 bases, 945 documents, 9 769 extraits (`fygo kb list`, mesuré) ; 0,96 au premier rang sur 31 questions (docs/V0.2.md) ; `[knowledge] rerank = true` | ajout quotidien dans `veille-ia` (dernier `kb_add` 24/11 7 h 02) | bases documentaires figées au 16-18/11 |
| Assistant à outils, palier 4 (production) | 2 | en service ; jeu n° 8 : **12/40 justes, 6 vides, 15 sans fondement** ; médiane 17,6 s, p95 35,9 s (docs/V019-ASSISTANT-JEU8.md, 24/11) | mesure 24/11 (instance d'essai) ; dernier usage réel 21/11 | qualité insuffisante pour un usage quotidien fiable : testé abondamment, mais **non validé comme fiable** |
| Assistant palier 5 / rc2 (P1–P4, relance finale, revérification avant abstention) | 3 | `FYGO_CHAT_P*`, `FYGO_CHAT_FINAL_RETRY`, `FYGO_CHAT_ABSTAIN_RECHECK` absentes (`systemctl --user show fygo-chat-adapter -p Environment` vide, mesuré) ; rc2 : 32/40, 7 critères sur 8 | 24/11 (jeu 8) | p95 41,7 s (+5,8 s pour +5 s permis) ; décision du propriétaire |
| Variantes CLARIFY, WIDEN, CITE_REPAIR, DECOMPOSE, SECOND_LOOK, recherche en plusieurs étapes (`FYGO_CHAT_RESEARCH`) | 3 | variables d'environnement à `1` requises (chat/experimental.py, chat/tools.py) ; mesurées et non retenues (CHANGELOG 0.10, V0.11) | 20/11 | gain non démontré |
| Sélection automatique des bases, `@base`, choix expliqué | 2 | lot B fusionné (CHANGELOG 0.8) ; essai réel 7/7 par l'adaptateur | 19/11 | règle de restriction mesurée et écartée (`chat/eval_autobase.py`) |
| Mémoire conversationnelle contrôlée | 3 | `chat/convmemory.py`, `FYGO_CHAT_MEMORY=1` requis, non positionné (mesuré) | — | jamais activée en production |
| Mémoire des agents (leçons, rappel hybride) | 2 | table `memories` : 112 entrées (mesuré) ; outil `memory_search` 18 appels | dernier `memory_search` 16/11 | quasiment plus sollicitée depuis le 16/11 |
| RAG bilingue (requête doublée en anglais) | 3 | `[knowledge.bilingual] enabled = false` (configuré) ; 470 événements `kb_bilingual` le 18/11 | 18/11 | désactivé |
| Ingestion de documents (PDF, XLSX, PPTX, texte ; Docling pour les tableaux) avec citations | 1 | mission n° 11 réussie ; ADR-036, ADR-040 ; `fygo ingest` | 16/11 (dernier `ingest`) | DOCX peu essayé ; PDF numérisés non pris en charge (pas d'OCR) |

### 2.2 Agents, missions, skills, MCP, pipelines, données

| Capacité | Cat. | Preuve | Dernière mesure / usage | Limite principale |
|---|---|---|---|---|
| Missions autonomes (plan, exécution outillée, relecteur, reprise du plus fort) | 2 | 33 missions : 18 `done`, 10 `needs_review`, 3 `failed`, 2 `cancelled` (mesuré) ; porte de sortie V0.19 : 17/17 scénarios (docs/V019-MISSIONS-FIABILITE.md), fusionnée ce matin | dernière mission **19/11** | 55 % de réussite nominale ; porte de sortie jamais exercée en production ; audit V0.19 : 4 « terminées » sans preuve |
| Missions lancées depuis le chat sur confirmation, unité systemd séparée, reprise après interruption | 2 | missions n° 21 à 23, 7/7 reprises réelles ; 28 événements `chat_mission` | 20/11 | une mission à la fois ; peu d'essais réels |
| Contrôles indépendants des livrables (`fygo mission --verify`, `checks`) | 2 | 30 événements `checks` ; 12 missions revérifiées (ADR-054) | 19/11 | relecteur a accepté 2 erreurs factuelles (V010-FEATURES § 6) |
| Confirmation du plan, blocage sur chiffre introuvable | 3 | `[missions] plan_confirmation` absent, `claims_blocking = false` (configuré) | — | décision du propriétaire |
| Rôles dynamiques (13 rôles), délégation, étapes parallèles | 4 | missions n° 12, 13, 24-27 ; 7 événements `parallel` | 19/11 | livrables multi-agents souvent rejetés (n° 12, 13, 16, 18 « à relire ») |
| Critique croisée / délibération à arbitre (`fygo panel`) | 4 | **1** seul événement `panel` (16/11, mesuré) | 16/11 | apport jamais mesuré sur une suite |
| Skills (format Agent Skills, 10 skills, versions, tests, droits) | 1 | 10 skills (`skills/`), 266 `skill_run` réels ; `fygo skills test` (ADR-045) | 19/11 | aucun usage depuis le 19/11 |
| Sélection automatique des skills | 4 | 60 événements `skills_selected` ; seuil réglé sur 5 objectifs (docs/V0.2.md) | 19/11 | jamais évaluée sur une suite |
| Pipelines pré/post-traitement (`confidentiel`, `reponse-sourcee`, `extraction-json`) | 2 | 3 pipelines, 25 `pipeline_run` réels (mesuré) | 19/11 | anonymisation : ne reconnaît pas les noms propres |
| Client MCP sous Guardian (serveurs `time`, `git` sous bwrap) | 1 | `fygo mcp-client list` (mesuré) ; 35 `mcp_call` ; 17 outils enregistrés | 19/11 | deux serveurs de référence seulement, aucun serveur utile au quotidien |
| Serveur MCP de FYGO (stdio, 12 outils) | 2 | vérifié avec le client officiel (`scripts/mcp-client-check.py`) | 16-17/11 | aucun client réel branché en usage (Claude Desktop, IDE…) |
| Analyse de données (`fygo data`, journal de calcul vérifiable, exports) | 2 | oracle indépendant 46/46 (docs/V010-FEATURES.md) ; mission n° 26 | 19/11 | accessible seulement en ligne de commande ou par mission |
| Outils de données dans le chat (`data_analyse`, `data_query`) | 3 | `[chat] outils_donnees` absent → faux (chat/tools.py l. 451) | — | décision du propriétaire |

### 2.3 Création d'images et multimédia

| Capacité | Cat. | Preuve | Dernière mesure / usage | Limite principale |
|---|---|---|---|---|
| Texte → image local (Z-Image Turbo, sd-cli Vulkan, sous bwrap), depuis le chat sur confirmation | 1 | 7/7 par Open WebUI (`chat/validate_images.py`), 1024² en 34,5 s ; 16 `media_generated`, 190 fichiers dans `var/media/chat` (mesuré) | 20/11 | un seul modèle d'image |
| Édition (inpainting, outpainting, variante, agrandissement Lanczos, versions) en ligne de commande | 2 | réel : inpainting 32-34 s, hors masque ≈ 40,5 dB (docs/V010-FEATURES.md) | 20/11 | pas de super-résolution IA ; pas d'édition par instruction |
| Édition d'image depuis le chat / par les agents | 3 | `[creative.edit] chat = false`, `agents = false` (configuré) | — | décision du propriétaire |
| Texte → vidéo courte (Wan 2.1 1.3B) | 4 | un seul essai : 33 images en 102 s, `var/creative/voilier-1.webm` | 17/11 | qualité limitée ; hors chat |
| Arbitrage mémoire GPU LLM / RAG / multimédia (contrôle d'admission) | 2 | `fygo/resources.py`, ADR-059 ; refus tracés (`chat_media_refused` × 3) | 17/11 | stratégie de déchargement à la demande non activée (V012-RESSOURCES) |

### 2.4 Modèles, routage, budget, calcul, adaptation

| Capacité | Cat. | Preuve | Dernière mesure / usage | Limite principale |
|---|---|---|---|---|
| Inférence locale GPU (llama-server routeur, Vulkan, 3 modèles + embed + rerank, veille après 900 s) | 1 | `fygo doctor` OK (mesuré) ; bancs : gpt-oss-20b 75 t/s, qwen3.6 61 t/s, gpt-oss-120b 53 t/s (`intel.db`, benches) | 24/11 | réveil 4 s (20b) à 21 s (120b) après 15 min d'inactivité ; 82-85 °C sous charge |
| Routage Brain par scores mesurés | 1 | `model_scores` : 22 scores ; missions n° 6 à 11 (docs/V0.1.md) | 19/11 | scores datant du 16/11 |
| Routage conseillé (`fygo route`) | 3 | `[routing] advisory = false` (configuré) | 20/11 | accord 30 % avec le meilleur choix : pas fiable |
| Modes d'orchestration hybrides (local-first, hybrid, cloud-first) | 5 | `[brain] mode = "local-only"` ; seul fournisseur distant = `sim-cloud` (configuré) | 16/11 (`hybrid-demo`) | aucun fournisseur réel |
| Budget Manager (réservation, plafonds, repli local) | 5 | `budget_ledger` : 5 lignes, toutes simulées ; `fygo budget` : 0 € / 0 requête (mesuré) | 16/11 | prix fictifs ; logique éprouvée sur 12 fils concurrents seulement |
| Options de performance (`ubatch = 2048`, décodage spéculatif n-grammes) | 3 | `llm_server.ubatch` commentée ; spéculatif absent de `fygo.toml` | 24/11 (−9,8 % premier jeton) | redémarrage de fygo-llm, VRAM non mesurée |
| Adaptation LoRA (registre, entraînement réel CPU) | 4 | 1 adaptateur `fygo-cli-v1` sur SmolLM2-360M, `enabled = 0` (mesuré) | 16/11 | jamais servi ; pas de GPU (QLoRA/ROCm non essayés) |

### 2.5 Évolution, veille, supervision, sécurité, exploitation

| Capacité | Cat. | Preuve | Dernière mesure / usage | Limite principale |
|---|---|---|---|---|
| Evolution (proposer, mesurer, promouvoir avec accord, retour arrière) | 4 | `fygo evolve list` : 2 expériences « eligible », jamais promues (mesuré) | 16/11 | aucune nouvelle expérience depuis 8 jours ; décision en attente |
| Veille IA quotidienne (Intelligence : inventaire, collecte, analyse, synthèse) | 1 | `intel.db` : 11 exécutions, toutes « terminé », 1 568 éléments, 101 sources ; minuteurs 6 h 15 et 7 h/9 h actifs (mesuré) | 24/11 7 h 02 | contenu non vérifié (base séparée, hors choix automatique) |
| Observatoire IA (GitHub, modèles, classements, tarifs) | 2 | 4 collectes (3 partielles : quota GitHub, HTTP 500, délai LMArena) ; collecte du 23/11 manquée → 3 incidents, résolus 24/11 (mesuré) | 24/11 7 h 42 | 476 prix non vérifiés ; tendances à J+7 seulement |
| Surveillance (collecteur 5 min, incidents, historique, bilan 24 h) | 2 | 209 passages, 0 trou, 55 contrôles, 3 incidents vrais positifs (mesuré) ; `fygo surveillance etat` : « ok » | 24/11 10 h 45 | < 24 h d'observation ; bilan prévu le 24/11 à 16 h ; ntfy inactif |
| Guardian : permissions par rôle, exécution isolée bwrap sans réseau, journal | 1 | doctor « isolation bwrap » OK ; 1 386 `py_run` isolés (mesuré) ; campagnes adverses (docs/V012-SECURITY-CAMPAGNE.md) | 19/11 | contrôles « modèle » probabilistes (injection) |
| Authentification par clé (passerelle, adaptateur), boucle locale | 1 | `/v1/models` 401 sur :8090 et :8091 ; écoute 127.0.0.1 seulement (mesuré) | 24/11 | — |
| Garde de sortie du chat (aucune image externe) | 1 | active par défaut, 10/10 de bout en bout (CHANGELOG 0.10) | 20/11 | — |
| Identité web par session et actions web (annuler, reprendre, déposer des fichiers) | 3 | `[ui] auth = "off"`, `actions = false` → 403 « actions web désactivées » ; `web_sessions` : 0 ligne (mesuré) | — | console des missions et import guidé inutilisables dans le navigateur |
| Identité par compte Open WebUI (JWT signé, rôle par compte, isolation) | 3 | `[chat] identity = "off"`, `[chat.users]` vide (configuré) ; 11 tests anti-fuite | — | un seul compte ; multi-utilisateur non activé |
| Sauvegarde quotidienne et retour arrière | 1 | `fygo-backup.timer` actif ; `~/backups/fygo-20261124-033000.db` + Open WebUI ; sauvegardes complètes vérifiées 14/14 (dernière 24/11 10 h 47) ; étiquettes `prod-avant-v012…v019` | 24/11 | restauration complète exercée seulement dans un clone (V0.7) |
| Portail, dashboard, Découvrir, À propos, `/labo`, `/missions` | 1 | 200 en < 2 ms (mesuré) ; Firefox 1 280 / 390 px, 0 erreur JS (NIGHT_REPORT_12H) ; version unique (`fygo status`) | 24/11 | usage humain non mesurable (aucun journal d'accès) |
| Recherche web locale (SearXNG, filtre de fuite, trafilatura) pour les agents | 2 | fygo-search actif ; 64 `web_search`, 43 `web_fetch` (mesuré) ; missions n° 7 et 11 | 17/11 | filtre de motifs, pas une garantie ; réservée aux missions |

### 2.6 Non développé (ambitions des directives)

| Capacité | Cat. | Preuve | Limite |
|---|---|---|---|
| Recherche web, dépôt de documents et Creative vidéo **dans le chat** | 6 | aucun outil web dans `chat/tools.py` (REGISTRY, mesuré) ; « planifié » dans docs/V0.2.md | l'utilisateur doit passer par une mission ou la CLI |
| GraphRAG / LightRAG, OCR des PDF numérisés, audio (transcription, synthèse) | 6 | « planifié » (docs/V0.2.md, V010-FEATURES § 5) ; aucune brique installée | — |
| Multimédia avancé : ComfyUI, édition par instruction, super-résolution IA, LoRA d'image, image → vidéo ; QLoRA/LoRA GPU ; cluster | 6 | ROADMAP V0.3 et jalon 6 ; téléchargements (FLUX.2 klein, Real-ESRGAN) en attente d'accord | — |

---

## 3. Écarts entre ambitions et usage quotidien

Ce qui manque pour qu'une personne utilise FYGO OS tous les jours. Chaque point distingue ce qui est **testé**,
**simulé** ou seulement **envisagé**.

### 3.1 Fiabilité

1. **L'Assistant, porte d'entrée principale, répond juste une fois sur trois** (testé : 12/40 au palier 4, 6 réponses
   vides, 15 sans fondement). La correction existe (testé : 32/40 au palier 5 + revérification), mais reste bloquée par un
   critère de latence p95 dépassé de 0,8 s. Tant qu'elle n'est pas tranchée, l'utilisateur quotidien rencontre surtout le
   mauvais comportement.
2. **Les missions ne sont pas assez sûres pour qu'on leur délègue** (testé : 18 terminées sur 33, 10 « à relire », relecteur
   qui accepte des erreurs factuelles). La porte de sortie V0.19 (17/17 scénarios) vient d'être fusionnée et **n'a encore
   été exercée sur aucune mission de production**.
3. **Les garde-fous utiles sont éteints** : confirmation du plan, blocage des chiffres introuvables (envisagé → décision du
   propriétaire). Une mission peut toujours se dire « terminée » sur un livrable faible (constaté sur n° 9 et dans l'audit V0.19).
4. **Thermique** : 82,8 °C CPU / 85 °C GPU pendant les séries (testé) ; l'usage intensif quotidien n'a pas été mesuré.

### 3.2 Rapidité

5. **Réponse de l'Assistant : médiane 17,6 s, p95 35,9 s** (testé, jeu 8) ; sur l'ensemble des événements enregistrés,
   médiane 9 s, p95 34,6 s (mesuré). C'est lent pour une conversation courante. À cela s'ajoute un réveil de 4 s (20b) à
   21 s (120b) après 15 min d'inactivité (documenté, V012-RESSOURCES).
6. Les gains de performance identifiés (`ubatch` −9,8 % sur le premier jeton, décodage spéculatif +13 à +41 % sur le
   documentaire) sont **testés mais non activés**.
7. Une image prend 34,5 s, une vidéo 102 s pour une qualité limitée (testé) : acceptable pour la démonstration, pas pour
   un usage créatif régulier.

### 3.3 Découvrabilité

8. **Deux interfaces sans lien d'identité** : le portail/dashboard (:8090, sans authentification) et Open WebUI (:8092,
   compte propre). Les fonctions sont réparties entre chat, CLI et pages web ; plusieurs ne sont accessibles qu'en ligne
   de commande (analyse de données, édition d'image, `panel`, `plan`, Evolution, LoRA).
9. **L'Assistant ne connaît pas la FYGO actuelle** : la base `fygo-docs` a été indexée le 18/11 (mesuré : 36 documents,
   dernier ajout 18/11 10 h 29) ; docs/GUIDE.md, docs/ADMINISTRATION.md, docs/FAQ.md et README.md ne mentionnent ni la
   Surveillance ni l'Observatoire (0 occurrence, mesuré). Six versions (0.13 → 0.19) sont invisibles pour qui demande de l'aide.
10. La documentation de référence est éclatée (≈ 120 fichiers dans `docs/`, 7 NIGHT_REPORT, HANDOVER de 858 lignes) ;
    docs/V0.2.md, docs/V0.1.md et la ROADMAP (mise à jour au 16/11) ne reflètent plus l'état réel (ex. démarrage
    automatique observé le 18/11 mais toujours noté « jamais observé »). Aucun document unique « utiliser FYGO au quotidien ».
11. 17 interrupteurs de fonctionnalité dispersés entre variables d'environnement et `fygo.toml` : l'utilisateur ne voit
    pas ce qui existe mais est éteint, ni pourquoi (la page À propos en recense une partie).

### 3.4 Intégration

12. **Le chat n'offre pas la recherche web, ni le dépôt de documents, ni l'analyse de données, ni l'édition d'image**
    (non développé pour le web ; développés mais désactivés pour données et édition). Pour la plupart des besoins
    quotidiens, l'utilisateur doit sortir du chat.
13. **Console web inopérante pour agir** : annuler, reprendre une mission ou déposer un fichier depuis le navigateur
    renvoie 403 tant que `[ui] auth = "off"` / `actions = false` (configuré).
14. **Mémoire conversationnelle éteinte** (`FYGO_CHAT_MEMORY`) : chaque conversation repart de zéro, alors que la
    mémoire des agents (112 leçons) n'est plus sollicitée depuis le 16/11.
15. **Aucun client MCP réel** ne consomme le serveur MCP de FYGO ; côté client, seuls deux serveurs de démonstration
    (`time`, `git` sur un dépôt d'exemple) sont branchés : pas d'accès aux fichiers, à l'agenda ou à la messagerie de
    l'utilisateur.
16. **Bases de connaissances figées** : en dehors de `veille-ia`, aucune base n'a reçu de document depuis le 18/11 ; aucun
    flux d'alimentation régulier par l'utilisateur.
17. **Fonctions hybrides et budget : simulées** — aucun fournisseur distant réel ; c'est conforme à la directive (0 €),
    mais cela signifie qu'aucune tâche ne peut aujourd'hui dépasser la capacité des modèles locaux.
18. **Un seul utilisateur** : identité par compte et rôles préparés, non activés ; Open WebUI ne compte qu'un compte.

### 3.5 Constats d'exploitation (pour mémoire, mis à jour par le coordinateur le 24/11 vers 11 h 15)

- L'aperçu isolé `essai v019` (127.0.0.1:8098) a été **arrêté et supprimé** après l'audit.
- `fygo-watch.timer` n'apparaît plus dans les minuteurs actifs (remplacé par la veille Intelligence, CHANGELOG 0.8) mais
  ses unités restent installées.
- Journaux : seules erreurs des 48 dernières heures = `pasta` (réseau du conteneur, 23/11 15 h) et un échec HTTP d'un moteur
  SearXNG tiers (24/11 6 h 16) ; aucune erreur applicative FYGO.
- `release-check` relancé **sur main après la fusion** (24/11 vers 11 h) : **11 critères sur 11**, 1 021 tests OK.

## 4. Méthode et commandes utilisées (reproductibles)

- `python3 -m fygo doctor`, `fygo version`, `fygo status`, `fygo budget`, `fygo evolve list`, `fygo mcp-client list`,
  `fygo kb list`, `fygo surveillance etat` (hors bac à sable, lecture seule).
- `systemctl --user list-units 'fygo*' --all`, `list-timers`, `show … -p ActiveEnterTimestamp,NRestarts,Environment`,
  `journalctl --user -u 'fygo-*' --since -48h -p err` ; `uptime -s` (18/11 11 h 49).
- `curl` en GET sur 127.0.0.1:8090 (12 routes), :8091, :8092 ; `ss -ltn`.
- SQLite en `file:…?mode=ro` : `var/fygo.db` (missions, events, kb_*, memories, adapters, budget_ledger), `var/intel.db`
  (runs, obs_collects, benches), `var/surveillance.db` (runs, incidents, deploiements),
  `var/openwebui/data/webui.db` (décomptes seulement : comptes, conversations par jour — aucun contenu lu).
- Non lus : `var/openwebui/admin-credentials`, `var/chat-adapter-key`, `var/llm-api-key`.
