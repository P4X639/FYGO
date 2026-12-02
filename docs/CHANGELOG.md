# CHANGELOG

## 0.1.0 — 2026-11-15
Première version fonctionnelle.
- Compute : llama-server en mode routeur piloté par le registre ; profils cpu/gpu ; llama-bench.
- Brain : routage par scores mesurés, escalade, validation croisée.
- Agents : quatre rôles, boucle d'outils, orchestration de missions avec leçon mémorisée.
- Memory : SQLite FTS5 + vecteurs, fusion RRF.
- Guardian : permissions par rôle, confinement, exécution isolée (bwrap), audit, clé d'API locale.
- Evolution : propose / measure / promote (accord humain) / rollback.
- Discovery : veille GitHub et Hugging Face.
- Interface de supervision, CLI, sauvegarde, 24 tests.

## 0.2.0 — 2026-11-15
- `fygo autotune` et profil `auto` : choix mesuré CPU / Vulkan / ROCm par modèle, appliqué
  par le serveur et pris comme coût par le routeur.
- `fygo doctor`, `fygo report`.
- Suite d'évaluation `hard` ; réponse brute conservée pour les tâches échouées.
- Détection et second essai des réponses vides par raisonnement tronqué.
- Mesure des pics de mémoire résidente et de VRAM pendant les benchmarks.

## 0.3.0 — 2026-11-15
- GPU Vulkan en service ; base CPU mesurée avec `-dev none` ; mémoire GPU incluant le GTT.
- Suite d'évaluation agentique à tests cachés ; catégorie `agent` pour router le développeur.
- Relecteur sur preuves, avec accès en lecture à l'espace de travail.
- Passerelle compatible OpenAI (`fygo-auto`, `fygo-fast`) sur le port de l'interface.
- Boucle d'agent : relance du développeur muet, second tirage sur appel d'outil mal formé.
- Exécution du code des agents avec imports locaux (`-E -s`).
- `models_max = 3` et marge de VRAM ; gpt-oss-120b ajouté au registre.

## 0.4.0 — 2026-11-15
- Suite agentique à 23 tâches (jeux `reglage` et `controle`), `--repeat`, `--split`, `--only`.
- Missions : routage par difficulté, reprise par le modèle le plus fort après refus du
  relecteur, repli d'étape quand un modèle échoue, espace de travail par mission.
- Recherche web : SearXNG local (service `fygo-search`), outil `web_search`, lecture des
  résultats sous contrôle (https, adresses publiques, redirections revalidées).
