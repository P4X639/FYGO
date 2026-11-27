<!-- statut: historique ; remplacé par ETAT.md (état courant) et HANDOVER.md (entrée) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

Dernière mise à jour : 2026-11-21, 8 h 30 (V0.12 fusionnée sur main, palier 1). Avant : 2026-11-21, 4 h (mission V0.12 : branche `v012`, étiquette `v012-rc1`, rien de fusionné). Avant : 2026-11-20, 14 h 20 (V0.10 fusionnée sur main, palier 1 ; voir « Fusion V0.10 du 20/11 »). Avant : 13 h 45 (mission V0.10 : branche `v010`, release candidate `v010-rc1`, rien de déployé — NIGHT_REPORT_V010.md sur la branche). Avant : 2026-11-19, 16 h (mission autonome V0.8 : branche `v08` développée et mesurée hors production, rien de déployé — NIGHT_REPORT.md ; docs/V08.md). Précédente : # HANDOVER — FYGO OS

Dernière mise à jour : 2026-11-19, journée (renvois non ambigus, ablation P1–P4, reprise après SIGKILL, procédure de mise en service proposée — voir « En attente du propriétaire ») ; précédente : 2026-11-18, nuit, session 6 (Claude Opus 5.5) — **FYGO Intelligence & Optimization en service** (lots A à F : inventaire, veille quotidienne, recommandations explicables, bancs, pages du dashboard, minuteries 6 h 15 / 7 h) ; compte de test et droits orphelins retirés (vérifié) ; V0.7.0 stable, V0.8 non publiée. Rapport : docs/RAPPORT-NUIT.md.
Ce fichier suffit pour reprendre le projet. Règles : `AGENTS.md` et `CLAUDE.md` (directives V1.1 à
V1.4, plus l'extension secondaire « FYGO Creative »). Commandes : `README.md`.
Périmètres : `docs/V0.1.md` (livrée) et **`docs/V0.2.md` (préversion, état réel de chaque fonction)**.
Compte rendu de la nuit du 16/11 : `NIGHT_REPORT.md`.

## Fusion V0.12 du 21/11, 8 h 21 (palier 1 de docs/V012-DEPLOYMENT.md, accord du propriétaire)

**Ce qui a été fait.**

- `v012` (avec la V0.11) **est sur main** :
  - fusion fd48579 ;
  - correctif d'un test sensible au minutage : 0fa9594.
- Sauvegarde : `~/backups/fygo-full-20261121-075915`, vérifiée 14/14.
- Étiquette de retour : `prod-avant-v012` (e021991).
- Redémarrés : **fygo-ui** et **fygo-chat-adapter** seulement. fygo-llm, fygo-chat et fygo-search n'ont pas été touchés.

**Contrôles après fusion.**

- 855 tests OK, 5 ignorés.
- `release-check` conforme.
- Santé VERTE.
- Aucune erreur dans les journaux ; 0 `ui_error`.
- Pages /, /dashboard, /missions et /api/ressources : 200.
- Tous les modèles sont en veille : le correctif `/slots` est effectif.

**Restent désactivés** :

- l'Assistant au palier 4, sans variable `FYGO_CHAT_*` ;
- `FYGO_CHAT_MEMORY` ;
- `[chat] outils_donnees` ;
- `[creative.edit] chat` ;
- `identity = "off"` ;
- `claims_blocking = false` ;
- `plan_confirmation`, absent, donc désactivé.

**Surveillance pendant 24 h** (jusqu'au 22/11 8 h 20) :

- `python3 scripts/health-check.py` ;
- aucun `ui_error` ;
- `python3 -m fygo resources etat` : aucun modèle éveillé au-delà de sa veille.

**Palier 2** (palier 5 de l'Assistant) : **seulement avec l'accord du propriétaire**.

**Retour arrière :**

```
git reset --hard prod-avant-v012          # sur main, après accord
systemctl --user restart fygo-ui fygo-chat-adapter
```

La base n'a subi aucune migration irréversible ; la sauvegarde ci-dessus la couvre.

## Mission V0.12 du 20/11 21 h 28 → 21/11 4 h — branche `v012` (rapatriée ici sans fusion), étiquette `v012-rc1`

- **Rien n'est fusionné ni activé.** La production reste main + ces notes ; aucun service n'a été redémarré.
- La branche **inclut la V0.11** (`v011-rc1`). Suite complète : 855 tests OK.
- Rapport : `git show v012-rc1:NIGHT_REPORT_V012.md`. Plan de déploiement : `git show v012-rc1:docs/V012-DEPLOYMENT.md`.
- Point de restauration : `~/backups/fygo-full-20261120-212818`, vérifié 14/14 ; étiquette `avant-v012-2026-11-20`.
- **En attente du propriétaire**, par ordre d'intérêt :
  1. fusionner `v012-rc1` (palier 1 : redémarre fygo-ui et fygo-chat-adapter). La fusion apporte :
     - les correctifs de sécurité ;
     - la mise en veille des modèles rétablie, car le portail ne lit plus `/slots` ;
     - la correction des messages système ignorés par gpt-oss ;
  2. activer le palier 5 de l'Assistant : 29/32 contre 12,7/32 sur un jeu neuf, +47,7 sur 95 questions, p < 0,001 ;
  3. `[missions] plan_confirmation` ;
  4. réglage `[chat] liens_externes` ;
  5. téléchargements : FLUX.2 klein, Real-ESRGAN, llama.cpp récent ;
  6. un moteur OCR ;
  7. une étiquette distincte par code d'accès web ;
  8. bannière de retour au portail dans Open WebUI.
- **Non recommandés en l'état :**
  - outils de données dans le chat : chiffres faux sans avertissement, BENCHMARKS § 7 bis ;
  - mémoire de conversation.
- **Constat en production :** un modèle reste éveillé depuis plus de 9 h (fygo-llm). C'est la cause corrigée sur la
  branche, la lecture de `/slots` par le portail ; elle disparaît avec la fusion.

## Mission V0.11 du 20/11 (15 h 18 → 17 h 30) — branche `v011` (rapatriée ici sans fusion), étiquette `v011-rc1`

- **Rien n'est fusionné ni activé.** La production reste la V0.10 du palier 1 (main 65e45d4 + cette note).
- Rapport : `NIGHT_REPORT_V011.md` sur la branche (`git show v011-rc1:NIGHT_REPORT_V011.md`).
- **En attente du propriétaire** :
  - activer le palier 5 de l'Assistant (24,7/31 contre 7,7/31 sur un 2ᵉ jeu neuf) ;
  - fusionner `v011-rc1` (5 failles serveur corrigées, dont l'injection `--resume` depuis le chat : **à fusionner avant
    toute activation de l'identité web**) ;
  - `claims_blocking` ;
  - FLUX.2 klein ;
  - mémoire de fygo-llm.

## Fusion V0.10 du 20/11, 14 h (palier 1 de docs/V010-DEPLOYMENT.md, accord du propriétaire)

- `v010` (avec la V0.9) **est sur main** :
  - fusion f85f496 ;
  - correctifs post-fusion 85dc154 (docspace « .. », délai de `release-check`) ;
  - CHANGELOG d49ba01.
- Redémarrés : **fygo-ui** et **fygo-chat-adapter** seulement. fygo-llm, fygo-chat et fygo-search n'ont pas été touchés
  (leur configuration est inchangée).
- Toutes les options nouvelles sont **désactivées** :
  - identité web « off » ;
  - palier 5 de l'Assistant non activé ;
  - `media_edit`, `data_analyse`, `mission_pause` et le routage conseil à `false`.
- Active par défaut : la garde de sortie du chat. Vérifiée en production : une image `https://…` est retirée, en flux
  comme hors flux.
- Contrôles :
  - santé VERT ;
  - 631 tests réussis ;
  - `release-check` : 10/11 après la section CHANGELOG.
  - Reste KO : « mémoire libre ≥ 8 Gio ». C'est un état de la machine (qwen3.6 chargé par les évaluations de midi,
    plus le cache d'invites du 20b) ; il se résorbe à la mise en veille du modèle.
- **À surveiller 24 h** : aucune erreur `ui_error` (critère de passage au palier 2).
- **Retour arrière** :
  - `git checkout prod-avant-v010` (ou `git reset --hard prod-avant-v010` sur main, après accord) ;
  - puis `systemctl --user restart fygo-ui fygo-chat-adapter` ;
  - sauvegarde `~/backups/fygo-full-20261120-140232` (14/14).
- Prochaine étape, **sur accord** : palier 2 (palier 5 de l'Assistant), puis les paliers V0.9 en votre présence.

## Mission V0.10 du 20/11, en une minute (branche `v010`, étiquette `v010-rc1`, **rien déployé** ; `NIGHT_REPORT_V010.md` sur la branche)

- **État** :
  - `v010` (clone `~/experiments/fygo-v010`, rapatriée ici sans fusion) contient la V0.9 (`v09-rc1`) et la V0.10.
    Elle compte 631 tests, tous réussis.
  - Aperçu : http://127.0.0.1:8099/ (`scripts/essai.py`, copie de la base). L'aperçu V0.9 :8097 est conservé.
  - Production inchangée : main 95a778a, mêmes PID, aucun redémarrage.
- **Assistant** (jeu n° 4 neuf, 32 questions, 3 passages) :
  - palier 5 : 13,7 → **28,0/32** (p < 0,001), confirmé sur un jeu neuf ;
  - candidats V0.10 (CLARIFY, WIDEN, CITE_REPAIR) : **non retenus**. Ablation à l'appui : aucun gain démontré,
    variabilité sur les questions instables ;
  - qwen3.6 : +3, non significatif, pour une latence ×2 → **garder gpt-oss-20b**.
- **Sécurité** :
  - exfiltration par image Markdown externe réussie 5 fois sur 9 en attaque réelle ;
  - correction `chat/outguard.py`, active par défaut, vérifiée de bout en bout ;
  - une mission sur données locales n'a plus accès au Web ;
  - contrôles serveur réussis à 100 %.
- **Nouveau** :
  - édition d'images réelle (inpainting, variante, outpainting, versions) ;
  - FYGO Data traçable (oracle indépendant 46/46, CSV et XLSX) ;
  - missions : reprise sans double exécution, suspension, estimation, livrables ;
  - portail en 12 catégories d'usage avec recherche « Que voulez-vous faire ? ».
- **Corrigés** (tests à l'appui) :
  - étape en échec → jamais « terminée » ;
  - inventaire CSV « ; » / XLSX ;
  - « Dépend de » du portail ;
  - `fygo-snapshot.py --help` qui créait une sauvegarde (sur la branche ; sur main, **ne pas lancer `--help`**).
- **En attente du propriétaire** :
  - `NIGHT_REPORT_V010.md` § 7 ;
  - plan de déploiement par paliers : `docs/V010-DEPLOYMENT.md`.
- **Restauration** :
  - sauvegarde `~/backups/fygo-full-20261120-092103` (14/14) ;
  - étiquette `avant-v010-2026-11-20`.
  - La sauvegarde en double `fygo-full-20261120-092101` (créée par `--help`) est conservée.

## Mission de 10 h, nuit du 19 au 20/11, en une minute (branche `v09`, **release candidate**, rien déployé ; `NIGHT_REPORT_V09.md` sur la branche)

- **État** : `v09` (clone `~/experiments/fygo-v09`) est la **release candidate V0.9**, étiquette `v09-rc1`, 532 tests.
  Elle contient les chantiers `securite`, `fiabilite2`, `donnees2` et `modeles`, plus le travail du coordinateur.
  - Aperçu : http://127.0.0.1:8097/ (mode « off »).
  - Production inchangée : mêmes PID depuis le 19/11 16 h 21, santé VERT.
- **Sécurité** : 12 défauts corrigés, dont l'injection d'option dans le lancement de mission ; 24 mutations détectées ;
  89 attaques réelles refusées. Configuration prête mais **non activée** : docs/config-securite-v09.toml, procédure dans
  docs/SECURITE-ADVERSARIALE.md § 4.
- **Assistant**, 3 passages appariés : production 9,0 / 35, palier 5 28,3 / 35 (+19,3, p < 0,001), 0 hallucination.
  - Cause des réponses vides établie : appel d'outil supprimé par llama.cpp au dernier tour.
  - Correctif `FYGO_CHAT_FINAL_RETRY` : 0 réponse vide.
  - Détails : docs/FIABILITE-ASSISTANT-2.md.
- **Fonctions** :
  - console des missions (interruption et reprise réelles validées) ;
  - import guidé depuis le navigateur ;
  - `fygo data` V0.9, `report-doc` ;
  - `/labo` ;
  - routage en mode conseil ;
  - fiches d'innovation ;
  - mesures d'architecture : 8 Gio de RAM hôte pris par le cache d'invites du 20b.
- **Tests d'intégration** : docs/INTEGRATION-V09.md, 15/16 sur la v09 complète.
- **En attente du propriétaire** : `NIGHT_REPORT_V09.md` § 12 (décisions) et § 13 (plan de déploiement en 6 paliers).
- Restauration : `~/backups/fygo-full-20261119-225048` (14/14) ; étiquettes `avant-mission-10h-2026-11-19` (main) et
  `v09-debut-mission-10h`.

## Soirée du 19/11 en une minute (branche `v09`, rien déployé ; docs/RAPPORT-SOIREE-2026-11-19.md sur la branche)

- Branche `v09` (clone de travail `~/experiments/fygo-v09`, rapatriée ici sans fusion) = main + `portail` + `fix-annulation`
  + `donnees` + `fiabilite` ; 423 tests. Aperçu isolé : http://127.0.0.1:8097/ (`python3 scripts/essai.py etat`, sur v09).
- Nouveau : console des missions `/missions`, documents `/import` (lecture seule), identité web désactivée par défaut
  (docs/SECURITE-WEB.md), défenses Host/Origin, essais isolés (docs/ESSAIS.md), `fygo data`, contrôle automatique de
  l'Assistant corrigé (production 9/35, P1–P4 29 à 30/35), banc `--mix` (docs/MODELES-V09.md).
- **En attente du propriétaire** : fusion de `v09` + redémarrage de fygo-ui ; palier 5 ; identité web en sa présence ;
  nettoyage des clones et essais (liste dans le rapport, § 8). Constats A1 à A4 sur la production actuelle : docs/SECURITE-WEB.md.
- Point de restauration : `~/backups/fygo-full-20261119-195541` (14/14) ; étiquette `avant-soiree-2026-11-19`.

## Intelligence & Optimization en une minute (nuit du 17 au 18/11 ; docs/INTELLIGENCE.md section 8, ADR-063)

- Point d'entrée : http://127.0.0.1:8090/dashboard → section « Intelligence & Optimisation » ; pages `/dashboard/veille`,
  `/innovations`, `/optimisation`, `/inventaire`, `/bancs`. « Demander à FYGO » préremplit FYGO Assistant (non envoyé).
- Code `fygo/intel/`, données `var/intel.db` (séparée), CLI `python3 -m fygo intel inventory|collect|analyze|summarize|run|status|bench`.
- Minuteries `fygo-intel-collect.timer` (6 h 15, sans GPU) et `fygo-intel-synthesis.timer` (7 h, 9 h : résumés si le modèle
  est libre, synthèse `var/reports/intel-JOUR.md`, reprise). Première exécution planifiée **non encore observée** (18/11).
- Rien n'est installé, téléchargé ni exécuté automatiquement : une recommandation adoptée est une décision notée, pas une action.

## V0.7 en une minute (17/11, sur `main`, non étiqueté ; rapport : docs/RAPPORT-V0.7.md)

- **FYGO Assistant** (chat, expérimental, en service) : dans Open WebUI, choisir « FYGO Assistant » et parler normalement.
  Catalogue réel, recherche documentaire, skills (exécution, tests), pipelines, journal, routage expliqué, outils MCP ;
  missions **proposées**, lancées seulement sur « oui ». Rôle Guardian `chat` = `kb` + `mcp`. 10/10 scénarios réels
  (`python3 -m chat.validate_assistant`). docs/CHAT.md, section 8 ; ADR-055.
- **Contrôles indépendants des livrables** (opérationnel) : `fygo/checks.py`, avant le relecteur, bloquants ;
  `fygo mission --verify ID` a posteriori. Les missions n°14, 19 et 21, `done` selon le relecteur, échouent aux contrôles.
  ADR-054.
- **Routage expliqué** (expérimental) : `fygo plan "demande"` — forme d'exécution, modèle et pourquoi, bases, skills,
  distant autorisé ou refusé par le budget ; rien n'est exécuté. ADR-056.
- **Dashboard** : sections « RAG » (ADR-053) et « Chat », colonne « Contrôles des livrables » des missions.
- `docs/ARCHITECTURE.md` décrit enfin le code actuel. Le HANDOVER est à la racine (pas dans `docs/`).
- Après modification de `chat/` : `systemctl --user restart fygo-chat-adapter` (interrompt une mission lancée depuis le
  chat : la reprendre par `python3 -m fygo mission --resume ID`).

## V0.2 en une minute (préversion, étiquette `fygo-os-v0.2-pre`, version 0.6.0)

- **Opérationnel** (exécuté en réel) : bases de connaissances `fygo kb` (4 bases, RAG hybride + reclassement,
  12/28 → 26/28 réponses exactes) ; dix skills `fygo skills` ; pipelines `fygo pipeline` ; client MCP
  `fygo mcp-client` (serveurs `time`, `git` sous bwrap) et serveur MCP à 12 outils ; dashboard enrichi.
- **Expérimental** : 13 rôles d'agents, étapes parallèles, délibération `fygo panel` ; LoRA sur CPU
  (`adapt/`, `fygo adapters`, 0/49 → 46/49 sur une tâche jouet).
- **Simulé** : tout ce qui est distant. Aucun fournisseur réel ; `[brain] mode = "local-only"`, budget 0 €.
  `fygo hybrid-demo` et `fygo budget` montrent le circuit avec un faux fournisseur local.
- **Point faible mesuré** : les missions multi-agents n°12 et 13 s'exécutent de bout en bout mais leur rapport
  final est rejeté par le relecteur (renvois exacts absents). La n°14 (outils MCP externes) est réussie.
- **Après l'étiquette** (branche `main`, 17/11) : correctif des notes entre étapes (mission n°16 : 38 renvois contre 0,
  encore rejetée) ; **FYGO Creative expérimental** : `fygo creative generate "…"` (image Z-Image Turbo en 35 s ;
  vidéo Wan 2.1 avec `--task txt2vid --file x.webm`, qualité limitée) ; rôle `creator` ; mission n°17 réussie.
  Détail et limites : docs/CREATIVE.md, section 6.
- Retour à la V0.1 : docs/ROLLBACK.md. `fygo release-check` (critères de la V0.1) reste vert.
- Après modification de `fygo/` : `systemctl --user restart fygo-ui` (fait à 22 h 55).

## État en une minute

FYGO OS 0.5.0, candidate à la livraison « V0.1 » : un noyau Python sans dépendance (`fygo/`,
57 tests verts) qui tourne en service sur cette machine, GPU compris.
**Livrée le 16/11 : étiquette Git locale `fygo-os-v0.1`** (retour : `git checkout fygo-os-v0.1`).
**Les dix critères de fin de la V0.1 sont verts** (`python3 -m fygo release-check`, hors bac
à sable, 16/11 à 18 h 36). Dashboard architectural sur données réelles :
http://127.0.0.1:8090/dashboard (ADR-043). Le RAG y a sa section (parcours en huit étapes vérifié dans le code à chaque
lecture, bases, méthodes mesurées, évaluations) et peut être mis en évidence ou regroupé dans le graphe (ADR-053).

- Trois services utilisateur actifs : `fygo-llm` (llama-server b12418 en mode routeur,
  Vulkan, 127.0.0.1:8080), `fygo-ui` (supervision + passerelle OpenAI, 127.0.0.1:8090),
  `fygo-search` (SearXNG en conteneur Podman sans privilège, 127.0.0.1:8888).
- Trois modèles de conversation et un modèle d'embedding, réglés par mesure
  (`var/compute-plan.json`) : gpt-oss-20b (76 t/s), qwen3.6-35b-a3b (61 t/s),
  gpt-oss-120b (55 t/s). Débits détaillés : docs/BENCHMARKS.md.
- Nouveau en session 3 : suite agentique à 23 tâches ; missions avec routage par
  difficulté, reprise et repli ; recherche web ; serveur MCP (`fygo mcp`) ; interface
  enrichie ; `evolve sync`.
- Suite agentique (23 tâches × 2 essais, passes terminées le 16/11 à 01 h 55) :
  Qwen3.6 43/46, gpt-oss-120b 42/46, gpt-oss-20b 41/46 — **écarts dans le bruit**, les
  trois modèles ne sont pas départagés ; gpt-oss-120b n'apporte pas de gain mesurable sur
  ces tâches courtes (docs/BENCHMARKS.md). Le routeur prend donc Qwen3.6 en « qualité ».
- Nouveau en session 4 (16/11) : filtre des données sortantes sur la recherche web (ADR-033) ;
  suite agentique longue (ADR-034) ; extraction web par trafilatura (ADR-035) ; ingestion de
  documents `fygo ingest` (ADR-036) ; veille et sauvegarde quotidiennes par minuteries
  (ADR-037) ; serveur MCP vérifié avec le client officiel ; mission n°7 (recherche web) réussie.
- Outils tiers hors noyau : `~/upstream/venv-tools` (trafilatura, MarkItDown, pypdf, SDK mcp).
- Suite agentique longue (7 tâches × 2, 16/11) : gpt-oss-20b 5/14, Qwen3.6 5/14, gpt-oss-120b
  3/14 — non saturée, mais ne départage pas ; **gpt-oss-120b n'apporte rien non plus sur les
  tâches longues**. Elle sert de métrique pour améliorer la boucle d'agent (docs/BENCHMARKS.md).
- Seconde passe de la suite longue après corrections de la boucle d'agent (ADR-041) : Qwen3.6
  7/14, gpt-oss-20b 3/14, total inchangé (10/28) — **aucun gain net démontré** ; la suite
  manque de puissance statistique à 2 essais. Sujet reporté après la V0.1 (ROADMAP.md).
- Missions réelles du 16/11 : n°9 sur dépôt Git (tests verts, mais une exigence manquée non
  détectée), n°10 `evolve develop` (correctif juste), n°11 document cité + Web (réussie).
  **Un livrable de mission se relit toujours.**
- Tout l'état est dans `var/fygo.db` ; dernière sauvegarde dans `~/backups`.

## Ce que la session 3 a appris (à ne pas réapprendre)

1. Un « appel d'outil mal formé » (HTTP 500, *Failed to parse tool call arguments*) qui
   échoue au même caractère à chaque essai est un appel **coupé par `max_tokens`**, pas une
   faute du modèle (ADR-031). Limite des agents : `[agents] max_tokens = 8192`.
2. Plusieurs emplacements llama-server se partagent le contexte ; il débordait (ADR-028).
   `parallel = 1` : les requêtes simultanées font la queue.
3. Un agent qui lit un gros fichier sature son contexte (ADR-029) : lecture paginée,
   compaction automatique.
4. Missions réelles : n°4 et n°5 (même objectif, lancé par le propriétaire) ont échoué
   pour les raisons 3 puis 1 ; n°6, après correctifs, a réussi en 512 s (plan en 5 étapes,
   gpt-oss-20b / Qwen3.6 / gpt-oss-120b, relecture OK). Livrable rejoué à la main :
   `var/workspace/mission-6/main.py` s'exécute sans dépendance et retrouve k = 4.
   Défaut vu sur la n°6 et corrigé ensuite : le relecteur avait aussi écrit du code ; il
   est maintenant choisi hors de tous les modèles développeurs (vérifié sur la mission n°7).
5. Un fichier long écrit d'un seul appel d'outil dépasse la limite de génération même à 8 192
   jetons : la boucle demande alors au modèle d'écrire en morceaux (`fs_write` avec `append`).
6 bis. Six erreurs 500 à la même seconde = le serveur rejette l'**historique** (appel d'outil
   invalide resté dans la conversation), pas une génération : neutraliser l'appel (ADR-042).
6. Les modèles gpt-oss écrivent parfois un texte de correctif (« *** Begin Patch ») dans le
   fichier au lieu du code : ils croient disposer d'un outil `apply_patch` (non traité).

## Ce qui est vérifié, et comment

Exécuté en réel sur la machine (hors bac à sable pour tout ce qui touche au GPU, à
systemd et à Podman) : inférence Vulkan ; mesures CPU / Vulkan / ROCm ; `autotune` ;
services ; `doctor` entièrement vert ; isolation bwrap du code des agents ; Podman
rootless sans réseau ; missions n°1 et n°3 réussies (n°2 a révélé un défaut, corrigé) ;
relecture indépendante sur preuves ; suites `core`, `hard`, `agentic` ; passerelle
`/v1/chat/completions` (routage, refus sans clé) ; mémoire hybride ; veille GitHub ;
cycle Evolution jusqu'à la porte d'accord humain ; sauvegarde et restauration d'essai.

Couvert par des tests unitaires seulement : promotion et retour arrière d'Evolution sur
le vrai dépôt ; points d'accès distants ; rotation des sauvegardes ; ingestion DOCX ;
relecteur tenu d'ouvrir un livrable.

Interface : page rendue par Firefox sans affichage et script rejoué sur les vraies
réponses de l'API (tous les tableaux se remplissent) ; jamais regardée par un humain.

Le dashboard : données collectées en réel, rendu vérifié par capture d'écran sans affichage
(Firefox en snap : profil et capture doivent être dans un dossier non caché du compte, par
exemple `~/experiments`).

Jamais fait : redémarrage de la machine pour
vérifier le lancement automatique des services ; charge parallèle ; usage prolongé ;
déchargement d'un modèle sous pression mémoire provoqué à dessein.

## En attente du propriétaire

- **20/11, 05 h — release candidate V0.9 prête pour revue** (`NIGHT_REPORT_V09.md` § 12, sur la branche `v09`) :
  1. fusion de `v09` dans `main`, puis redémarrage de fygo-ui (mode « off ») ;
  2. identité web, en votre présence ;
  3. `actions = true` ;
  4. palier 5 + `FYGO_CHAT_FINAL_RETRY` (redémarrage de l'adaptateur) ;
  5. architecture A1, A2 et A4 (redémarrage de fygo-llm) ;
  6. mode conseil du routage ;
  7. téléchargement de la tête MTP de Qwen3.6 ;
  8. nettoyage des clones et essais.

- **19/11, 18 h 10 — trois décisions en attente** (rien de déployé ; production inchangée depuis 16 h 21) :
  1. **Portail** : branche `portail` (09359dd). `/` devient le portail (41 services, registre `fygo/services.toml`) ;
     ancienne page à `/supervision` ; « À propos de FYGO » à `/a-propos`. Aperçu : instance d'essai
     http://127.0.0.1:8098/ (copie de la base). Doc : docs/PORTAIL.md, ADR-078. Déploiement : fusion, puis
     redémarrage de fygo-ui.
  2. **Correctif d'annulation** : branche `fix-annulation` (dfd98ba). Défaut trouvé en production : mission 32 finie
     « terminée » malgré le « oui ». Fusion seulement, aucun redémarrage.
  3. **Palier 5** : critères respectés (jeu n° 3 : 7 → 18/35, 0 hallucination, +4,4 s, agentique 10/10), avec la
     réserve h12 (docs/MISE-EN-SERVICE.md, dernière section).

- **V0.8 fusionnée et en service depuis le 19/11 à 16 h 21** (accord du propriétaire ; merge b61e11a ; fygo-chat-adapter et
  fygo-ui redémarrés ; validation 10/10 ; journal dans docs/MISE-EN-SERVICE.md ; retour : `prod-avant-v08-2026-11-19`).
  Mission autonome V0.8 (19/11, 15 h à 16 h) : NIGHT_REPORT.md, docs/V08.md. Identité toujours non activée ; 321 tests.
  - Contenu :
    - registre d'outils du chat ;
    - `missions_list`, `mission_history`, `mission_cancel` (au « oui »), `docspace_inventory` ;
    - doublons, limite et délai par outil ;
    - `fygo kb import` (expérimental) ;
    - plafond mémoire du code exécuté ;
    - « État général » du tableau de bord ;
    - `scripts/identite-preflight.py`.
  - Mesure hors production : jeu figé 6 → 11 / 12 (12 / 12 relu, une réserve) ; historiques 10 / 10 → 10 / 10.
  - Décisions restantes : activation de l'identité en présence du
    propriétaire (`identite-preflight.py --email …`) ; palier 5 ; téléchargement de llama.cpp b12532 pour une mesure
    candidate.
  - Audit, veille et routage : docs/AUDIT-V08.md, docs/VEILLE-V08.md, docs/ROUTAGE-V08.md (bancs n° 6 et 7 :
    qwen3.6 et 120b ; concurrence).

- **Journée du 19/11 — mise en service progressive (docs/MISE-EN-SERVICE.md)**. **Paliers 1 à 3 faits le 19/11 à 10 h 41**
  (accord du propriétaire ; fygo-ui et fygo-chat-adapter sur 917fea7 ; tout VERT ; reprise depuis le chat vérifiée 3/3).
  Restent soumis à autorisation : paliers 4 et 5 (P1–P4 désactivées), outils de chat proposés, compte de test Open WebUI
  pour `chat.validate`.
  - Paliers proposés : 1 sauvegarde et repères ; 2 fygo-ui ; 3 fygo-chat-adapter (sans P1–P4) ; 4 libellés de renvois ;
    5 Assistant P1–P4 + libellés en instance surveillée à côté de la production.
  - Mesure de validation (jeu n° 3) : 10 → 32 / 35, 0 hallucination ; ablation : chaque correction compte
    (docs/CORRECTIONS-P1-P4.md § 9).
  - ~~Risque de reprise sans garde depuis le chat~~ : rectifié (garde déjà appliquée), vérifié en réel au palier 3.
  - Outils de chat proposés : docs/AUDIT-CHAT-CLI.md.
  - Contrôle : `python3 scripts/health-check.py` (lecture seule).
  - **19/11, 11 h (accord du propriétaire, aucun redémarrage)** : journalisation des propositions du chat corrigée, **en
    production depuis 12 h 17** (fygo-chat-adapter redémarré sur accord ; 10/10, reprise 3/3) ; protocole Open WebUI préparé
    (docs/PROTOCOLE-TEST-OPENWEBUI.md — création du compte : propriétaire, `openwebui-test-account.py create`) ;
    palier 4 préparé et contrôlé (`scripts/palier4-check.py`, conforme), non activé. Limite relevée : identité par compte
    désactivée → un compte Open WebUI a, dans le chat, les droits du rôle `chat` (propriétaire).
  - **19/11, 12 h 40** : compte de test accordé sous condition d'isolement ; vérifié côté serveur : **non garanti** (jeton
    forgé accepté, rôle propriétaire). Rien créé. Modifications nécessaires et essai hors production :
    docs/PROTOCOLE-TEST-OPENWEBUI.md, section 0 (lot G + rôle `chat-essai`, courriel Open WebUI du propriétaire à fournir,
    scripts locaux à doter d'un jeton signé, `fygo_plan` réservé au propriétaire — fait dans le code, non chargé).
  - **19/11, 14 h** : identité signée des scripts faite ; sécurité vérifiée hors production (6 exigences conformes,
    § 0 bis du protocole). **Activation en production : accord explicite + courriel Open WebUI du propriétaire requis.**

- **Mission nocturne du 18 au 19/11 (NIGHT_REPORT.md)** — décisions attendues, rien d'activé ni redémarré :
  - Assistant P1–P4 complet : 9 → 22 / 35 sur le jeu indépendant n° 2 (p = 0,002) ; P1 / P2 seuls non significatifs
    (ADR-071, remplace la recommandation « P1 + P2 d'abord ») ; RAG expérimental : ne pas déployer.
  - Code de la nuit sur `main` (missions persistantes, `fygo route`, `fygo docspace`, section Exploitation du dashboard,
    message « suspendue » de l'Assistant) : les services en cours tournent sur l'ancien code ; il sera actif au prochain
    redémarrage de fygo-ui / fygo-chat-adapter, et dès maintenant pour les nouveaux processus (CLI, minuteries).
  - Expérimentations à autoriser : docs/VEILLE-EXPERIMENTATIONS.md (téléchargements requis).

- **Corrections P1–P4, expérimentales (docs/CORRECTIONS-P1-P4.md, ADR-068)** : décision de mise en production attendue.
  - Le module est désactivé par défaut (`FYGO_CHAT_EXPERIMENTAL=1`).
  - Assistant : validation 13 → 23 / 35 (p = 0,006), 0 non conclue.
  - RAG : gain non significatif, une fausse correction de prémisse, +2,5 s de latence.
  - Recommandation : ne pas déployer en l'état. P1 + P2 pour l'Assistant après une mesure séparée ; P3/P4 après
    correction des 4 défauts relevés.
  - Production V0.7 et option bilingue inchangées.

0. RAG, requête bilingue (ADR-066, ADR-067, docs/RAG-BILINGUE.md). Intégrée dans `knowledge.search` comme option
   expérimentale **désactivée** (`[knowledge.bilingual] enabled = false`). Aucun service redémarré.
   - Option activée : v2 95 → 105 (+11/−1, p = 0,006) ; v1 40/40.
   - Désactivée : classement inchangé.
   - Vérifiés : délai de 2 s ; repli si le modèle est occupé ou déchargé (sans chargement) ; arrêt de la génération
     abandonnée ; cache versionné ; journal sans contenu.
   Décisions attendues :
   a. Activer (`enabled = true`, puis `systemctl --user restart fygo-ui fygo-chat-adapter`) pour une semaine
      d'observation (`fygo kb bilingual stats`). Conditions et seuils : docs/BENCHMARKS.md.
   b. Correctif des réponses justes sans renvoi (3 à 5 sur 160, oubli sporadique du modèle) : une regénération quand
      aucun renvoi n'est valide. Changement de production, non appliqué.
1. Expérience `discovery-score` (meilleur classement de la veille) : resynchronisée avec
   `main` et remesurée « eligible » le 15/11 à 23 h 06 (40 tests contre 39). Décision du
   propriétaire : `python3 -m fygo evolve promote discovery-score --approve`, ou la laisser.
   Si `main` a bougé depuis, la promotion est refusée : `evolve sync` puis `evolve measure`.
1 bis. Expérience `tools-by-role` (décompte des appels d'outils par rôle dans `fygo report`),
   **développée par les modèles locaux** (mission n°10) : mesurée « eligible » le 16/11 (54 tests
   contre 53). Correctif de 12 lignes à lire : `git -C ~/experiments/tools-by-role show HEAD`.
   Promotion : `python3 -m fygo evolve promote tools-by-role --approve` (après `evolve sync` et
   `evolve measure` si `main` a bougé).
2. Ouvrir http://127.0.0.1:8090 et http://127.0.0.1:8090/dashboard dans un navigateur et dire
   si l'interface et le dashboard conviennent (jamais regardés par un humain).
3. Facultatif (BIOS) : 96 Gio sont réservés au GPU et 30 Gio au système ; c'est la RAM
   système qui limite le nombre de modèles chargés (ADR-019). Une réservation fixe plus
   faible avec allocation dynamique est à étudier — non testé, décision du propriétaire.

4. **Promotions** : `discovery-score` et `tools-by-role` remesurées « eligible » le 16/11 au soir sur la version
   actuelle (83 tests contre 82). Toujours non promues.
5. **Fournisseurs distants réels** : rien n'est branché. Pour en brancher un : déclarer `[endpoints.<nom>]` avec
   `remote = true` et un fichier de clé, un modèle avec ses prix, choisir `[brain] mode` et des plafonds `[budget]`.
   C'est une dépense : décision du propriétaire uniquement.
6. **FYGO Creative** : démonstrateur image et vidéo fait (docs/CREATIVE.md, section 6). À décider : poursuivre vers
   ComfyUI / la retouche / l'arbitrage mémoire (V0.3) ; relire les licences des poids (docs/LICENSES.md) avant tout usage commercial.
7. `models_max = 4` (au lieu de 2) depuis l'ajout du reclassement : swap à 2 Gio le 16/11 au soir, à surveiller.

8. **FYGO Chat** (directive du 17/11) : **en service** depuis le 17/11 à 10 h 25 (unités `fygo-chat-adapter` et
   `fygo-chat`, http://127.0.0.1:8092). À faire par le propriétaire : se connecter avec
   `var/openwebui/admin-credentials`, changer le mot de passe, supprimer ce fichier. Arrêt ou désinstallation :
   docs/CHAT.md, section 5. Toute nouvelle installation : lancer `scripts/openwebui.sh admin` aussitôt (le premier
   compte créé devient administrateur, même inscriptions fermées).

9. **Missions n°14, 19, 21** : reclassées `needs_review` le 17/11 à la demande du propriétaire (`fygo mission --reclassify`,
   événements `mission_reclassified`, livrables conservés).
10. **Jeton de session Open WebUI exposé** (17/11, 13 h 46) : **révoqué** à 14 h 45 (toutes les sessions du compte,
    `scripts/openwebui-revoke-sessions.py`), refus vérifié (401). Reste conseillé : changer le mot de passe (docs/SECURITY.md).
11. V0.7.0 **publiée** le 17/11 (étiquette annotée `v0.7.0`). Retour à la 0.6.0 : docs/ROLLBACK.md. Sauvegarde complète :
    `python3 -I scripts/fygo-snapshot.py` (puis `--verify DOSSIER`).
13. **Validation par Open WebUI sans le mot de passe du propriétaire** (décision du propriétaire, 17/11 : il n'est plus
    enregistré en clair). Compte technique de test temporaire — une commande, dans le terminal du propriétaire :
    `python3 -I scripts/openwebui-test-account.py create` (demande le mot de passe sans écho, ne l'enregistre pas ; crée
    `essai-…@fygo.local`, rôle user, lecture des seules entrées FYGO, 24 h ; applique le sélecteur, FYGO Assistant par
    défaut). Puis l'agent : `python3 -m chat.validate_v08`, `chat.validate`, `chat.validate_images`, captures, et
    `… close` (révocation sans droit d'administrateur). Suppression définitive : `… delete` (propriétaire). Cycle complet
    essayé le 17/11 sur une instance Open WebUI jetable (port 8093, supprimée) : création, vue du compte (8 entrées,
    administration refusée 401), question réelle, `close` 5/5, `delete`, droits nettoyés. La ligne `mot de passe : …` de
    `var/openwebui/admin-credentials` est obsolète (refusée depuis 17 h 07) ; le propriétaire peut l'effacer (seul le
    courriel y est encore lu).
14. **Plusieurs comptes (lot G)** : prêt, désactivé. Décisions : comptes, rôles, bases, droits images et missions ;
    procédure : docs/MULTI-UTILISATEURS.md section 5.
15. ~~**Droits orphelins Open WebUI**~~ **résolu le 18/11** : le propriétaire a lancé `delete` ; `verify` donne deux lignes OK
    (0 compte d'essai, 0 droit orphelin), code de sortie 0. Historique : le compte de test était supprimé, mais 15 droits de lecture qui le visaient
    restent sur les fiches FYGO (sans effet : le compte n'existe plus). Vérifié le 18/11 par le contrôle en lecture
    seule `python3 -I scripts/openwebui-test-account.py verify` (« droits orphelins : 15 »). Les retirer demande
    l'autorité d'administrateur, dans le terminal du propriétaire : `python3 -I scripts/openwebui-test-account.py delete`,
    puis `… verify` (attendu : deux lignes OK, code de sortie 0). Une suppression directe dans la base d'Open WebUI
    contournerait son contrôle d'administration : écartée.
16. **Veille (Intelligence & Optimization)** — décisions restantes (18/11) :
    a) ~~retirer `fygo-watch.timer`~~ **fait le 18/11** sur accord : ses requêtes sont reprises dans la collecte, son rôle de
       capitalisation par la base `veille-ia` ; `fygo watch` reste lançable à la main ; rétablir :
       `systemctl --user enable --now fygo-watch.timer` ;
    b) ~~base `veille-ia`~~ **faite le 18/11** sur accord (`[knowledge] auto_exclude`, vérifiée sur l'adaptateur réel) ;
    c) téléchargement **à côté** de l'actuelle pour mesure par `fygo intel candidate` (docs/PROTOCOLE-COMPARAISON.md) :
       llama.cpp b12499 (la plus récente vue par la veille) ; image Open WebUI v0.13.4-slim (outillage prêt et vérifié sans téléchargement : `scripts/owui-candidate.sh`) ;
    e) runtime ROCm en espace utilisateur (pip, `~/upstream/venv-rocm`, sans sudo, plusieurs Go) — analyse et limites :
       docs/ROCM-ANALYSE.md ; Vulkan reste le moteur en service ;
    d) relire et ajuster la liste des sources (sources.py, `DEFAULT_SOURCES`) et les pondérations (page Optimisation).
12. **Images depuis le chat** : **activées** le 17/11 sur décision du propriétaire, validées 7 / 7 (docs/CHAT.md section 12).
    Désactiver : retirer `"media"` de `[guardian.roles] chat`, redémarrer `fygo-chat-adapter`.

## Pièges connus

- Dans `fygo.toml`, un nom de table ne doit pas contenir de point (`wan21-t2v-1.3b` devient deux niveaux) : écrire `1_3b`.
- Une mission arrêtée par `systemctl --user stop` reste « running » en base : la marquer `failed` à la main.
- Enchaîner `tests | tail && commit` ne protège de rien (`tail` réussit toujours) : tester le mot « OK » avant de commiter.

- Bac à sable Claude Code : pas de GPU, pas de systemd, pas de Podman, services locaux
  injoignables. Pour ces besoins, commande hors bac à sable (voir CLAUDE.md) ; sinon
  `FYGO_PROFILE=cpu scripts/with-llm.sh <commande>`.
- `-ngl 0` ne suffit pas pour une mesure CPU : il faut `-dev none` (fait par `fygo bench`).
- Trois modèles chargés finissent par remplir le swap (constaté le 16/11) : `models_max = 2` (ADR-032) ; gpt-oss-120b se charge à la demande.
- Avant `fygo autotune` avec le modèle de 63 Go : `systemctl --user stop fygo-llm`, puis
  le relancer — sinon la VRAM ne suffit pas pour la mesure et le service ensemble.
- Les modèles bouclent parfois en raisonnement jusqu'à épuiser `max_tokens` : rattrapé
  une fois, puis compté (`fygo report`).
- La recherche web envoie les mots cherchés à des moteurs publics (docs/SECURITY.md) :
  vider `[search] url` pour une mission confidentielle.
- Une évaluation longue se lance détachée :
  `systemd-run --user --unit fygo-eval --collect scripts/eval-all.sh <étiquette> 2 <modèles…>` ;
  redémarrer `fygo-llm` pendant qu'elle tourne la fausse.
- Ne pas écrire d'heures estimées dans ACTIVITY_LOG.md : prendre `date` ou les commits.
- Modifier `fygo.toml` ou `fygo/` : redémarrer `fygo-llm` et/ou `fygo-ui` pour que les
  services voient le changement.
- Un PDF converti par MarkItDown peut perdre toutes ses espaces : les PDF passent par pypdf (ADR-036).
- L'API GitHub « releases/latest » ignore les préversions ; llama.cpp ne publie que des préversions `bNNNNN`.
- `systemctl --user` est en état `degraded` à cause d'une unité snap sans rapport.

- FYGO Chat : Open WebUI apparie un renvoi `[n]` du texte à la n-ième source reçue en annotation — l'adaptateur envoie donc
  tous les extraits fournis, dans l'ordre. Le paramètre d'URL `q` remplit la saisie sans l'envoyer. Le conteneur rejoint
  l'adaptateur par `pasta -T` (boucle locale de l'hôte, ce seul port). `allowed_domains` ne s'emploie pas avec une commande hors bac à sable.

## Où sont les choses

| Quoi | Où |
|---|---|
| Dépôt (local uniquement, branche `main`) | `~/workspace/fygo-os` |
| llama.cpp b12418 (Vulkan + CPU) | `~/upstream/llama.cpp-b12418-vulkan/llama-b12418` |
| Modèles GGUF + `SHA256SUMS` | `~/models` (98 Go) |
| Base, plan de calcul, clé d'API locale, espaces de travail | `var/` (non versionné) |
| Unités systemd installées | `~/.config/systemd/user/fygo-{llm,ui,search}.service`, `fygo-{backup,watch}.{service,timer}` (sources : `deploy/`) |
| Outils tiers hors noyau | `~/upstream/venv-tools` |
| Rapports de veille | `var/reports/veille-AAAA-MM-JJ.md` |
| Images ROCm (à ne pas redistribuer, licence non clarifiée) et SearXNG | stockage Podman utilisateur (docs/INSTALLATIONS.md) |
| Clones d'expériences / sauvegardes | `~/experiments` / `~/backups` |
| Corpus RAG de démonstration / essai LoRA | `~/experiments/kb-demo` / `~/experiments/lora-demo` |
| Environnements V0.2 hors noyau | `~/upstream/venv-mcp`, `~/upstream/venv-lora`, `~/upstream/llama.cpp-b12418-src` |
| Skills / pipelines | `skills/` / `pipelines/` |
| Moteur et poids multimédias / sorties | `~/upstream/sdcpp-master-532d2c1`, `~/models/creative` / `var/creative` |

## Machine

Ubuntu 26.04.1, noyau 7.0.0-43, Ryzen AI MAX+ 395 (16c/32t), Radeon 8060S (RADV, Mesa
26.0.8, Vulkan 1.4.335), 96 Gio de VRAM réservée + 30,5 Gio de RAM système, swap 8 Gio,
≈ 1,6 To libres. Python 3.14.4, git 2.53, Podman 5.7.0. Pas de cmake, node, uv.

## Suite

`docs/NEXT_STEPS.md` (priorités) et `docs/ROADMAP.md` (jalons).

## Prochaine mission : V0.13 (reçue le 21/11, non commencée)

Énoncé et cadrage d'exécution : docs/V013-MISSION.md. À lancer dans une **session neuve** (règles d'économie du quota,
docs/V012-AUDIT-EFFICACITE.md § 5). Elle peut commencer pendant la surveillance de la V0.12 : elle
se développe dans un clone isolé et ne touche pas la production.

### Complément V0.13 — suivi de production V0.12 et protocole du palier 5 (21/11)

- **Surveillance active, indépendante de Claude Code :**
  - minuteur systemd utilisateur **transitoire** `fygo-surv-v012.timer`, toutes les 15 min ;
  - il lance `scripts/surveillance-v012.py` et écrit dans `~/logs/surveillance-v012/mesures.jsonl` ;
  - il s'arrête seul après le 22/11 8 h 20 ;
  - il ne survit pas à un redémarrage de la machine : une coupure apparaîtra comme une lacune dans le bilan.
  - Mesures : santé, journaux des 5 services (les clients déconnectés sont comptés à part, c'est bénin), `ui_error`,
    VRAM et GTT, RAM, modèles chargés, codes HTTP du portail et de l'adaptateur.
- **À la reprise :** `python3 scripts/surveillance-v012.py --bilan` produit le bilan horodaté. Il distingue les périodes
  observées des lacunes. Le reporter dans le rapport de la V0.13.
- **Palier 5 :**
  - protocole et critères d'acceptation : docs/V013-PALIER5-PROTOCOLE.md ;
  - contrôle d'indépendance du jeu : evals/jeu_independance.py ;
  - commande unique : evals/palier5_validation.sh ;
  - le jeu n° 7 reste à construire. **Palier 2 : pas sans accord explicite.**

### V0.13 livrée en candidate (21/11, après-midi)

- **Branche `v013` et étiquette `v013-rc1`**, rapatriées dans ce dépôt **sans fusion** ; clone d'intégration
  `~/experiments/fygo-v013`.
- **Contenu :** rubrique « À propos » en trois niveaux (`/a-propos`) et Observatoire IA (`/observatoire`).
- **Tests :** 891 OK, 5 ignorés ; vérification Firefox à 1 280 et 390 px.
- **Rapport, décisions et paliers de déploiement :** docs/V013-RAPPORT.md, sur la branche.
- **Aperçu encore actif :** essai `v013` sur :8098 (commit 336e077, avec une copie de la base et les données de
  l'Observatoire). Pour l'arrêter : `python3 scripts/essai.py nettoyer v013`.
- **Rien n'est fusionné, installé ni activé.** Le minuteur de l'Observatoire et les notifications attendent l'accord du
  propriétaire.

## Fusion V0.13 du 21/11, 13 h 22 (palier 1, accord du propriétaire)

- **Sauvegarde :** `~/backups/fygo-full-20261121-130743`, vérifiée 14/14.
- **Retour arrière :** étiquette `prod-avant-v013` (11c172f).
- **Fusion et commits :** fusion 6bf061f, puis 5d93791 (Observatoire IA accessible depuis le portail : lien rapide,
  carte dans la section Veille, entrée du registre).
- **Tests :** 891 OK (5 ignorés) ; `release-check` conforme.
- **Redémarrage :** **fygo-ui seul**, à 13 h 22. fygo-chat-adapter (8 h 20), fygo-llm, fygo-chat et fygo-search n'ont
  pas été touchés.
- **Contrôles :**
  - santé VERTE ;
  - 0 erreur dans les journaux depuis le redémarrage ;
  - routes en 200 ;
  - Firefox à 1 280 et 390 px.
- **Automatisations toujours désactivées :**
  - aucun minuteur `fygo-observatoire` installé ;
  - aucune collecte lancée : les tables `obs_*` sont vides et la page affiche « jamais collecté » ;
  - aucune notification.
- **Palier 2** (première collecte manuelle) et suivants : **seulement avec l'accord du propriétaire**.
- **Retour arrière :**

  ```
  git reset --hard prod-avant-v013
  systemctl --user restart fygo-ui
  ```

## Mission V0.14 du 21/11 (14 h 20 → 15 h 40) — Observatoire exploitable, candidate non déployée

- **Palier 2 de la V0.13 fait** : première collecte manuelle en production à 14 h 22, état « partiel », 854 entrées.
  Sauvegarde préalable : `~/backups/v014/intel-avant-collecte.db`.
- **Candidate `v014-rc1`** : branche `v014`, clone `~/experiments/fygo-v014`, rapatriée ici **sans fusion**.
  - 908 tests OK.
  - Rapport : `docs/V014-RAPPORT.md` (sur la branche) ; journal : `~/experiments/MISSION-V014.md`.
- **Contenu :**
  - correctifs de collecte : lecture partielle, aussi dans la veille ; cache ; quotas GitHub ;
  - SWE-bench et LMArena en 6 tableaux ;
  - évolutions des 10 assistants (statut, hors-sujet) ;
  - audit des sources (`fygo intel sources`) ;
  - `--controle`, `--dues`, `--pistes` ;
  - interfaces.
- **Production inchangée** (`main` a855a75, santé VERTE). Aucun minuteur Observatoire n'est installé, aucune
  notification.
- **En attente du propriétaire** : `docs/V014-RAPPORT.md` § 6.
  1. Fusion de la V0.14 (palier 1).
  2. Collecte quotidienne avec `--dues`, à 7 h 40.
  3. Réduction des requêtes arXiv.
  4. Jeton GitHub.
  5. Copilot.
- **Bilan de la surveillance V0.12** : `python3 scripts/surveillance-v012.py --bilan`, après le 22/11 à 8 h 20.

## Fusion V0.14 du 21/11 (15 h 54) — palier 1

- **Sauvegarde :** `~/backups/fygo-full-20261121-154040`, vérifiée 14/14.
- **Retour arrière :** `git reset --hard prod-avant-v014` (af83f3f), puis `systemctl --user restart fygo-ui`.
- **Fusion :** 2abfd71. 908 tests OK, `release-check` OK. **Seul fygo-ui a été redémarré**, à 15 h 54. Santé VERTE,
  0 erreur dans les journaux.
- **Collecte manuelle de vérification**, de 15 h 55 à 15 h 58 : état « partiel », 197 s, 77 requêtes.
  - 473 nouveaux résultats de classement (SWE-bench, LMArena).
  - Seule erreur : un HTTP 500 temporaire de Hugging Face sur l'Open LLM Leaderboard (MMLU-PRO).
  - Contrôles : 1 377 enregistrements. 2 anomalies : Lyria 3 Clip et Pro Preview, prix 0/0 chez OpenRouter. Aucune
    contradiction.
- **Collecte automatique : non activée.** Aucun minuteur Observatoire n'est installé.
- **Défaut mineur restant (interface) :** deux changements rapides de filtre dans « Évolutions » peuvent afficher la
  réponse la plus ancienne (requêtes concurrentes). L'API filtre correctement.
- **En attente du propriétaire :** paliers suivants de `docs/V014-RAPPORT.md` § 6 (2 à 5).

## Mission V0.15 du 22/11 (11 h 05 → 11 h 20) — fiabilisation de l'Observatoire, candidate non fusionnée

- **Surveillance V0.12, bilan final :**
  - santé VERTE sur 87 passages sur 87 ;
  - 0 erreur applicative ;
  - lacune de 2,4 h au démarrage, le 21/11 de 8 h 20 à 10 h 46 ;
  - 2 lignes `pasta epoll_ctl` bénignes dans fygo-chat ;
  - le minuteur s'est arrêté comme prévu.
- **Production V0.14 :** les 5 services sont actifs et les routes répondent 200. La veille du 22/11 a rétabli les
  5 recherches GitHub.
- **Branche `v015`**, étiquette `v015-rc1`, clone `~/experiments/fygo-v015`, rapatriée ici sans fusion. Elle apporte :
  - Lyria : un prix 0 / 0 hors gratuité devient « non publié en jetons » ;
  - arXiv : une seule requête au lieu de 5 ;
  - l'historique des rangs LMArena ;
  - la correction de la course des filtres (Évolutions et Classements) ;
  - le minuteur proposé en `--dues`.
- **Tests :** 915 OK.
- **Rapport et plan :** `docs/V015-PLAN.md` (sur la branche).
- **En attente du propriétaire :** `docs/V015-PLAN.md` § 7.
  1. Fusion de `v015`.
  2. Minuteur de l'Observatoire à 7 h 40.
  3. Jeton GitHub.
  4. Grille tarifaire officielle.
  5. Copilot.

## Fusion V0.15 du 22/11 (11 h 23) — palier 1

- **Fusion :**
  - sauvegarde `~/backups/fygo-full-20261122-112259`, vérifiée 14/14 ;
  - point de retour `prod-avant-v015` = 8015d52 ;
  - fusion e3c5a32 (`v015-rc1`) ;
  - fygo-ui seul redémarré.
- **Vérifications après fusion :**
  - les 5 services sont actifs, sans erreur dans les journaux ;
  - 68 tests ciblés OK ;
  - `release-check` OK ;
  - Firefox, en 1 280 et 390 px : Observatoire (6 onglets) et « À propos » sans erreur JavaScript ni débordement ;
  - filtres sans course ; colonne « Évolution » des classements.
- **Lyria :** encore 0 / 0 dans la base de production. Les deux prix passeront « non publié » à la prochaine collecte des
  tarifs.
- **Défaut trouvé (V0.13 et V0.14) :** la veille de 6 h 15 efface l'état des sources `obs:*`, et l'Observatoire affiche
  « jamais collecté ».
  - Corrigé sur `v015`, étiquette **`v015-rc2`** (ae617f8), test de régression, **non fusionné**.
- **Palier 2 préparé, NON activé :** `docs/V015-PALIER2.md` (branche). Aucun minuteur d'Observatoire n'est installé.
- **Retour arrière :** `git reset --hard prod-avant-v015`, puis `systemctl --user restart fygo-ui`.
- **En attente du propriétaire :**
  1. Fusion de `v015-rc2` (préalable au palier 2).
  2. Palier 2.
  3. Jeton GitHub.
  4. Grille tarifaire officielle.
  5. Copilot.

## Fusion V0.15-rc2 du 22/11 (11 h 33) — palier 1

- **Fusion :**
  - sauvegarde `~/backups/fygo-full-20261122-113322`, vérifiée 14/14 ;
  - point de retour `prod-avant-v015rc2` = d7aebcc ;
  - fusion 525eb0d ;
  - fygo-ui seul redémarré.
- **Vérifications après fusion :**
  - les 5 services sont actifs ;
  - 0 erreur dans les journaux ;
  - 69 tests ciblés OK ;
  - `release-check` OK.
- **Collecte manuelle `--dues`, à des fins de vérification :**
  - premier passage : 4 sections, 75 requêtes, 270 s, état « partiel » (délai dépassé sur LMArena coding) ;
  - second passage : rien à collecter, 0 requête.
- **Historique conservé :**
  - 3 collectes ;
  - 1 660 enregistrements ;
  - 44 lignes `obs:*` recréées ;
  - 4 sections « à jour » ;
  - contrôle : 0 anomalie ; Lyria « non publié en jetons ».
- **Palier 2 : préparé, NON activé.** Voir `docs/V015-PALIER2.md` (mesures au § 5). En attente de l'accord du
  propriétaire.

## Affichage des versions, 22/11 (12 h) — correctif `v016-rc1`, fusionné le 22/11 à 23 h (voir plus bas)

- **Cause :**
  - `__development__ = "0.10"` est écrit à la main dans `fygo/__init__.py` et n'a jamais été mis à jour après les
    fusions V0.11 à V0.15 ;
  - le libellé affiche le HEAD du dépôt et non le commit chargé par fygo-ui ;
  - le compte « commits non publiés » part de `v0.7.0` ;
  - le CHANGELOG n'a pas de sections 0.11 à 0.15.
- **Correctif** (branche `v016-versions`, clone `~/experiments/fygo-versions`) — une seule source de vérité, les
  étiquettes Git :
  - version publiée `vX.Y.Z` (`__version__` n'en est plus qu'un miroir contrôlé) ;
  - version en production = dernière étiquette `vNNN-rcN` contenue dans le commit **en service** ;
  - candidate = `vNNN-rcN` non fusionnée ;
  - synchronisation : fichiers de code non chargés entre le commit en service et HEAD.
- **Tests :** suite complète OK. Portail, Dashboard et « À propos » sont cohérents dans un aperçu Firefox (1 280 et
  390 px).
- **En attente du propriétaire :** fusion de `v016-rc1` (palier 1, redémarrage de fygo-ui seul).

## Mission nocturne V0.16 + V0.17, 22/11 (22 h 58) → 23/11

### Phase 0 — V0.16 fusionnée (palier 1, accord du propriétaire)

- **Sauvegarde** `~/backups/fygo-full-20261122-225808`, vérifiée 14/14.
- **Étiquette de retour arrière** `prod-avant-v016` = a7c7861.
- **Fusion** f8f68da, puis :
  - CHANGELOG 0.16 : 55ff5f9 ;
  - correctif de test 129997f — `TestDashboardAttention` dépendait de la date de modification de son propre fichier :
    échec d'horloge, pas une régression.
- **Seul fygo-ui a été redémarré**, et il charge 55ff5f9.
- **Libellé identique sur le portail et le Dashboard** : « FYGO OS 0.16 en production (v016-rc1) · dernière version publiée
  0.7.0 · commit en service 55ff5f9 · dépôt … : code identique (documentation seulement) ». À propos est cohérent.
  Vérifié dans Firefox à 1 280 et 390 px.
- **release-check** : tous les critères satisfaits, 917 tests. Journaux sans erreur, 5 services actifs.
- **Retour arrière** : `git reset --hard prod-avant-v016` puis `systemctl --user restart fygo-ui`.

### Phase 2 — palier 2 de l'Observatoire ACTIVÉ (accord du propriétaire), le 22/11 à 23 h 25

- `fygo-observatoire.timer` est activé : `--dues` chaque jour à 7 h 40, avec jusqu'à 10 min de décalage aléatoire.
  Premier passage le 23/11 vers 7 h 45.
- `Linger=yes` : le minuteur fonctionne sans session ouverte.
- **Passage manuel de contrôle** : « rien à collecter », code 0, 0,07 s de CPU, 18 Mio au plus.
- **À contrôler après 7 h 45** :
  - `journalctl --user -u fygo-observatoire --since today` ;
  - `python3 -m fygo intel observatoire --resume`.
- **Retour arrière** : docs/V015-PALIER2.md § 4.
- **Limite tant que la V0.17 n'est pas fusionnée** : une collecte où tout échoue sort avec le code 0, état « partiel ».

### V0.17 — release candidate `v017-rc1`, NON fusionnée

- **Emplacement** : branche `v017`, clone `~/experiments/fygo-v017`.
- **Documentation** :
  - critères : `docs/V017-CRITERES.md` ;
  - rapport : `docs/V017-OBSERVATOIRE.md`.
- **Contenu** :
  - signaux GitHub séparés, tendance datée et légitimité ;
  - détails des assistants ;
  - vue par dimension et comparaison des classements ;
  - comparabilité des prix ;
  - onglet « Pistes FYGO » (recommandations explicables, sans action) ;
  - état « échec » avec code de sortie 1.
- **Aperçu isolé** : arrêté après les vérifications Firefox.
- **En attente du propriétaire** : fusion de `v017-rc1` au palier 1 (sauvegarde, fusion, redémarrage de fygo-ui seul ;
  le minuteur prendra le nouveau code à son passage suivant).


## Mission V0.18, 23/11 (14 h 13 → 15 h 20) — centre de surveillance, candidate `v018-rc1` NON fusionnée

### Phase 0 — V0.17 fusionnée (palier 1, accord du propriétaire donné dans la mission V0.18)

- Contrôle de départ : santé VERTE ; minuteur de l'Observatoire passé le 23/11 à 7 h 44 (« rien à collecter » : âge
  20,1 h depuis la collecte manuelle du 22/11 à 11 h 38 — voir plus bas, corrigé en V0.18).
- **Sauvegarde** `~/backups/fygo-full-20261123-141506`, vérifiée 14/14. **Étiquette** `prod-avant-v017` = 4bb6dc6.
- **Fusion** b96db16 (conflit du seul CHANGELOG, résolu). **Seul fygo-ui redémarré** ; il sert b96db16 : « FYGO OS 0.17 en
  production (v017-rc1) · dernière version publiée 0.7.0 ». Santé VERTE, **release-check : tous les critères OK**.
- **Retour arrière** : `git reset --hard prod-avant-v017` puis `systemctl --user restart fygo-ui`.

### V0.18 — release candidate `v018-rc1` (a0b2a5a), branche `v018`, clone `~/experiments/fygo-v018`

- **Rapport** : `git show v018-rc1:docs/V018-SURVEILLANCE.md` (architecture, inventaire des contrôles, tests, consommation,
  limites, paliers de déploiement et retour arrière) ; fiabilisation de l'Observatoire :
  `docs/V018-OBSERVATOIRE-FIABILISATION.md` sur la branche.
- **Contenu** : `fygo/surveillance/` (collecteur, stockage `var/surveillance.db` avec rétention, expurgation, API en lecture
  seule), page `/surveillance` (portail → Vue générale, navigation commune), CLI `python3 -m fygo surveillance
  collecte|etat|incidents|integrite|notifier --essai|purge`, unités `deploy/fygo-surveillance.{service,timer}` **non
  installées**, ntfy préparé **inactif**, `scripts/surveillance-scenarios.py`.
- **Vérifié** : 968 tests OK (une seule suite, code final) ; 6/6 scénarios réels sur serveurs jetables ; 25 passages réels
  (0,28 s, 0,07 s de CPU, ≤ 48 Mio, ≈ 131 lignes écrites par passage) ; Firefox 1 280 et 390 px sans erreur.
- **Aperçu isolé** `essai v018` (port 8098) : laissé **en marche** pour que le propriétaire voie la page avec ses mesures
  réelles ; `python3 scripts/essai.py arreter v018` pour l'arrêter.
- **Observatoire (sur la branche)** : un « jour sauté » existait après une collecte tardive (le 23/11 7 h 44 en est
  l'exemple) : `due_sections()` tient désormais compte du changement de jour. Tant que la V0.18 n'est pas fusionnée, le
  minuteur de demain (24/11 ≈ 7 h 45) collectera normalement (âge > 23 h).

### En attente du propriétaire

1. Fusion de `v018-rc1` (palier 1 : sauvegarde, `prod-avant-v018`, fusion, redémarrage de fygo-ui seul).
2. Installation du minuteur `fygo-surveillance.timer` (palier 2, toutes les 5 min).
3. Activation de ntfy pour le niveau critique (palier 3).

## Fusion V0.18 + palier 2 de la surveillance, 23/11 (15 h 25 → 16 h 05), accord du propriétaire

- **Avant** : sauvegarde `~/backups/fygo-full-20261123-152…` vérifiée 14/14 ; 5 services actifs ; release-check avant
  fusion : 1 test en échec (`TestNiveaux`) — test figé sur « pas de version en développement », faux dès qu'une candidate
  non fusionnée existe (`v018-rc1`) : corrigé (4070181), sans changement de code.
- **Palier 1** : étiquette `prod-avant-v018` = 4070181 ; fusion 17d6dfc (conflit du seul CHANGELOG) ; **seul fygo-ui
  redémarré** (deux fois : fusion, puis alignement sur 994ac2f). release-check après fusion : **11/11, 968 tests**.
  Routes `/`, `/surveillance`, `/dashboard`, `/observatoire`, `/a-propos`, `/missions` et API : 200. Firefox 1 280 et
  390 px sur la production : 11 onglets, aucune erreur JavaScript, aucun débordement.
- **Palier 2** : `fygo-surveillance.timer` installé et actif (toutes les 5 min, unité durcie `NoNewPrivileges`,
  `UMask=0077`). Passages réels : 15 h 43, 15 h 49, 15 h 55… code 0, 0,11 s de CPU, ≈ 40 Mio, ≈ 132 lignes écrites,
  1,3 s (plafond CPU 20 %) ; base `var/surveillance.db` en 600 ; 0 incident.
- **Correctif après fusion (20f03fe)** : alerte de fraîcheur de l'Observatoire à l'échéance manquée (24 h × fréquence
  + 6 h) au lieu de 48 h × fréquence, qui n'alertait qu'après DEUX collectes manquées et pouvait basculer pendant la
  collecte du surlendemain. L'étiquette « ancien » de l'Observatoire reste à 48 h × fréquence.
- **ntfy : NON activé** (décision du propriétaire) ; les alertes restent dans l'interface pour analyser les faux positifs.
- **Observation de 24 h, autonome** : `fygo-surveillance-bilan.timer` (ponctuel, **24/11 à 16 h**, rattrapé au démarrage)
  écrit `var/reports/surveillance-bilan-AAAAMMJJ-HHMM.md` (lecture seule, sans Claude). À tout moment :
  `python3 scripts/surveillance-bilan.py --heures 24`. Contenu : passages manquants, incidents et faux positifs probables,
  anomalies, ressources (médiane, p95, max), propositions de seuils, rétention.
- **Retour arrière** :
  - minuteurs : `systemctl --user disable --now fygo-surveillance.timer fygo-surveillance-bilan.timer`, puis suppression
    des quatre fichiers `fygo-surveillance*` de `~/.config/systemd/user` et `daemon-reload` ;
  - code : `git reset --hard prod-avant-v018` puis `systemctl --user restart fygo-ui` ;
  - données : `var/surveillance.db*` supprimable sans effet sur le reste.
- **Aperçu isolé `essai v018`** : arrêté.

## Mission de 12 h, 23/11 (22 h 37) → 24/11 (1 h 40) — V0.19, candidate `v019-rc2` NON fusionnée

Rapport : **`NIGHT_REPORT_12H.md`** (racine de main et de la branche) ; bilan chiffré : `docs/V019-EFFICACITE.json` sur
la branche, affiché dans l'onglet « Efficacité » de la Surveillance après fusion (et dès maintenant dans l'aperçu).

- **Production inchangée** : aucun redémarrage, aucune fusion ; Assistant au palier 4 ; ntfy inactif ; minuteur de
  surveillance et bilan de 24 h du 24/11 à 16 h toujours programmés.
- **Branche `v019`** rapatriée ici sans fusion (clone `~/experiments/fygo-v019-integ`), étiquettes `v019-rc1` (75bb2f1) et
  **`v019-rc2`** (c4ec306). `release-check` sur le clone : 1 021 tests OK ; critères d'environnement à revérifier après
  fusion.
- Chantiers : missions 17/17 scénarios (7/17 avant) ; Observatoire vérifiable (méthodologie 13/13, prix non vérifiés
  signalés) ; Surveillance (nature des informations, courbes, récurrences, faux positifs) ; navigation cohérente ;
  option `ubatch = 2048` (premier jeton −9,8 %, inactive).
- Assistant : palier 5 (rc) rejeté (refus injustifiés, jeux 7 et 8) ; rc2 (palier 5 + `FYGO_CHAT_ABSTAIN_RECHECK`) :
  7 critères sur 8, rejeté au p95 (+5,8 s pour +5 s) ; décision au propriétaire.
- **Aperçu isolé `essai v019`** : en marche sur http://127.0.0.1:8098/ (v019-rc2, copie des bases) ; arrêt :
  `python3 scripts/essai.py nettoyer v019`.
- Commandes de fusion et de retour arrière (étiquette à créer `prod-avant-v019`) : NIGHT_REPORT_12H.md § 9, **non
  exécutées**.

## Fusion V0.19 du 24/11 (10 h 47, palier 1, accord du propriétaire) et travaux de l'après-midi

- **Fusion** : `v019-rc2` → main (1415634). Point de retour : étiquette `prod-avant-v019` (f56d290) et sauvegarde vérifiée.
  Seul fygo-ui a été redémarré. L'adaptateur n'a pas été redémarré : le code rc2 y dort, et il est désactivé par défaut.
- **Contrôles après fusion** : 5 services actifs, `release-check` 11/11 (1 021 tests), routes 200, version 0.19, page
  Surveillance et onglet Efficacité vérifiés à 1 280 et 390 px (0 erreur JS, 47/47 lignes ; B, C, D, F « en production »).
- **Observatoire** : la collecte du 24/11 (7 h 42) est terminée sans erreur. Celle du 23/11 a été manquée à cause de
  l'ancienne règle « âge ≥ 23 h » après une collecte manuelle tardive le 22/11 ; c'est corrigé en V0.18.
- **Liens LMArena** : le site est devenu arena.ai et est protégé par Cloudflare. La correction est sur la branche
  `v020-obs` (0301a19), rapatriée **sans fusion** ; elle demande un redémarrage de fygo-ui.
- **Mesures** : docs/V020-UBATCH-MEMOIRE.md (ubatch 2048 : +0,3 à +0,5 Gio de VRAM par modèle, lecture de l'invite −11 à
  −31 %) et docs/V020-THERMIQUE.md (pas d'étranglement soutenu ; pic GPU 89 °C pendant 2 s).
- **Audit et feuille de route** : docs/AUDIT-GLOBAL-V019.md (51 capacités classées) et docs/FEUILLE-DE-ROUTE-QUOTIDIEN.md
  (jalons J1 à J6).
- **Jeu n° 9 et rc3** : branche `v020-lat` (d9cdb67), rapatriée **sans fusion** ; rapport docs/V020-ASSISTANT-JEU9.md sur
  la branche. Le jeu 9 a été gelé avant la mesure (SHA-256 96a00184…). rc3 = rc2 + `FYGO_CHAT_FAST_REVISE=1`.
  - Justesse : prod 13/40, rc2 31/40, rc3 33,5/40.
  - Latence : médiane 12,9 / 12,4 / 10,5 s ; p95 36,2 / 36,1 / 35,4 s.
  - **Ni rc2 ni rc3 n'est recommandé en l'état** : le critère 5 n'est pas rempli (3 à 4 refus injustifiés pour 2 permis).
    Les 7 autres critères sont remplis.
  - Prochaine étape : corriger les causes des refus (§ 8 du rapport), puis valider sur un jeu n° 10 gelé.

### En attente du propriétaire (24/11)
1. Fusion de `v020-obs` (liens LMArena) et redémarrage de fygo-ui.
2. `ubatch = 2048` en production (redémarrage de fygo-llm).
3. Palier 5 : aucune activation, puisque le critère 5 échoue. Accord à donner pour le chantier « refus injustifiés » et
   le jeu n° 10.
4. Facultatif : redémarrer fygo-chat-adapter pour charger le code V0.19 dormant (sans effet tant que les options sont
   désactivées).

## Arrêt programmé de la machine, 24/11 vers 12 h 35 — état figé pour la reprise

- **Mission en cours** (validation du 24/11) : les 8 points et l'audit sont **terminés** (section précédente). Rien n'a été
  interrompu, et aucun développement ni banc n'était en cours à l'arrêt.
- **Branches** :
  - main = b638c05, en production (V0.19) ;
  - `v020-obs` (0301a19, liens LMArena) et `v020-lat` (d9cdb67, jeu 9 et rc3) sont rapatriées sans fusion ;
  - les clones ~/experiments/fygo-v020-obs et ~/experiments/fygo-v020-lat sont propres.
  - Résultats bruts du jeu 9 : ~/experiments/fygo-p5-eval/reports-jeu9/ et ~/experiments/fygo-p5-eval/dev-v020/.
- **Services** : fygo-ui, fygo-llm, fygo-chat-adapter, fygo-chat et fygo-search sont activés (`enabled`). Linger = yes,
  donc ils démarrent au boot sans session ouverte.
- **Minuteurs actifs** : surveillance (5 min), bilan de surveillance, sauvegarde (3 h 30), veille (6 h 15), synthèse,
  Observatoire (7 h 42).
- **Fonctions** : V0.19 telle que fusionnée. Les options suivantes restent désactivées : palier 5 (rc2/rc3), ubatch 2048,
  revérification, mémoire conversationnelle, identité web, actions web.
  - L'adaptateur n'a pas été redémarré depuis le 21/11. Il recharge donc le code V0.19 au boot, ce qui est sans effet
    tant que les options restent désactivées.
- **Sauvegarde complète** : ~/backups/fygo-full-20261124-123056, vérifiée par restauration (14/14). `quick_check` est ok
  sur fygo.db, surveillance.db, intel.db et webui.db.
- **Nettoyage** : 4 boucles d'attente orphelines (sandbox) des missions V0.10 et V0.11, vieilles de 4 jours, ont été
  arrêtées. Aucun aperçu d'essai (:8094, :8098) ne tournait.
- **Au redémarrage** :
  1. `systemctl --user is-active fygo-ui fygo-llm fygo-chat-adapter fygo-chat fygo-search` ;
  2. `python3 -m fygo doctor` (hors bac à sable) ;
  3. vérifier que le premier passage de `fygo-surveillance.timer` est « ok » ;
  4. ensuite, les décisions « En attente du propriétaire (24/11) » ci-dessus.

## Reprise après redémarrage, 25/11 19 h 45 — contrôle complet (aucune modification de production)

Arrêt réel : 24/11 à 13 h 38 (dernier passage de surveillance à 13 h 36). Boot : 25/11 à 19 h 45. Arrêt d'environ 30 h.

- **Services** : les 5 sont actifs depuis 19 h 45 min 47 s, sans redémarrage (`NRestarts=0`). Aucune unité en échec.
- **Code chargé** : main 446bfab ; `/api/version` indique `code_non_charge` vide. L'adaptateur charge désormais le code
  V0.19, qui reste dormant : aucune variable `FYGO_CHAT_*`, donc palier 4.
- **Minuteurs** : 6 actifs. Les passages manqués ont été rattrapés au boot (`Persistent`), tous avec `Result=success` :
  - sauvegarde (fygo-20261125-194547.db, `quick_check` ok) ;
  - veille 6 h 15 et synthèse ;
  - Observatoire, avec 0 erreur ;
  - bilan de 24 h.
- **doctor** : tout est en ordre (GPU Vulkan Radeon 8060S, 5 modèles présents, 23,5 Gio de RAM libre, 1,6 Tio de disque).
- **release-check** : 10/11 OK, 1 021 tests. Seul KO : n° 10, HANDOVER âgé de 31,5 h (conséquence de l'arrêt). Cette
  section le corrige.
- **Bases** : `quick_check` ok sur fygo.db, surveillance.db (600), intel.db, webui.db et les caches.
- **Routes** : `/`, `/dashboard`, `/surveillance`, `/observatoire`, `/missions`, `/a-propos` et les API répondent 200.
  Open WebUI (:8092), l'adaptateur (:8091), llama-server (:8080) et SearXNG (:8888) sont sains. L'écoute reste locale ;
  :24800 appartient à un autre utilisateur, déjà connu (RAPPORT-VALIDATION-V0.7).
- **Options désactivées, vérifié** :
  - palier 5 / rc2 / rc3 ;
  - `ubatch` (commenté) ;
  - `FYGO_CHAT_MEMORY` ;
  - `identity = "off"` ;
  - `claims_blocking = false` ;
  - `plan_confirmation`, `outils_donnees`, `liens_externes` et `[ui] auth`, absents (désactivés par défaut) ;
  - `[creative.edit] chat = false` ;
  - ntfy de la surveillance inactif.
- **Branches** : `v020-obs` (0301a19) et `v020-lat` (d9cdb67) sont intactes, et leurs clones sont propres. Résultats du
  jeu 9 présents (24 fichiers) ; SHA-256 du jeu gelé : 96a00184….
- **ntfy (claude-ntfy)** : actif, crochets déclenchés dans cette session, ntfy.sh joignable (`healthy`).

**Conséquences normales de l'arrêt :**

- trou de surveillance du 24/11 13 h 36 au 25/11 19 h 47 (≈ 361 passages) ;
- bilan de 24 h automatique vide : sa fenêtre tombait entièrement pendant l'arrêt. Le vrai bilan, en lecture seule
  (`--heures 53`), couvre la période avant l'arrêt : 244 passages, 3 incidents « fraîcheur Observatoire » résolus (la
  collecte manquée du 23/11, déjà expliquée), 0 critique, 0 faux positif ;
- gpt-oss-20b et embed sont chargés par la synthèse de rattrapage. Leur mise en veille est attendue après 900 s ; à
  20 h 03, ils étaient inactifs depuis 12 min. **Non encore constatée.**

**Anomalies réelles, mineures :**

1. Le rattrapage de la veille au boot a démarré avant le DNS : 16 sources sur 56 ont échoué (« Temporary failure in
   name resolution »), contre 1 le 24/11. Les unités utilisateur n'attendent pas le réseau.
   - Correctif proposé : `ExecStartPre` qui attend la résolution DNS, avec un délai maximal, ou `RandomizedDelaySec`.
   - Rattrapage naturel le 26/11 à 6 h 15.
2. `surveillance-bilan.py` annonce « 0 interruption » et « capteur absent ? » quand aucun passage n'a eu lieu dans la
   fenêtre. Il devrait signaler la fenêtre entière comme interruption.
3. Situations déjà connues, sans changement :
   - `obs:benchmarks:lmarena:text/coding` en échec depuis le 23/11 (délai dépassé, arena.ai derrière Cloudflare) ;
   - SearXNG : moteurs wikipedia, wikidata et osm sans `contact_url` ;
   - `fygo-docs` non réindexée depuis le 18/11 (J1).

**Reste à décider** : la section « En attente du propriétaire (24/11) » ci-dessus est inchangée. À y ajouter : retirer le
minuteur ponctuel `fygo-surveillance-bilan.timer`, son passage étant fait.

## Mission V0.20 « efficacité et usage quotidien », 25/11 (20 h 05 →) — changements de PRODUCTION autorisés

Autorisations du propriétaire (25/11) appliquées sur main :

1. **Fusion de `v020-obs`, palier 1** : 36bbc47, liens LMArena.
   - Sauvegarde ~/backups/fygo-full-20261125-201158, vérifiée 14/14.
   - Étiquette de retour : `prod-avant-v020obs`.
   - Suite sur le clone : 1 022 tests OK. Seul fygo-ui a été redémarré ; routes 200 ; `code_non_charge` vide.
2. **`ubatch = 2048`** (8cc3cd9), avec redémarrage de fygo-llm. Mesure avant / après sur le routeur de production, invite
   d'environ 5 500 jetons, 3 mesures après échauffement (`docs/mesures-v020/ubprod*.json` sur la branche `v020`) :

   | Modèle | Lecture de l'invite | Génération | VRAM du modèle |
   |---|---|---|---|
   | gpt-oss-20b | 2 554 → 2 329 ms (−8,8 %) | 72,7 → 74,7 t/s | 12,38 → 12,97 Gio |
   | qwen3.6-35b-a3b | 3 981 → 3 013 ms (−24 %) | 60,4 → 60,3 t/s | 21,69 → 22,17 Gio |

   - Températures : GPU 80 °C au plus, sans baisse de fréquence (2 823 et 2 806 MHz médians en charge).
   - Aucune régression : réglage gardé.
   - Retour arrière : recommenter la ligne dans fygo.toml, puis `systemctl --user restart fygo-llm`. Le préréglage
     précédent est dans ~/backups/llama-preset-gpu-avant-ub2048.ini.
3. **Correctifs d'exploitation, fusion de `v020-ops`** (82c08e5, étiquette de retour `prod-avant-v020ops`) :
   - **Attente du DNS** : `fygo.reseau` enveloppe la collecte de la veille et celle de l'Observatoire. Délai maximal
     300 s ; sans DNS, code 75, puis relance 10 min plus tard (`RestartForceExitStatus=75`), 3 essais au plus en 2 h,
     puis échec visible. Les autres codes de sortie sont conservés.
     - Vérifié sur une unité jetable : 3 relances bornées sur l'échec DNS, aucune sur un vrai échec (code 3 conservé).
     - Constat : systemd 259 ne relance pas une unité sur l'échec d'un `ExecStartPre`, d'où le lanceur `--exec`.
     - Passage réel de fygo-observatoire avec la nouvelle unité : succès.
   - **Bilan de surveillance** :
     - les bords de la période comptent comme des trous, et une période sans passage forme un trou entier ;
     - le bilan affiche la couverture de la période et un avertissement en dessous de 90 % ;
     - chaque trou est qualifié par le journal des démarrages : « machine arrêtée (attendu, pas un incident) »,
       « collecteur interrompu machine allumée — à examiner » ou « surveillance pas encore en service ».
   - **`fygo-surveillance-bilan.timer` retiré** : désactivé et supprimé, copie dans ~/backups/units-avant-v020ops/. Le
     service reste lançable à la main. La surveillance permanente (5 min) n'est pas touchée : 5 minuteurs actifs.
   - Unités installées : fygo-intel-collect.service et fygo-observatoire.service (les anciennes sont copiées au même
     endroit).

Développement de la mission (branche `v020` du clone ~/experiments/fygo-v020, non fusionnée) : voir le rapport final de
mission.

### Fin de mission V0.20 (25/11, 22 h 45) — candidate `v020-rc1`, NON fusionnée

- Branche `v020` (dd04b90) rapatriée sans fusion. Clones : ~/experiments/fygo-v020, -integ, -docs et -j3.
- Rapport : `git show v020-rc1:NIGHT_REPORT_V020.md`. Assistant : `git show v020-rc1:docs/V020-ASSISTANT-JEU10.md`.
- **Assistant** : rc4 sur le jeu 10 donne 35/40, 2 et 1 refus injustifiés, 0 vide, 0 absence inventée, mais un p95 de
  44,7 s contre 31,7 s en prod. Critère 6 non rempli : **non recommandé**. Le palier 4 reste en production.
- **n-grammes** : génération +3,6 %, non retenu.
- **fygo-docs** : la nouvelle indexation, prête dans une base parallèle, donne 16/20 justes avec renvoi pertinent contre
  1/20 pour l'ancienne. Bascule non faite.
- **J3** : documents 10/10 en essai ; outils de données 4/10 (déconseillés) ; pas de recherche web dans le chat.
- **Résilience** : la Surveillance affiche « inconnu » si les données sont insuffisantes (sur la branche). SQLite tient
  60/60 SIGKILL sur copies.

#### En attente du propriétaire (25/11), par ordre d'intérêt

1. Fusion de `v020-rc1`, palier 1 : redémarrage de fygo-ui et de fygo-chat-adapter.
2. Bascule de fygo-docs vers la nouvelle indexation.
3. Installation de fygo-garder-chaud et de l'unité fygo-watch corrigée.
4. Chantier suivant de l'Assistant : budget de bout en bout de la revérification, indice de base précoce, jeu n° 11.
5. J3 : dépôt de documents depuis le chat ; recherche web dans le chat.
6. Restent ouverts du 24/11 : identité par compte, téléchargements, OCR.

## Mission V0.21 (25/11, à partir de 23 h) — changements de PRODUCTION autorisés (section 1)

- **Fusion `v020-rc1`** (palier 1) : sauvegarde fygo-full-20261125-230852 vérifiée 14/14, étiquette `prod-avant-v020`, fusion
  d76bfc0. Un premier essai de fusion contenait des marqueurs de conflit (CHANGELOG) : il a été annulé par
  `reset --hard prod-avant-v020` AVANT tout redémarrage, puis refait proprement.
  - **Test instable :** la cause est identifiée. La boucle d'attente sortait sur l'état « pending » (fil pas encore démarré,
    machine chargée). Corrigé dans 47f021b ; 1 067 tests OK.
  - Redémarrage de fygo-ui et de fygo-chat-adapter. Routes 200, code chargé, 0 variable du palier 5, Surveillance « ok ».
- **Bascule de fygo-docs** : 517 extraits / 517 vecteurs, `quick_check` ok, recherche hybride vérifiée.
  - Retour arrière vers l'index d'AVANT la mission (422 extraits, 422 vecteurs, exporté de la sauvegarde) :
    `python3 -I scripts/kb-fygo-docs.py --retour var/kb-archives/fygo-docs-avant-v021-20261125.db`.
  - **Incident :** un appel `kb-fygo-docs.py --help` a lancé l'ancienne réindexation en place, dans le bac à sable, donc
    sans embeddings. Pendant environ une minute, 313 extraits sur 516 sont restés sans vecteur, jusqu'à la bascule.
    L'archive `fygo-docs-20261125-231805.db` contient cet état intermédiaire : **ne pas l'utiliser**.
  - Correctif b38e513 : sans option explicite, plus rien n'est écrit ; la réindexation en place exige `--en-place`.
- **Garder chaud** (gpt-oss-20b, 8 h → 22 h) : `[llm_server.garder_charge] actif = true` ; minuteur `fygo-garder-chaud.timer`
  activé.
  - Mesures (~/experiments/garder-chaud/mesures.jsonl) :

    | Mesure | Modèle endormi | Modèle chargé |
    |---|---|---|
    | Premier fragment | 6,2 s | 0,05 s |
    | Puissance GPU au repos (médiane sur 60 s) | 9,45 W | 9,56 W (≈ +0,1 W) |
    | VRAM | 3,9 Gio | 15,9 Gio (+12 Gio) |

  - Le maintien s'efface pendant les bancs (verrou GPU).
  - Retrait : `systemctl --user disable --now fygo-garder-chaud.timer` et `actif = false`. La sauvegarde de la configuration
    est `~/backups/fygo.toml-avant-garder-chaud-20261125`.
- **fygo-watch** : l'unité corrigée (attente DNS) est installée ; l'ancienne est dans `~/backups/units-avant-v021/`.
  Son minuteur était et **reste désactivé**. L'activer est une décision distincte du propriétaire.
- Test `garder_chaud` adapté à l'unité installée (c2bea91).

### Mission V0.21 interrompue de 23 h 50 à 0 h 52 (limite d'usage Claude), puis reprise et terminée — section historique

- **Fait :** section 1 complète (ci-dessus).
- **Chantiers A à E :** commencés dans les clones ~/experiments/fygo-v021-rc5, -chat et -outils (branches v021-*). Les trois
  sous-agents ont été arrêtés en cours de travail.
- **Bancs GPU :** des bancs lancés par les sous-agents peuvent encore tourner jusqu'à leur fin (verrou
  ~/experiments/.gpu-bench.lock). Leurs ports d'essai (8094, 8097, 8098) sont à contrôler et à arrêter.
- **Reprise :**
  1. Lire l'état des clones (`git log`, rapports partiels dans docs/V021-*) et vérifier que le jeu n° 11 est gelé
     (commit seul) **avant** de reprendre rc5.
  2. Contrôler et arrêter les ports d'essai.
  3. Relancer la suite complète sur main : après c2bea91, seul le test garder_chaud était en cause.
  4. Relancer release-check.
- La notification ntfy de fin de mission n'a pas été envoyée : la mission n'est pas terminée.

### Fin de mission V0.21 (26/11, vers 4 h) — candidate `v021-rc1`, NON fusionnée

- Rapport : `git show v021-rc1:NIGHT_REPORT_V021.md`. Branche `v021` (00b1e73) : 1 102 tests OK.
- **rc5 (jeu n° 11 gelé, SHA 7419eddd…)** : 37,5/40, 0 refus injustifié, 0 vide, 0 absence inventée, médiane 11,0 s, p95
  28,6 s. **8 critères remplis.** Recommandé pour le palier 5, sur accord explicite.
- **Documents et web dans le chat** : 32/32 et 11/11 scénarios réels en essai. Prêts, désactivés.
- **Outils de données** : 9/20 au mieux. Non recommandés.
- **Usage quotidien** sur la production actuelle : 27/32.
- Essais nettoyés (ports 8086, 8087, 8094, 8096, 8097 et 8098 libres). Clones : ~/experiments/fygo-v021-{rc5,chat,outils,integ}.

#### En attente du propriétaire (26/11)

1. Fusion de `v021-rc1` (palier 1).
2. Palier 5 avec rc5.
3. Documents et recherche web dans le chat, avec la configuration d'Open WebUI.
4. Minuteur fygo-watch.
5. Piste « arguments déterministes » pour les outils de données.

## Mission V0.22 (26/11, à partir de 10 h 43) — changements de PRODUCTION autorisés (section 1), dans l'ordre

Sauvegarde fygo-full-20261126-104310 vérifiée 14/14. Chaque composant se retire SEUL, sans toucher aux autres.

1. **Fusion `v021-rc1`** (palier 1) : 2b3161d, étiquette `prod-avant-v021`, 1 102 tests OK, routes 200, code chargé.
   - Retour : `git reset --hard prod-avant-v021`, puis redémarrage de fygo-ui et de fygo-chat-adapter.
2. **Palier 5, rc5** : `~/.config/systemd/user/fygo-chat-adapter.service.d/10-palier5-rc5.conf` (copie dans `deploy/dropins/`).
   - Essai réel : réponse juste avec renvois fygo-docs, 14 s.
   - Retour : `rm` de ce fichier, `daemon-reload`, `restart fygo-chat-adapter`. Le palier 4 revient.
3. **Documents joints** : `fygo-chat-adapter.service.d/20-documents.conf` et `fygo-chat.service.d/20-documents.conf`
   (`FYGO_CHAT_DOCS=1`). `scripts/openwebui.sh` ajoute alors l'extracteur externe (adaptateur, `PUT /process`), avec les
   types txt, md, csv, pdf et docx, 20 Mio et 5 fichiers.
   - Vérifié : PDF lu, `.exe` refusé (422), accès sans clé refusé (401). Variables présentes dans le conteneur.
   - Retour : `rm` des deux fichiers, `daemon-reload`, `restart fygo-chat-adapter fygo-chat`. Copie du script :
     `~/backups/openwebui.sh-avant-v022`.
4. **Recherche web** : `fygo-chat-adapter.service.d/30-web.conf` (`FYGO_CHAT_WEB=1`).
   - Vérifié : « /web … » fait une recherche avec sources datées (19,5 s). La même question sans « /web » reste locale.
   - Retour : `rm` du fichier, `daemon-reload`, `restart fygo-chat-adapter`.
5. **fygo-watch.timer activé** (chaque jour à 6 h 15, délai aléatoire de 10 min, attente DNS).
   - Passage mesuré : 25 s, 0 erreur, n'installe rien.
   - Retour : `systemctl --user disable --now fygo-watch.timer`.

### Fin de mission V0.22 (26/11, vers 17 h 30) — candidate `v022-rc1`, NON fusionnée

- Rapport : NIGHT_REPORT_V022.md. Guide d'usage : docs/DEMARRAGE-RAPIDE.md. Bilan dans l'onglet Efficacité :
  docs/V022-EFFICACITE.json.
- **En production** (section 1 ci-dessus) : rc5, documents joints, web sur demande, fygo-watch.
  - Jeu n° 12 : rc5 35/40, 0 vide, p95 25,4 s, 8 critères.
  - Usage quotidien : 31/32 en essai, 22/24 sur la production réelle.
- **Candidate `v022-rc1`** (1 150 tests OK) : correctifs de défauts **réels** de la production.
  - Missions : données collées perdues puis inventées par les agents.
  - 10 commandes qui écrivaient sur `--help` ou en consultation.
  - Erreur 500 sur deux dépôts dans la même seconde.
  - Renvois sans page ni section.
  - Lecture par lien physique.
  - Parcours documentaire : 19/20. Outils de données « mixte » : 97,8 %, désactivés.
- **Sécurité :** avec `[chat] identity = "off"`, tout compte Open WebUI est le propriétaire pour FYGO. Aujourd'hui, un seul
  compte et inscriptions fermées : **ne créer aucun second compte avant l'identité jwt (J5-b)**.
- **Mesures GPU :** les missions lancées depuis le chat tournent hors du verrou GPU. Avant une mesure, vérifier qu'aucune
  `fygo-mission-*` ne tourne.
- **Clones :** `~/experiments/fygo-v022-{valid,docs,outils2,missions,integ}`. Essai conservé : `~/experiments/essais/v022o`
  (outils). Un essai ancien (`v010`) occupe le port 8099 : il est à examiner.

#### En attente du propriétaire (26/11)

1. **Fusion de `v022-rc1`** (palier 1, recommandée rapidement : elle corrige des défauts réels).
2. Outils de données « mixte », après confirmation sur un jeu neuf.
3. XLSX et PPTX (`documents_office`) ; OCR (RapidOCR déjà présent, à développer).
4. J5 : architecture A, puis B (identité jwt).
5. Durcissement des unités systemd (proposition dans docs/V022-SECURITE.md).
6. Missions : outil git en lecture seule pour l'analyse de dépôt ; filtre de sortie qui refuse « fygo ».

## Mission V0.23 (26/11, à partir de 16 h 29) — changements de PRODUCTION autorisés (section 2)

Sauvegarde : fygo-full-20261126-162927, vérifiée 14/14.

1. **Fusion de `v022-rc1`** (palier 1). Commit 84f655f, étiquette `prod-avant-v022`.
   - Contrôles : 1 150 tests OK, fygo-ui et fygo-chat-adapter redémarrés, routes 200, code chargé ; rc5, documents et web
     toujours actifs.
   - Retour : `git reset --hard prod-avant-v022`, puis `restart fygo-ui fygo-chat-adapter`.
   - **Anomalies rejouées :** audit de la ligne de commande sur le code fusionné (`evals/audit_cli.py`, clone
     ~/experiments/fygo-v023-audit) : **369 commandes, 0 écriture** (10 avant les correctifs de la V0.22). Résultat :
     ~/experiments/fygo-v023-audit-res.json. La mission M04 (chiffres inventés) est rejouée par le chantier C.
2. **XLSX et PPTX** : `[chat] documents_office = true` (adaptateur), et drop-in `fygo-chat.service.d/25-office.conf`
   (`FYGO_CHAT_OFFICE=1` : `openwebui.sh` ajoute `xlsx,pptx` aux extensions d'Open WebUI).
   - Validé : extraction d'un tableur de 2 feuilles et d'une présentation de 2 diapositives. Réponse juste avec renvoi
     « diapo » en 2 s. Extensions présentes dans le conteneur.
   - Retour, indépendant pour chaque composant :
     - adaptateur : `documents_office = false`, puis `restart fygo-chat-adapter` ;
     - Open WebUI : `rm` du drop-in, `daemon-reload`, puis `restart fygo-chat`.
   - Copies : `~/backups/fygo.toml-avant-office-20261126` et `~/backups/openwebui.sh-avant-office-20261126`.

## Mission V0.23 / V0.24 (nuit du 26 au 27/11, 20 h 40 → 8 h 40)

**Reprise : commencer par `~/experiments/REGISTRE-CHANTIERS.md`.** Ce registre central indique, pour chaque chantier, la
branche, le commit, la dernière action, la prochaine action et les risques. Une copie est versionnée sur la branche
d'intégration `v023` (~/experiments/fygo-v023-integ).

- **Production :** main 8cb992e, inchangée depuis la section 2 de la V0.23.
- **Travaux interrompus le 26/11 vers 18 h :** commités en « travail interrompu » (0cd8eed, 0ef9d2a) ; rien de perdu.

## Fin de mission V0.23 / V0.24 (27/11, vers 5 h)

- **Production :** inchangée et saine (main, section 2 de la V0.23). Aucune fusion ni activation cette nuit.
- **Candidate :** `v023-rc1` (`~/experiments/fygo-v023-integ`, branche `v023`). Elle intègre A, B, C, D et E, tout désactivé
  par défaut. Rapport : `NIGHT_REPORT_V023_V024.md` ; bilan chiffré : `docs/V023-EFFICACITE.json`. Matrice, feuille de route
  V1.0, dossier de sécurité et registre sont sur la branche.
- **Résultats clés :**

  | Chantier | Résultat | Verdict |
  |---|---|---|
  | Assistant, jeu 13 | 20b 88,3 % ; qwen3.6 96,3 % mais lent ; 120b 85 % | objectifs non tenus |
  | Outils de données | 91,4 % sur 65 scénarios | non activables |
  | Missions | 27/30 ; 6/6 pannes récupérées | — |
  | Identité | 70/70 contrôles ; 11/11 usurpations refusées | — |
  | Parcours quotidiens sur la candidate | 31/32 après relecture, comme la V0.22 | aucune régression |
  | Livrables | 20/20 cas, modèle simulé | — |
  | Restauration réelle | 8/8 tables | — |

- **En attente du propriétaire :** les 10 décisions du § « Décisions » du rapport, dont la fusion de la candidate,
  l'identité, les livrables, l'OCR, les outils et la campagne J6.


## Mission du 27/11 — fusion de la V0.23 et activation de l'OCR (accord du propriétaire)

Sauvegarde : `fygo-full-20261127-080440`, vérifiée 14/14. Aucun sous-agent, aucun banc massif.

1. **Fusion de `v023-rc1`** (palier 1) : commit **7791a6b**, sans conflit ; étiquette de retour **`prod-avant-v023`**.
   - Avant : suite complète hors bac à sable 1 241 OK, 1 ignoré (`test_chat_experimental`… « pas de terme distinctif dans
     la base de test », sans lien) ; les 5 autres ignorés du bac à sable (bwrap, convertisseurs) s'exécutent hors bac à sable.
   - Après : fygo-ui et fygo-chat-adapter redémarrés ; 5 services, 7 minuteurs ; 9 routes 200 ; `code_non_charge` vide ;
     base intègre, 6 bases de connaissances intactes ; chat réel juste (port 8090, renvoi, 7,1 s) ; **release-check 11/11**.
   - Retour : `git reset --hard prod-avant-v023`, puis `systemctl --user restart fygo-ui fygo-chat-adapter`.
2. **OCR activé** (`[chat] documents_ocr = true`, adaptateur seulement) : PDF numérisés joints au chat.
   - Essai de bout en bout, VRAI modèle (rc5 + gpt-oss-20b), Open WebUI d'essai → extracteur d'essai sur 7791a6b :
     **7/7 après relecture** (contrôle automatique 6/7 : abstention juste de C7 non reconnue par le motif), 1 à 3 s,
     page citée à chaque réponse. Brut : `evals/v023_ocr_e2e/`.
   - Vérifié en production sur `PUT /process` : tableau numérisé extrait ligne à ligne, confiance 0,99.
   - Limites : images (PNG, JPG) non acceptées par Open WebUI de production (extensions non ajoutées, hors demande) ;
     environ 1 Gio de mémoire par extraction, dans un processus isolé ; deux PDF au texte OCR identique partagent un lien
     d'extrait (constaté sur O3/O5).
   - Retour : `documents_ocr = false` (ou `cp ~/backups/fygo.toml-avant-ocr-20261127 fygo.toml`), puis
     `systemctl --user restart fygo-chat-adapter`.
3. **Livrables téléchargeables : NON activés.** Constat par lecture du code avant tout essai réel :
   les tableaux ne peuvent venir que des outils de données (`_data_on`), maintenus désactivés ; et le parcours rc5
   (`chat/experimental.py`) ne transmet pas les résultats d'outils à `produire_fichier` (seul `chat/assistant.py` le fait,
   parcours de l'essai simulé de la nuit). Activés, ils offriraient un outil incapable de produire un tableau.
   Options pour le propriétaire : voir NEXT_STEPS.
4. Inchangés : outils de données et identité désactivés ; routage des modèles intact.
5. **Erreurs expérimentales** et protocole pour les éviter : `docs/PROTOCOLE-EXPERIMENTAL.md`.


## Mission du 27/11 (suite) — fichiers téléchargeables depuis le chat (option B, accord du propriétaire)

- **Fait :** `chat/livrables_chat.py`, parcours `special()` de l'adaptateur (emprunté par toutes les requêtes du chat).
  Le modèle rédige un contenu JSON ; FYGO valide les nombres contre les sources, compile les calculs (grammaire fermée),
  fabrique le fichier (générateur isolé existant), le relit et remet un lien signé. Indépendant des outils de données.
- **Validation réelle** (Open WebUI d'essai → gpt-oss-20b → téléchargement → relecture indépendante), 5 passages :
  6/7, 6/7, 6/7, 7/7, puis **7/7 sur le code final** ; 35/35 réponses de gpt-oss-20b. Échecs corrigés un par un
  (binaire PPTX, colonnes de l'exemple recopiées, refus RAG sur « 1 » et « 3 »). Détail : docs/V025-LIVRABLES-CHAT.md.
- **En production :** fusion 58592be puis correctif cbb7550 (ligne « Total » parasite vue au premier essai en production) ;
  `livrables = true`, `livrables_formats = ["csv", "xlsx", "docx", "pptx", "pdf"]`. Sauvegarde fygo-full-20261127-103603
  vérifiée 14/14.
- **Retour :** retirer un format de la liste (ou `livrables = false`) + `restart fygo-chat-adapter` ; code :
  `git reset --hard prod-avant-v025` + `restart fygo-ui fygo-chat-adapter`.
- **Inchangés :** outils de données, identité par compte, routage des modèles.
- **À vérifier par le propriétaire :** le clic sur le lien dans Open WebUI (navigateur), l'ouverture dans un vrai tableur.

## Étude du 27/11 — boîte d'instructions asynchrone (rien installé ni activé)

docs/V026-BOITE-INSTRUCTIONS.md : hooks natifs de Claude Code 2.1.332 (SessionStart, PostToolBatch, Stop, StopFailure,
FileChanged + asyncRewake) + journal local en ajout seul + commande de dépôt ; prototype
`~/experiments/v026-boite/boite.py`, essais T1–T10 réussis (concurrence, coupure, hooks simulés, double exécution,
compaction, quota simulé). Non essayé en session réelle : FileChanged/asyncRewake (exige l'ajout des hooks, accord du
propriétaire). Effort : 1,5 à 2 jours (2 à 3 avec une page locale).

## Boîte d'instructions mise en service (27/11, accord du propriétaire)

`~/.local/bin/fygo-boite` et 6 hooks dans `~/.claude/settings.json` (ntfy conservé ; sauvegarde
`~/backups/claude-settings.json-avant-boite-20261127`). Réels : injection pendant le travail (`PostToolBatch`),
présentation en fin de tour (`Stop`), double acceptation refusée, ntfy sans contenu. Restent V2–V5 (docs/V026 § 12).
Interrupteur : `fygo-boite off` ; retrait : `fygo-boite retirer-hooks`.

## Mission V0.27 du 27/11 (12 h 30) — audit de convergence vers la V1.0 (aucune modification de production)

- **Livrable :** `docs/V027-CONVERGENCE-V1.0.md` : état réel relevé en lecture seule, matrice actualisée, blocages B1–B7,
  feuille de route alpha → beta → RC1 → V1.0 (jalons J1–J6), critères C1–C9, décisions D1–D5, mission V0.28 recommandée.
- **Production :** main inchangée hors documentation ; 5 services actifs ; santé VERTE. Rien d'activé, aucun banc, aucun
  sous-agent.
- **Constat principal :** les fonctions sont actives mais **non utilisées** (aucune mission réelle depuis le 19/11 ; les
  31 réponses de la semaine sont surtout des essais) ; le chemin critique est l'usage réel (J6), puis J1 (88,3 %).
- **En attente du propriétaire :** D1 second compte ; D2 règle J1 avec mode approfondi ; D3 outils de données ;
  D4 graphiques ; D5 usage d'essai dès maintenant.
- **Quota Claude :** 75 % au 27/11 12 h 27, réinitialisation mardi 1/12 17 h ; aucune mission lancée automatiquement.

## Décisions V1.0 du 27/11 (après l'audit V0.27) — rien développé ni activé

- D1 à D5 **validés** par le propriétaire : identité dans la V1.0, deux modes mesurés séparément, dernière tentative pour
  les outils de données, graphiques Excel / PowerPoint et documents structurés, usage exploratoire. ADR-079.
- Feuille de route révisée : `docs/V027-CONVERGENCE-V1.0.md` § 8 bis (7 à 8 missions, V1.0 au plus tôt le 27/12).
- **V0.28 préparée, non lancée** : `docs/V028-MISSION-ALPHA.md` (critères A1–A7 fixés d'avance, réutilisation du bandeau
  `FYGO_CHAT_NAV` et de `/portail`, `/signaler`, guide, recette U1–U12). Lancement sur instruction du propriétaire.

## Mission M1 du 27/11 — audit de la dette technique (lecture seule, rien modifié)

- **Rapport :** `docs/M1-AUDIT-DETTE-TECHNIQUE.md`. Il contient 12 recommandations hiérarchisées, avec fichier, lignes,
  preuves, criticité et effort.
- **Critique :** M1-R1. La production (`FYGO_CHAT_EXPERIMENTAL=1`) passe par `AssistantExp.answer`
  (`chat/experimental.py:761`), alors que 11 fichiers de tests exercent le parcours de base (`chat/assistant.py`). C'est la
  cause commune de E1 et E6.
- **Élevées :**
  - M1-R2 : 10 variables de production hors dépôt, dans l'unité systemd ;
  - M1-R3 : `evals/fiab2_score.py:38` lit la base de production par défaut (cause de E2) ;
  - M1-R4 : le test de l'indice de base (`tests/test_chat_experimental.py:87-97`) s'ignore ou n'affirme rien.
- **Moyennes :**
  - M1-R5 : sauvegarde quotidienne partielle, fichiers en 0644, WAL orphelins ;
  - M1-R6 : `fygo-boite` et `claude-ntfy` non versionnés ;
  - M1-R7 : la tête de HANDOVER annonce encore le 21/11 (V0.12) ; l'état courant est en fin de fichier.
- **Mission corrective M1-C** (M1-R1 à M1-R4 et M1-R7, environ 1,5 jour) : validée dans son principe le 27/11, **non lancée**, à
  placer avant les mesures de la beta. M1-R5 et M1-R6 : au plus tard avant la validation RC1.
- **Nomenclature du propriétaire :** M1 dette (fait), M1-C correction, M2 performances et ressources (à transmettre),
  M3 FYGO pour son propre développement, M4 veille, M5 portabilité, M6 expérience utilisateur, M7 résilience des
  développements, M8 documentation. Une mission corrective issue d'un audit prend le suffixe **-C**. Exigences de M1-C :
  `docs/M1-AUDIT-DETTE-TECHNIQUE.md`, dernière section.

## Mission M2 du 27/11 — audit des performances et des ressources (lecture seule, rien modifié)

- **Rapport :** `docs/M2-AUDIT-PERFORMANCES-RESSOURCES.md`. Repos : CPU 0,8 %, VRAM 13,4 Gio (20b maintenu chaud), GPU 15 W,
  minuteurs négligeables, portail en millisecondes.
- **Démontrés :**
  - M2-R1 : la veille réindexe environ 390 documents par jour, dont 663 sur 846 inchangés sur le fond (date de dernière vue
    dans le texte indexé, `fygo/intel/kb.py:45-46`) ; 6 312 extraits réembarqués en 6 jours ; 93 % de la croissance des
    évènements ;
  - M2-R2 : `/api/dashboard` coûte 0,7 s, sans cache, et la page l'interroge toutes les 15 s, même cachée ;
  - M2-R3 : processus résiduel PID 429947 (`chat.adapter --help` lancé par l'audit V0.22, espace réseau privé, base supprimée)
    depuis le 26/11 à 11 h 06 → **`kill` à faire avec l'accord du propriétaire**, plus un correctif du harnais
    `evals/audit_cli.py`.
- **Planification :** M2-R2 dans V0.28 ; M2-R4 (latence à froid et à chaud du mode approfondi) dans le protocole du jeu 14 ;
  M2-R1, M2-R3 et M2-R5 avant RC1 ; M2-R6 à M2-R8 après la V1.0. Pas de M2-C proposée (effort inférieur à 1 j).

## Suite de M2 (27/11, accord du propriétaire)

- **M2-R3 fait :** processus résiduel 429947 vérifié (ancien audit V0.22, aucune unité FYGO, aucun enfant), arrêté par
  SIGTERM ; services intacts (mêmes PID), santé VERTE.
- Répartition validée, pas de M2-C ; orientations (empreinte sémantique pour la veille, cache maîtrisé et pause du tableau
  de bord, rotation préservant les points de restauration, froid et chaud distingués) : `docs/V027-CONVERGENCE-V1.0.md` § 8 ter.
- **Convention :** anomalies référencées par leur mission (M1-Rn, M2-Rn) ; recette utilisateur U1–U12.
- Aucune mission lancée ; ordre : V0.28 → M1-C → mesures beta → RC1.

## Mission M3 du 27/11 — délégation aux LLM locaux (étude de faisabilité, rien installé ni activé)

- **Rapport :** `docs/M3-DELEGATION-LLM-LOCAUX.md`.
- **Existant :**
  - `fygo ask` fonctionne hors bac à sable ;
  - le serveur MCP `fygo mcp` (12 outils) n'est **pas** branché à Claude Code. Il expose aussi des outils d'écriture et
    d'exécution, qui seraient à exclure ;
  - la vérification des citations (`fygo_kb_ask`), l'évènement `llm` (jetons locaux) et le verrou GPU sont réutilisables.
- **Constat clé :** un appel d'outil de Claude relit environ 233 000 jetons de contexte en cache. La délégation n'est
  rentable que pour éviter d'introduire de gros contenus : journaux, fichiers volumineux, documentation.
- **Proposition :**
  - étape 0, essai manuel, puis étape 1, `fygo delegate` (schémas, validateurs déterministes, verrou partagé, évènement
    `delegation`), en **V1.1** ;
  - étape 2, MCP restreint en lecture, en V1.2, **sur accord**.
  - Mesure : jetons distants par catégorie, lus dans la transcription ; jetons locaux lus dans l'évènement ; tâches
    appariées gelées ; seuil de 30 % d'économie et 0 élément faux accepté.
- Inscrit dans la feuille de route après la V1.0 (`docs/V1.0-FEUILLE-DE-ROUTE.md`) ; aucun retard pour la V1.0.

## Mission M4 du 27/11 — exploitation de la veille (lecture seule, rien modifié)

- **Rapport :** `docs/M4-EXPLOITATION-VEILLE-TECHNOLOGIQUE.md`.
- **Bilan :**
  - collecte fiable (101 sources, 1 seule en échec ; 64 à 170 éléments par jour) et coût faible (175 appels locaux sur
    7 jours, 0 distant) ;
  - mais **aucune qualification ni décision** : 1 941 éléments sur 1 941 « nouveau », 0 recommandation acceptée ou
    rejetée ;
  - 36 recommandations sur 43 sont du bruit (dépôts à étudier, variantes, dont une « abliterated ») ;
  - seule décision tracée : b12430 sans gain ; aucune intégration issue de la veille.
- **Anomalies :**
  - M4-R1 : pas d'étape de décision ;
  - M4-R2 : bruit ;
  - M4-R3 : notation par mots-clés ;
  - M4-R4 : = M2-R1 ;
  - **M4-R5 : aucun suivi des avis de sécurité des composants**. Open WebUI 0.13.4 et 0.13.5 ajoutent des capacités à
    risque, non signalées ;
  - M4-R6 : `veille-ia` sans marquage des consignes suspectes ;
  - M4-R7 : résumés d'éléments non retenus.
- **Opportunités classées (8 documentées) :**
  1. avis de sécurité ;
  2. llama.cpp v1.1.0 / b12805 ;
  3. MTP pour qwen3.6 ;
  4. Open WebUI 0.13.5 ;
  5. ONNX Runtime pour l'OCR ;
  6. docling et trafilatura ;
  7. qualification par les modèles locaux ;
  8. Lemonade et ROCm (M5).
- **V1.0 :** seulement M4-R4 et le contrôle manuel des avis de sécurité à RC1. Le reste en V1.1 et V1.2.
- **Aucune mission lancée** (ni M4-C, ni M5, ni V0.28) : attente des instructions du propriétaire.

## Mission M5 du 27/11 — portabilité matérielle et logicielle (lecture seule, rien modifié)

- **Rapport :** `docs/M5-PORTABILITE-MATERIELLE-LOGICIELLE.md`, avec la légende V / D / T / I (vérifié, documenté,
  théorique, inconnu).
- **Points forts :**
  - le cœur n'utilise que la bibliothèque standard de Python ;
  - l'inférence passe par `[endpoints]` et l'API OpenAI (un second moteur s'ajoute par configuration) ;
  - le choix du matériel est fait sur mesure (`fygo autotune` : CPU, Vulkan, ROCm) ;
  - ROCm a été **mesuré** par conteneur sans privilège.
- **Obstacles :**
  - M5-R1 : sondes propres à AMD ;
  - **M5-R2 : installateur obsolète** (6 unités sur 23 ; drop-ins de `fygo-chat` non versionnés) ;
  - M5-R3 : environnements Python non verrouillés, SearXNG en `:latest` ;
  - M5-R4 : `intel.db` et `surveillance.db` copiés par `tar` en mode WAL ;
  - M5-R5 : réglages de la machine mêlés à la configuration ;
  - M5-R6 : bwrap et `pasta` ;
  - M5-R7 : cycle de vie propre à llama.cpp ;
  - M5-R9 : un seul GPU.
- **Pas de nouvelle couche d'abstraction :** écrire seulement le contrat du cycle de vie du moteur (V1.2).
- **V1.0 :** M5-R2 à M5-R4 avant RC1, car ils conditionnent la restauration de la machine actuelle. Le reste en V1.1, V1.2
  et ultérieur.
- **Errata (M5-R8)**, appliqués dans les rapports :
  - M4 : ROCm n'est pas bloqué ;
  - M1-R2 : les drop-ins de l'adaptateur sont versionnés, mais il n'existe pas de contrôle de dérive ;
  - M2-R8 : clos, déjà mesuré à 9,5 W.
- « RTX Spark » : aucune donnée, produit à identifier.
- **Aucune mission lancée** (ni M5-C, M6, M1-C, ni V0.28) : attente des instructions du propriétaire.

## Mission M6 du 27/11 — expérience utilisateur (lecture seule, rien modifié)

- **Rapport :** `docs/M6-EXPERIENCE-UTILISATEUR.md`. Constats marqués O (observé), P (production lue), C (code), H (hypothèse).
  Aucune session Open WebUI ouverte ; observations visuelles = captures V0.24.
- **Principaux obstacles :**
  - M6-R1 : 19 entrées techniques dans le sélecteur de modèles ;
  - M6-R2 : suggestions d'accueil de développeur ;
  - M6-R3 : accueil du portail = supervision ;
  - M6-R4 : refus des livrables en jargon (« JSON du modèle invalide », noms de classes Python) ;
  - **M6-R5 : smartphone impossible**, tous les services sur 127.0.0.1 (accès réseau = décision de sécurité du propriétaire) ;
  - **M6-R6 : portail sans authentification** (`[ui] auth` absent) → critère explicite de J5.
- **Points forts :** réponses avec fichier et sur document joint transparentes ; abstention claire ; « oui » exigé pour une mission.
- **Répartition :** V1.0 = compléments V0.28 (§ 7 de `docs/V028-MISSION-ALPHA.md`) + M6-R6 à J5 ; le reste en V1.1.
- OCuLink NVIDIA : possibilité notée dans la feuille de route, sans achat ni développement.
- **Aucune mission lancée** (ni M6-C, M7, M1-C, ni V0.28) : attente des instructions du propriétaire.

## Mission M7 du 27/11 — résilience des développements (lecture seule, rien modifié)

- **Rapport :** `docs/M7-RESILIENCE-DEVELOPPEMENTS.md`. La production ne dépend d'aucun fournisseur d'IA. Le développement
  dépend de Claude Code par les crochets et la mémoire, non versionnés.
- **Principaux constats :**
  - **M7-R7 : aucune copie hors machine** (dépôt et sauvegardes sur la même partition) → décision du propriétaire ;
  - **M7-R1 :** ce fichier fait 1 421 lignes, et sa tête (lignes 1 à 536) est périmée (« 0.5.0 », « V0.13 non commencée ») ;
    lire les **dernières** sections ;
  - **M7-R2 :** `ROLLBACK`, `INSTALLATIONS` et six autres documents de traçabilité ne sont plus tenus depuis le 17-19/11 ;
  - **M7-R6 :** la production est servie depuis l'arbre de développement ;
  - **M7-R8 :** le bail de 10 min de la boîte empêche la double acceptation, pas la double exécution ;
  - **M7-R4 :** `AGENTS.md` est obsolète.
- **Proposé :** `ETAT.md` court réécrit à chaque mission, archives sans suppression, `AGENTS.md` neutre, procédure de
  reprise en 7 étapes (§ 8 du rapport).
- **Aucune mission lancée** (ni M7-C, M8, M1-C, ni V0.28) : attente des instructions du propriétaire.

## Mission M8 du 27/11 — documentation professionnelle ; fin de la phase d'audits M1–M8 (lecture seule)

- **Rapports :** `docs/M8-DOCUMENTATION-PROFESSIONNELLE.md` et **`docs/SYNTHESE-AUDITS-M1-M8.md`**, registre unique des
  corrections en lots L0 à L9, qui remplace le § 8 ter de V027.
- **Constats M8 :**
  - **M8-R1 :** fygo-docs sert des documents périmés, et 3 fichiers sont en retard dans l'index ;
  - **M8-R2 :** fygo-docs n'est pas filtrée par rôle, à régler pour J5 ;
  - **M8-R3 :** `DEMARRAGE-RAPIDE` contredit la production (OCR, Office, fichiers téléchargeables) ;
  - M8-R4 : 5 feuilles de route et 3 documents « à lire en premier », dont `REGISTRE-CHANTIERS`, périmé ;
  - M8-R5 : aucun statut de document ;
  - **M8-R6 :** l'architecture n'est pas à jour ;
  - **M8-R7 :** des procédures n'ont jamais été exécutées ;
  - M8-R8 : licences incomplètes ;
  - M8-R9 : aucune classification publique, interne ou sensible.
- **Blocages V1.0 :** L1 (V0.28), L2 (M1-C), L3 (bêta), L4 (J5), L5 (exploitation et restauration), L6 en partie
  (ROLLBACK, INSTALLATIONS, ADMINISTRATION).
- **Proposé :** le socle L0 en ouverture de V0.28, et une mission « préparation RC1 » en parallèle de la bêta.
- **Calendrier :** V1.0 pas avant la seconde quinzaine de janvier 2027 (estimation, sans garantie).
- **Orientations post-M7 :** enregistrées (ADR-080), non mises en œuvre.
- **Aucune mission lancée** (ni M8-C, M1-C, ni V0.28) : attente des décisions du propriétaire (§ 6 de la synthèse).

## Clôture des audits et préparation de L0 (27/11, rien lancé)

- **Décisions du propriétaire D1 à D7** enregistrées (ADR-081) ; registre consolidé mis à jour
  (`docs/SYNTHESE-AUDITS-M1-M8.md`, § 6 et lots L0, L1, L4, L7, L8). Pas de mission M9.
- **Mission L0 préparée :** `docs/L0-MISSION-SOCLE-REPRISE.md`.
  - 11 critères fixés d'avance : `ETAT.md` ≤ 150 lignes, `AGENTS.md` neutre, directives de `CLAUDE.md` intactes,
    historique intégral, contexte initial réduit d'au moins 75 % (environ 141 Ko → 35 Ko au plus), 0 lien cassé, outils
    versionnés sans secret, procédure de reprise, production intacte ;
  - environ 60 à 80 appels.
- **Contraintes relevées :**
  - `release-check` exige `HANDOVER.md` (modifié depuis moins de 24 h), `ROADMAP`, `SECURITY`, `INSTALLATIONS`… : ces
    fichiers restent en place ;
  - fygo-docs indexe `ROADMAP`, `SECURITY` et `INSTALLATIONS` : non touchés en L0 (lot L6) ;
  - le canal ntfy est en clair dans `claude-ntfy` : il doit sortir du script avant tout versionnement.
- **Rien n'est lancé** (ni L0, ni V0.28, ni M1-C) : attente de l'instruction du propriétaire.