- Serveur MCP stdio (`fygo mcp`).
- Passerelle : diffusion progressive réelle (relais du flux SSE du serveur d'inférence).
- Interface : détail chronologique d'une mission, plan de calcul, constats, évaluations.
- Evolution : `sync`, refus d'un candidat périmé, métrique agentique depuis un clone.
- Corrections de fond : un seul emplacement d'inférence par modèle (contexte partagé qui
  débordait) ; limite de génération des agents à 8 192 jetons (les longs fichiers étaient
  coupés, d'où les faux « appels mal formés ») ; compaction du contexte ; `fs_read` paginé.

## 0.5.0 — 2026-11-16 (candidate à la livraison « FYGO OS V0.1 »)
- Dashboard architectural `/dashboard` alimenté par les données réelles (ADR-043).
- `fygo release-check` : dix critères objectifs de fin (docs/V0.1.md).
- Missions sur dépôt Git, `evolve develop`, ingestion de documents avec citations, recherche web
  filtrée, veille et sauvegarde planifiées, serveur MCP vérifié (ADR-033 à 040).
- Boucle d'agent : réflexion bornée par modèle, outil `fs_edit`, appel d'outil invalide
  neutralisé dans l'historique, conclusion demandée à l'épuisement du quota (ADR-041, 042).

## 0.6.0 — 2026-11-16 (préversion « FYGO OS V0.2 », étiquette `fygo-os-v0.2-pre`)
Périmètre et état réel de chaque fonction : docs/V0.2.md. Rien de la V0.1 n'est retiré.
- Memory : bases de connaissances multiples (`fygo kb`), recherche hybride avec reclassement local, citations contrôlées, outil `kb_search`.
- Skills : format Agent Skills, dix skills testés, sélection automatique (`fygo skills`).
- Pipelines déclaratifs de pré et post-traitement (`fygo pipeline`).
- MCP : client sous contrôle du Guardian (`fygo mcp-client`) ; serveur porté à 12 outils.
- Agents : huit rôles spécialisés, étapes parallèles sur modèles distincts, délibération à arbitre (`fygo panel`).
- Brain : cinq modes d'orchestration ; gestionnaire de budgets (`fygo budget`) ; fournisseur distant **simulé** (`fygo hybrid-demo`).
- Adaptation : entraînement LoRA hors noyau (`adapt/`), registre d'adaptateurs (`fygo adapters`).
- Dashboard : skills, bases, MCP, pipelines, budgets, adaptateurs, état déclaré de chaque fonction.
- Correctif : le Guardian d'une mission hérite des bases, des skills et du registre MCP.

## 0.7.0 — 2026-11-17 (publiée, étiquette `v0.7.0` ; validation : docs/RAPPORT-VALIDATION-V0.7.md)
- Consolidation (17/11 après-midi) : version unique stable / développement / commit (`fygo/version.py`, `fygo version`,
  `/api/version`, étiquette `v0.6.0`, critère 11 de `release-check`, ADR-057) ; reclassement tracé des missions
  (`fygo mission --reclassify`, n°14, 19, 21 → `needs_review`) ; contrôles : juge le plus rapide des meilleurs non-auteurs,
  écart déclaré dans le livrable laissé à un humain ; missions du chat dans une unité systemd à part, interruption
  détectée, reprise sur confirmation (`mission_resume`), erreurs du modèle signalées, `fygo-chat` en `Wants=` (ADR-058) ;
  `chat/validate_resilience.py` ; docs/V0.8.md.
- Révocation des sessions Open WebUI (incident du jeton) ; consignes de forme retirées de la requête RAG ; aide, inventaire,
  sources « citées sur fournies » ; images depuis le chat préparées, non activées (ADR-059).
- Mission V0.7 : contrôles indépendants des livrables (`fygo/checks.py`, `fygo mission --verify`, ADR-054) ; FYGO Assistant
  dans le chat (`chat/assistant.py`, `chat/validate_assistant.py`, ADR-055) ; routage expliqué (`fygo plan`, ADR-056) ;
  dashboard : section « Chat », contrôles des missions ; rôle Guardian `chat`.
- Dashboard : section « Sous-système RAG » (parcours sources → réponse sourcée vérifié dans le code, composants, usage, bases,
  méthodes de recherche mesurées, évaluations) et RAG mis en évidence ou regroupé dans le graphe d'architecture (ADR-053).
- FYGO Creative (texte → image, texte → vidéo), correctifs des renvois dans les missions : voir docs/CREATIVE.md et NIGHT_REPORT.md.
- FYGO Chat (prototype, hors noyau) : `chat/adapter.py` (adaptateur compatible OpenAI vers le RAG existant, droits du rôle
  `chat`, liens d'extraits signés), `scripts/openwebui.sh` (Open WebUI v0.13.3 en conteneur sans privilège),
  `chat/validate.py`, `chat/screenshots.py`, unités proposées dans `deploy/`, 11 tests. Aucune ligne de `fygo/` modifiée. ADR-052, docs/CHAT.md.
- Publication : numéro 0.7.0 (`fygo/__init__.py`), étiquette annotée `v0.7.0` ; sauvegarde complète restaurable
  (`scripts/fygo-snapshot.py`, vérifiée 14 / 14) ; retour à la 0.6.0 documenté et exercé dans un clone (docs/ROLLBACK.md).

## 0.8 — 2026-11-19 (fusionnée sur `main`, non publiée ; version stable : 0.7.0)
- Plan par lots indépendants : docs/V0.8.md.
- Page « Découvrir FYGO » (`/dashboard/decouvrir`, 18/11) : fiche d'identité, présentation, objectifs et état réel des
  fonctions, histoire tirée de Git, architecture, guide (docs/GUIDE.md, commandes vérifiées), développement et open source
  (dépôt distant « Non renseigné », licence « Non définie »), feuille de route, FAQ (docs/FAQ.md), recherche et lecture
  de la documentation `fygo-docs`, « Demander à FYGO » par rubrique ; ADR-065.
- Veille (18/11) : base RAG `veille-ia` (sources, dates, statut ; hors choix automatique par `[knowledge] auto_exclude`) ;
  ancienne minuterie `fygo-watch` remplacée ; nouvel essai unique après limitation de débit (arXiv) ; recherche pendant
  la frappe et affichage mobile corrigés dans les pages ; banc « complet » (long contexte, 33 questions de qualité,
  43 questions RAG, intervalles de confiance) ; comparaison au-delà du bruit (`fygo intel compare`, page Bancs) ;
  protocole de nouvelle version de llama.cpp sans toucher à la production (`fygo intel candidate`) ; analyse ROCm.
- Lots A et B (en cours) : choix des bases (automatique ou manuel) et du modèle expliqués sous chaque réponse ; documents
  utilisés ; renvois de l'assistant cliquables, extraits consultés montrés ; progression des missions ; sélecteur réduit
  (script, non appliqué). Règle de restriction des bases mesurée et écartée (`chat/eval_autobase.py`).
- FYGO s'explique lui-même : docs/ADMINISTRATION.md (commandes exécutées par `scripts/check-admin-guide.py`),
  docs/REFERENCE-CLI.md (générée), base `fygo-docs` (contrôle de secrets), documentation fournie d'office à l'assistant,
  assistant modèle par défaut ; ADR-061.
- Validation par Open WebUI sans le mot de passe du propriétaire : compte technique de test temporaire
  (`scripts/openwebui-test-account.py`, `chat/owui_session.py`), mot de passe administrateur saisi sans écho, jamais
  enregistré ; `chat/validate_v08.py` ; ADR-062. Assistant 12 / 12 sur les questions d'administration.
- FYGO Intelligence & Optimization (`fygo/intel/`, ADR-063) : inventaire daté et comparable, veille quotidienne sur 48
  sources publiques approuvées, recommandations explicables par nature de preuve (pondérations modifiables), banc
  reproductible, pages Veille IA / Innovations / Optimisation / Inventaire / Bancs dans le dashboard, « Demander à FYGO »,
  minuteries 6 h 15 et 7 h avec reprise. docs/INTELLIGENCE.md section 8.
- Lot G (préparé, désactivé) : identité signée d'Open WebUI vérifiée par l'adaptateur (`chat/identity.py`), rôle Guardian par
  compte, isolation des bases, liens, outils, propositions, images, missions ; `[chat]` dans fygo.toml ; ADR-060.

## 0.9 — 2026-11-20 (release candidate `v09-rc1`, fusionnée sur `main` avec la 0.10 ; non publiée)
- Détail : NIGHT_REPORT_V09.md, docs/INTEGRATION-V09.md.
- Sécurité : 12 défauts corrigés, dont l'injection d'option dans le lancement de mission ; identité web préparée et
  **désactivée** (docs/SECURITE-WEB.md).
- Interface : console des missions (annulation, reprise), import guidé depuis le navigateur, portail des services, `/labo`.
- Assistant : palier 5 (P1–P4, libellés de renvoi, `FYGO_CHAT_FINAL_RETRY`), désactivé par défaut.
- Données : `fygo data`, `report-doc`.
- Modèles : routage en mode conseil (désactivé), essais isolés (`scripts/essai.py`).

## 0.23 (complément du 02/12) — licence Apache 2.0 (ADR-085)
- FYGO OS est distribué sous licence Apache 2.0 : fichiers `LICENSE` (texte officiel) et `NOTICE`, section « Licence »
  du README, `docs/LICENSES.md`, `LICENCES-TIERS.md`, FAQ et SECURITY actualisés ; `[project] license = "Apache-2.0"`.
- Les composants, modèles et contenus de tiers gardent leurs licences. Historique et résultats d'évaluation inchangés.

## 0.23 (complément du 01/12) — clés locales LS-6 et LS-7 (fusions 4ba92fa et bb666c8 ; activées ; retour : `prod-avant-cles-locales`)
- Refus de démarrer (code 78) si une clé est absente, inutilisable ou révoquée, ou si le registre déclaré est inutilisable.
- `python3 -m chat.cle` : vérifier, créer ou remplacer une clé explicitement ; `scripts/cles-revoquees.py` : registre et
  restauration sans les clés de l'adaptateur. Procédures : `docs/CLES-LOCALES.md` (ADR-084).

## 0.23 (complément du 28/11) — V0.28 et M1-C intégrées (fusions bf0b080 et 1730497 ; retour : `prod-avant-v028`, `prod-avant-m1c`)
- V0.28 : accueil du portail réduit, pages Aide, Signaler et Signalements, `/signaler` dans le chat, messages réécrits,
  guide corrigé ; **sélecteur simplifié** actif (3 entrées : FYGO, FYGO approfondi, FYGO sans documents ;
  `40-modeles.conf`) ; **bandeau de navigation** et 5 suggestions d'accueil dans Open WebUI (`30-nav.conf`). Budget
  temporel du mode approfondi inchangé.
- M1-C : le parcours rc5 servi gagne les garde-fous communs (appel identique non réexécuté, plafond de 4 par outil,
  délai des outils lents, validation des outils de données, texte des propositions selon le type) ; profil versionné
  `chat/profil.py` (11 variables) contrôlé par `release-check` (critère 3) ; tests ignorés publiés ; base d'évaluation
  obligatoire, jamais la production.

## 0.23 (complément du 27/11) — fichiers téléchargeables depuis le chat (`v025-livrables`, fusionnée : cbb7550, retour `prod-avant-v025`)

- **En production :** CSV, XLSX (formules compilées par FYGO), DOCX, PPTX, PDF depuis une demande, une pièce jointe ou
  une base RAG nommée ; indépendant des outils de données (toujours désactivés). `[chat] livrables_formats` active chaque
  format séparément. Essai réel : 7/7 sur le code final, 35/35 réponses servies par gpt-oss-20b. docs/V025-LIVRABLES-CHAT.md.
- `produire_fichier` (outil de l'Assistant) n'est plus proposé sans les outils de données.

## 0.23 — 2026-11-27 (`v023-rc1`, **fusionnée le 27/11** (7791a6b, retour : `prod-avant-v023`) ; en production : XLSX et PPTX dans le chat (26/11), OCR des PDF numérisés (27/11) ; livrables, outils de données et identité désactivés ; rapport : NIGHT_REPORT_V023_V024.md, bilan chiffré : docs/V023-EFFICACITE.json)
- En production (26/11, accord du propriétaire) : fusion de la 0.22 ; documents XLSX et PPTX dans le chat (`[chat] documents_office`).
- Candidate, tout désactivé par défaut :
  - Assistant : jeu indépendant n° 13 gelé ; comparaison de trois modèles (20b 88,3 %, qwen3.6 96,3 % mais 2,3 fois plus lent, 120b 85 %) ; production inchangée.
  - Documents : OCR mesuré (CER 1,1 % sur un PDF numérisé propre) ; livrables téléchargeables CSV, XLSX, DOCX, PPTX et PDF (`[chat] livrables`).
  - Outils de données : contournement par rc5 corrigé, refus et demandes de précision ; jeu de 65 scénarios à 91,4 % : activation non autorisée.
  - Missions : `git_read` durci, filtre de sortie corrigé, réessai, réaffectation locale, disjoncteur, `fygo mission --recover` ; 27/30 en essai.
  - Identité : pont vers le portail, révocation par compte, permission `supervision.lire` ; navigation commune à 8 entrées.
  - Surveillance : compteurs d'usage sur 24 h ; garde thermique (CPU 95 °C, NVMe 85 °C).

## 0.22 — 2026-11-26 (`v022-rc1` fusionnée sur `main` le 26/11, palier 1, accord du propriétaire ; rapport : NIGHT_REPORT_V022.md)

- En production depuis le 26/11 (accord du propriétaire) : fusion de `v021-rc1` ; Assistant palier 5 rc5 (jeu n° 12 :
  35/40, 0 vide, p95 25,4 s, 8 critères) ; documents joints dans le chat avec l'extracteur FYGO pour Open WebUI ; recherche
  web sur demande explicite ; `fygo-watch.timer` activé ; drop-ins versionnés dans `deploy/dropins/`.
- Candidate `v022-rc1` (non fusionnée) : parcours documentaire (pages et sections dans les renvois, questions de suite,
  suppression, messages lisibles, XLSX et PPTX sur option) ; outils de données « mixte » (55 scénarios : bon outil 100 %,
  bout en bout 97,8 %, désactivés) ; missions — données collées jointes et contrôle « entrées » (chiffres inventés
  corrigés) ; garde `--help` sur tous les points d'entrée (368 commandes auditées) ; refus des liens physiques ; étude J5 ;
  guide docs/DEMARRAGE-RAPIDE.md ; bilan V0.22 dans l'onglet Efficacité.

## 0.21 — 2026-11-26 (`v021-rc1` fusionnée sur `main` le 26/11, palier 1, accord du propriétaire ; rapport : NIGHT_REPORT_V021.md)

- En production depuis le 25/11 (accord du propriétaire) : fusion de `v020-rc1` ; bascule de `fygo-docs` vers la nouvelle
  indexation (517 extraits, tous vectorisés) ; maintien en mémoire de gpt-oss-20b de 8 h à 22 h (`fygo-garder-chaud.timer`,
  premier fragment 6,2 s → 0,05 s, VRAM +12 Gio) ; unité `fygo-watch` corrigée installée (minuteur toujours désactivé) ;
  `kb-fygo-docs.py` n'écrit plus rien sans option explicite.
- Candidate `v021-rc1` (non fusionnée, tout désactivé par défaut) : Assistant rc5 (`FYGO_CHAT_FAST_CONCLUDE`,
  `FYGO_CHAT_DEADLINE`) — jeu n° 11 : 37,5/40, 0 refus injustifié, médiane 11,0 s, p95 28,6 s, 8 critères remplis ;
  documents joints et recherche web depuis le chat (`FYGO_CHAT_DOCS`, `FYGO_CHAT_WEB`, 43/43 scénarios réels) ;
  présélection des outils de données (`FYGO_CHAT_TOOLROUTE`, 9/20 au mieux, non recommandée) ; mission lancée depuis le chat
  héritant de `FYGO_CONFIG` ; test instable de confirmation de mission corrigé.

## 0.20 — 2026-11-25 (`v020-rc1` fusionnée sur `main` le 25/11, palier 1, accord du propriétaire ; non publiée ; rapport : NIGHT_REPORT_V020.md)

- En production depuis le 25/11 (fusions `v020-obs` et `v020-ops`, accord du propriétaire) : liens LMArena vers arena.ai ;
  `ubatch = 2048` (lecture d'invite −8,8 % gpt-oss-20b, −24 % qwen3.6, génération inchangée, VRAM +0,5 à +0,6 Gio) ;
  attente DNS des collectes planifiées (`python3 -m fygo.reseau`, relance bornée sur le code 75) ; bilan de surveillance
  correct sur les périodes sans mesure ; minuteur ponctuel `fygo-surveillance-bilan.timer` retiré.
- Candidate `v020-rc1` (non fusionnée, tout désactivé par défaut) : Assistant rc4 (indice de base, revérification v2 ;
  jeu n° 10 : 35/40, critère 6 non rempli, non recommandé) ; documentation GUIDE / FAQ / ADMINISTRATION à jour et
  réindexation parallèle de `fygo-docs` ; préparation de J3 (scénarios, correctifs des outils de données) ; Surveillance
  « inconnu » sur données insuffisantes ; `fygo.garder_chaud` (non installé).

## 0.19 — 2026-11-24 (`v019-rc2` fusionnée sur `main` le 24/11, palier 1 ; non publiée ; rapport : NIGHT_REPORT_12H.md, bilan chiffré : docs/V019-EFFICACITE.json)

- Surveillance : nature de chaque information (réelle, déduite, ancienne, indisponible), date de mesure, lien contrôle →
  courbe de l'historique, incidents récurrents sur 7 jours, faux positifs probables, onglet « Efficacité » ; renvois des
  réponses RAG sur 24 h (compteurs seulement) ; mission « bloquée » (processus vivant mais muet) ; bilan d'observation
  plus prudent sur les seuils de latence.
- Missions (docs/V019-MISSIONS-FIABILITE.md) : critères de sortie vérifiés avant « terminée », livrables vides détectés,
  doublons refusés, état réel du processus ; 17/17 scénarios (7/17 avant) ; audit historique en lecture seule.
- Observatoire (docs/V019-OBSERVATOIRE.md) : audit chiffré de la qualité (`--audit`, `/api/observatoire/qualite`),
  émergence confirmée par croissance soutenue, statut « non qualifié », méthodologie et lien direct des classements,
  origine des prix, changements de conditions, état « en retard ».
- Performances (docs/V019-PERFORMANCES.md) : option `llm_server.ubatch` (désactivée par défaut) ; 2048 mesuré à −9,8 %
  sur le premier jeton d'une invite de 5 187 jetons.
- Assistant : jeux de validation n° 7 et n° 8 gelés ; palier 5 (rc) et palier 5 + revérification avant abstention
  (`FYGO_CHAT_ABSTAIN_RECHECK`, désactivée par défaut, rc2) mesurés et **non recommandés en l'état**
  (docs/V019-ASSISTANT-PALIER5.md, docs/V019-ASSISTANT-JEU8.md).
- Cohérence : Observatoire IA et Surveillance dans la navigation commune, le portail et les pages annexes.

## 0.18 — 2026-11-23 (en production : `v018-rc1` fusionnée le 23/11 ; non publiée ; rapport : docs/V018-SURVEILLANCE.md)

- Surveillance (`fygo/surveillance/`, page `/surveillance`, `python3 -m fygo surveillance …`) : collecteur léger sans LLM
  (services, minuteurs, ressources, modèles sans chargement, RAG, Observatoire, missions, sécurité, sauvegardes, journaux
  systemd et événements applicatifs), `var/surveillance.db` avec rétention et plafond de taille, incidents dédupliqués à
  trois niveaux avec retour à la normale et corrélation aux redémarrages et déploiements, journal unifié regroupé et
  expurgé, historique 24 h / 7 j / 30 j avec périodes sans mesure explicites, export JSON / CSV expurgé, ntfy préparé et
  inactif, unités `fygo-surveillance.{service,timer}` préparées et non installées.
- Observatoire (docs/V018-OBSERVATOIRE-FIABILISATION.md) : comparaison par nom exact prioritaire, diagnostic des pannes
  de collecte, échéances sans jour sauté après une collecte tardive, tendances disponibles à J+7, un rang par système dans
  les classements, registre à jour (collecte quotidienne active).

## 0.17 — 2026-11-23 (`v017-rc1` fusionnée le 23/11 ; non publiée ; rapport : docs/V017-OBSERVATOIRE.md)

- Observatoire — GitHub : domaine « évaluation » ; sept signaux distincts (popularité absolue, croissance récente,
  activité, fréquence des versions, maturité, maintenance, pertinence) ; « tendance non disponible » sans instantané daté
  d'au moins 7 jours ; verdict de légitimité qui n'accepte jamais la seule croissance des étoiles ; classement par
  croissance récente (`/api/observatoire/tendances`).
- Assistants : offre, pays, plateforme, nature (application, API, modèle), repérage des changements de tarifs ou de
  limites, statut de vérification de chaque entrée.
- Classements : vue par dimension (7 dimensions, tableaux séparés, nature de la mesure) et comparaison d'un modèle tableau
  par tableau (`/api/observatoire/matrice`, `/api/observatoire/comparer`), sans score global.
- Tarifs : catégorie d'offre ; variation seulement entre observations valides de même source, devise et unité.
- Pistes FYGO : recommandations déterministes et explicables (`/api/observatoire/recommandations`, `--recommandations`),
  sans aucune action automatique.
- Collecte : état « échec » et code de sortie 1 quand aucune rubrique n'aboutit (systemd marque alors l'échec).

## 0.16 — 2026-11-22 (`v016-rc1` fusionnée le 22/11 vers 23 h ; non publiée)

- Versions : une seule source de vérité, les étiquettes Git. Version publiée (`vX.Y.Z`), version en production
  (`vNNN-rcN` contenue dans le commit chargé par le service), candidate non fusionnée et synchronisation dépôt/service
  sont distinctes ; `__development__` écrit à la main supprimé.

## 0.15 — 2026-11-22 (`v015-rc1` fusionnée le 22/11 à 11 h 23, `v015-rc2` à 11 h 33 ; non publiée)
- Observatoire : prix 0 / 0 hors gratuité = « non publié en jetons » ; historique des rangs LMArena ; réponses
  périmées jamais affichées (filtres) ; minuteur proposé en `--dues` (non installé).
- Veille : une seule requête arXiv au lieu de cinq ; l'état des sources de l'Observatoire (`obs:*`) n'est plus effacé.
- Détail : docs/V015-PLAN.md, docs/V015-PALIER2.md.

## 0.14 — 2026-11-21 (`v014-rc1`, fusionnée sur `main` le 21/11, palier 1 ; non publiée)
- Observatoire IA fiable et exploitable : lecture complète des réponses, quotas GitHub, LMArena, audit des sources,
  contrôles, pistes. Détail : docs/V014-OBSERVATOIRE.md, docs/V014-RAPPORT.md.

## 0.13 — 2026-11-21 (`v013-rc1`, fusionnée sur `main` le 21/11, palier 1 ; non publiée)
- Observatoire IA (collecte manuelle) et rubrique « À propos ». Détail : docs/V013-OBSERVATOIRE.md, docs/V013-APROPOS.md.

## 0.12 — 2026-11-21 (`v012-rc1`, fusionnée sur `main` le 21/11 avec la 0.11, palier 1 ; non publiée)
- Détail : `git show v012-rc1:NIGHT_REPORT_V012.md`, docs/V012-DEPLOYMENT.md.

## 0.11 — 2026-11-20 (`v011-rc1`, fusionnée sur `main` le 21/11 avec la 0.12 ; non publiée)
- Portail. Détail : `git show v011-rc1:NIGHT_REPORT_V011.md`.

## 0.10 — 2026-11-20 (fusionnée sur `main`, palier 1 de docs/V010-DEPLOYMENT.md, étiquette `v010-rc1` ; non publiée)
- Détail : NIGHT_REPORT_V010.md, docs/V010-FEATURES.md (matrice des capacités), docs/V010-BENCHMARKS.md.
- Sécurité :
  - garde de sortie de l'adaptateur de chat (`chat/outguard.py`) : aucune image externe dans une réponse, active par
    défaut ;
  - une mission sur données locales n'a plus accès au Web ;
  - `docspace` refuse `..` avant toute recherche.
- Missions :
  - registre d'idempotence, reprise sans double exécution, suspension, estimation, livrables, avis de fin ;
  - une étape en échec ne laisse plus la mission « terminée ».
- Création d'images : édition réelle (inpainting, variante, outpainting, agrandissement), versions, page avant/après ;
  outil de chat `media_edit` désactivé.
- Données : analyse traçable (journal de calcul vérifiable, oracle 46/46), colonnes calculées sans `eval`, anomalies,
  exports ; outil `data_analyse` désactivé ; inventaire CSV « ; » et XLSX corrigé.
- Portail : 12 catégories d'usage, recherche par usage, ressources, liens et sections vérifiés en direct.
- Assistant : jeu de validation n° 4 ; candidats CLARIFY, WIDEN, CITE_REPAIR mesurés et **non retenus** (désactivés).
- Outils : `fygo-snapshot.py --help` n'effectue plus de sauvegarde ; `release-check` laisse 900 s à la suite de tests.
