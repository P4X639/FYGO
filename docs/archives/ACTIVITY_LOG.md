<!-- statut: historique ; remplacé par Git et docs/CHANGELOG.md (D3) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# ACTIVITY_LOG — journal chronologique

Heures locales approximatives, 2026-11-15. Le détail des commandes est dans COMMANDS.log.
Marques : [T] testé en réel · [S] simulé (tests unitaires seulement) · [E] envisagé.

## Session 1
- 17:30 Shell bloqué par le bac à sable (D-001). Inventaire par lecture de /proc et /sys,
  recherche web, quatre documents.

## Session 2 — dans le bac à sable
- 17:40 D-001 levé par l'administrateur. [T] Bash, Git, réseau.
- 17:41 [T] Téléchargement de llama.cpp b12418 (Vulkan) ; choix et téléchargement de trois modèles.
- 17:48 Noyau `fygo/` écrit ; [S] 24 tests.
- 17:50 [T] Question, mémoire, évaluation, mission n°1 sur CPU.
- 17:52 [T] Benchmarks CPU.
- 17:56 [T] Veille, expérience Evolution `discovery-score` (arrêtée à l'accord humain), interface (API), sauvegarde.
- 18:00 Suite `hard` ; [T] évaluation des deux modèles sur CPU.
- 18:17 [T] Restauration d'essai.
- 18:25 Cause des réponses vides trouvée (raisonnement tronqué) ; corrigé.
- 18:36 `autotune`, profil `auto` ; [T] branche CPU, [S] branche GPU.

## Session 2 — autonomie renforcée V1.1 (commandes hors bac à sable autorisées)
- 18:50 [T] Vérification : groupe `render`, `/dev/dri`, `Vulkan0` 113 906 Mio, Podman 5.7.0.
- 18:52 [T] `autotune` CPU + Vulkan. Défaut de mesure trouvé (délégation au GPU avec
  `-ngl 0`) et corrigé (`-dev none`).
- 18:55 [T] Vulkan à 16 384 jetons de contexte, balayage des threads.
- 18:57 [T] Services utilisateur `fygo-llm` et `fygo-ui` installés et actifs (127.0.0.1 seulement).
- 18:58 [T] `doctor` : tout au vert hors bac à sable.
- 19:00 Marge mémoire VRAM à la place d'un nombre maximal de modèles ; [T] évaluation
  des deux modèles sur GPU via le service.
- 19:05 [T] Isolation bwrap du code des agents : pas de réseau, système en lecture seule,
  dossier personnel invisible.
- 19:07 [T] Mission n°2 : verdict KO du relecteur indépendant faute de preuves → défaut
  de conception corrigé ; [T] mission n°3 réussie.
- 19:10 [T] Podman rootless : conteneur Alpine sans réseau.
- 19:15 [T] ROCm 10.0 par conteneur (image communautaire, sans réseau, modèles en lecture
  seule) : fonctionne ; mesuré ; pas de gain sur Vulkan.
- 19:25 Téléchargement de gpt-oss-120b et Qwen3.8-27B lancé.
- 19:40 [T] Suite agentique, premier passage : 5 échecs dus au banc (`python -I`) → corrigé, relancé.
- 19:45 [S] Passerelle compatible OpenAI écrite et testée unitairement.
- 19:50 Interruption (quota) ; état consigné dans HANDOVER.md ; la tâche de fond a continué.
- reprise [T] `autotune` sur 4 modèles ; suite agentique sur 4 modèles (10/10 pour gpt-oss-120b).
- reprise [T] Constat mémoire : RAM système saturée à 4 modèles, swap entamé → plafond de 3.
- reprise Qwen3.8-27B supprimé (11 t/s, pas meilleur). Boucle d'agent durcie (ADR-023).
- reprise [T] Services redémarrés ; passerelle exercée en réel (routage, refus sans clé) ;
  seconde passe agentique (Qwen3.6 : 8 → 9 sur 10).
- reprise Documentation de reprise réécrite ; version 0.3.0.

## Soirée du 15 novembre 2026 (session 3, autonomie V1.1)

Heures : celles des commits (une première version de ce journal portait des heures estimées, fausses).
Légende : [T] testé en réel · [S] couvert par tests unitaires seulement.

- 22:47 Plan de nuit écrit (`docs/NIGHT_PLAN.md`).
- 22:53 [T] Suite agentique portée à 23 tâches ; chaque corrigé prouvé (`build_agentic.py --verify`). `--repeat`, `--split`, `--only`.
- 22:55 [S] Missions : routage par difficulté, reprise par le modèle le plus fort après KO.
- 22:56 [T] Serveur MCP stdio : échange réel `initialize` + `tools/call`.
- 22:58 [T] SearXNG 2026.11.15 en conteneur sans privilège, 127.0.0.1:8888 ; `web_search` et lecture d'un résultat exercés en réel ; service `fygo-search` installé ; `doctor` vert.
- 22:59 [T] Défaut trouvé : contexte partagé entre emplacements llama-server → débordements. `parallel = 1` ; vérifié dans le journal du service (`n_slots = 1`). Passes d'évaluation en cours annulées et relancées.
- 23:01 [T] Interface enrichie (détail de mission, plan de calcul, constats, évaluations). Rendue par Firefox sans affichage (structure) et script rejoué dans gjs sur les vraies réponses de l'API (tous les tableaux remplis). Pas encore vue par un humain.
- 23:03 [T] Mission n°4 (lancée par le propriétaire à 22:49) en échec : dépassement de contexte après lecture d'un CSV entier. Corrigé (ADR-029, ADR-030) ; mission relancée à l'identique, puis évaluations de nuit, dans l'unité détachée `fygo-night`.
- 23:06 [T] Evolution : `evolve sync` ; candidat périmé refusé ; `discovery-score` resynchronisée et remesurée « eligible » (40 tests contre 39). **Non promue** (accord du propriétaire requis).
- 23:08 [T] Mission n°5 (relance de la n°4) en échec : écriture d'un long fichier coupée par la limite de 2 048 jetons. Cause réelle des « appels mal formés » (ADR-031). Corrigé ; passes d'évaluation annulées et relancées une troisième fois, car leurs résultats auraient été faussés.
- 23:20 [T] Mission n°6 (même objectif, après correctifs) : réussie en 512 s, relue OK ; livrable rejoué à la main (k = 4, silhouette 0,50). Relecteur rendu indépendant de tous les modèles développeurs [S].
- 23:35 [T] Passerelle : diffusion progressive réelle, vérifiée avec curl (98 fragments, modèle choisi par le routeur).
- 23:17 → 01:55 [T] Passes agentiques 23 tâches × 2 : gpt-oss-20b 41/46 (fin 00:08), Qwen3.6 43/46 (01:02), gpt-oss-120b 42/46 (01:55). Écarts dans le bruit.
- 03:15 Résultats consignés (BENCHMARKS, HANDOVER, NEXT_STEPS) ; sauvegarde ; fin de session 3.
- 03:15 [T] Après la nuit : swap plein, 7,9 Gio de RAM libre (`doctor` KO). `models_max = 2` (ADR-032) ; service relancé, `doctor` vert, 23 Gio disponibles.

## 2026-11-16 — session 4 (directive permanente V1.2)

- 07:14 Directive V1.2 reçue et inscrite dans CLAUDE.md : autonomie continue, recherche web publique autorisée (sans donnée personnelle, confidentielle ou sensible), dashboard architectural en dernière phase.
- 07:15 [T] Filtre des données sortantes sur `web_search` / `web_fetch` (ADR-033), termes réservés configurables ; 43 tests verts.
- 07:18 [T] Mission n°7 (recherche web puis développement) : réussie en 2 min. `web_search` ×4 et `web_fetch` ×3 réels ; filtre des données sortantes sans faux refus ; relecteur (gpt-oss-20b) distinct du développeur (Qwen3.6). Limites vues : le relecteur n'a ouvert aucun fichier ; une page (Reddit) rendue vide ; une option douteuse (`--fa`) non relevée. Relecteur désormais tenu d'ouvrir un livrable [S].
- 07:23 [T] Suite agentique longue : 7 tâches, corrigés prouvés, états initiaux en échec (ADR-034).
- 07:31 [T] Essai réel c4 avec gpt-oss-20b : réussi, 452 s, 20 appels d'outils.
- 07:32 Passe longue lancée détachée (`fygo-eval-long`) : 3 modèles × 7 tâches × 2 essais.
- 07:33 [T] Serveur MCP vérifié avec le client officiel (SDK `mcp` 2.3.0) : initialisation, liste des 7 outils, 4 appels dont une erreur attendue (`scripts/mcp-client-check.py`).
- 07:34 [T] trafilatura intégré comme extracteur facultatif de `web_fetch`, isolé sans réseau (ADR-035) ; 44 tests verts.
- 07:36 [T] Ingestion de documents (`fygo ingest`) : conversion isolée (PDF par pypdf, bureautique par MarkItDown), découpage, citations dans `memory_search` (ADR-036) ; 46 tests verts ; essais réels PDF, XLSX, PPTX.
- 07:39 [T] Veille planifiée (`fygo watch`) et sauvegarde quotidienne avec rotation, minuteries systemd utilisateur installées (ADR-037). Première veille réelle : 20 dépôts et 16 modèles notés ; llama.cpp en est à b12430 (b12418 installé, 12 constructions d'écart, rien d'urgent). Défaut corrigé aussitôt : l'API « dernière version » ignorait les préversions et annonçait une étiquette v1.0.0 sans rapport avec les constructions suivies. 47 tests verts.
- 07:44 [T] Missions sur dépôt Git (`--repo`) : clone local, `fs_grep`, `tests_run`, tests avant relecture, correctif final (ADR-038). 48 tests verts ; essai réel sous bwrap sans modèle : écriture dans `.git` refusée (lecture seule), tests 1 → 0, correctif applicable à l'origine. [S] pour la boucle avec modèle.
- 07:45 [S] Reprise d'une mission interrompue ou en échec (`fygo mission --resume N`) : même plan, étapes terminées conservées ; `fygo report` signale les missions restées « running ». 49 tests verts ; pas encore exercée sur une vraie interruption.
- 07:45 llama.cpp b12430 (Vulkan) téléchargé dans `~/upstream/llama.cpp-b12430-vulkan` pour mesure à l'écart (sha256 eca761a8…8147) ; service inchangé.
- 07:50 [S] `fygo evolve develop NOM` : une mission sur dépôt développe l'expérience, commit seulement si les tests réussissent ; tests des candidats désormais isolés (ADR-039). [T] La suite complète du projet passe sous bwrap sans réseau (49 tests, 26 s). 50 tests verts.
- 07:51 [T] Passerelle : jetons et débit comptés en diffusion progressive (fragment d'usage relayé seulement si le client le demande) ; vérifié en réel (274 jetons, 72 t/s).
- 08:13 [T] Docling évalué face à pypdf et intégré en option (`fygo ingest --quality`, ADR-040) ; essai réel isolé et hors ligne : 15 pages, 52 morceaux, 27 s.
- 07:32 → 11:36 [T] Passe de la suite longue (7 tâches × 2) : gpt-oss-20b 5/14 (fin 08:59), Qwen3.6 5/14 (10:21), gpt-oss-120b 3/14 (11:36). Suite non saturée, modèles non départagés, aucun avantage du 120B (BENCHMARKS.md).
- 11:38 [S] Défaut révélé par la passe et corrigé : un appel d'outil coupé faisait tomber la tâche ; le modèle reçoit maintenant la consigne d'écrire en morceaux (`fs_write` avec `append`). 51 tests verts ; vérification réelle ciblée lancée (`fygo-eval-fix`).
- 11:53 [T] Vérification ciblée (Qwen3.6, c1/c3/c5) : 0/3, et aucun appel coupé — la vraie cause est ailleurs : réflexion qui épuise la limite de génération sans agir.
- 11:54 [T] Budget de réflexion de 3 072 jetons côté serveur, relance de l'agent sur réponse vide (ADR-041) ; `fygo-llm` redémarré.
- 12:23 [T] Revérification (Qwen3.6, c3 et c5) : plus de réponse tronquée, fichiers écrits et testés (23 et 33 appels d'outils), échecs restants sur le fond. Outil `fs_edit` et garde-fou « correctif à la place du code » ajoutés [S].
- 12:24 Première mission réelle sur dépôt Git lancée (`~/experiments/demo-stock`).
- 12:35 [T] Mission n°9, première mission réelle sur dépôt Git (évolution « réservations » du projet d'essai) : terminée en 11 min 28 s, statut « done », 43 tests du projet verts, correctif de 513 lignes applicable à l'origine, dépôt d'origine intact. Relecteur (gpt-oss-20b) distinct du développeur (Qwen3.6) et qui a ouvert 4 fichiers. **Jugé par la vérification cachée de la tâche c2 : échec sur une exigence** (la commande `liste` affiche deux champs au lieu de trois) ; le dépôt et la persistance passent. Ni les tests écrits par l'agent ni le relecteur n'ont vu l'écart.
- 12:37 Premier `evolve develop` réel lancé (expérience `tools-by-role`, unité `fygo-develop`).
- 12:44 [T] Premier `evolve develop` réel (expérience `tools-by-role`, mission n°10) : en 5 min, changement correct et minimal (12 lignes, test compris), commité dans le clone d'expérience parce que les tests passent. Défaut vu : aucun des deux relecteurs n'a rendu de verdict (quota d'outils épuisé, appel d'outil écrit en texte) → statut « needs_review ». Corrigé : conclusion demandée explicitement quand le quota est atteint [S]. 53 tests verts.
- 12:44 [T] Expérience `tools-by-role` resynchronisée et mesurée « eligible » (54 tests contre 53). **Non promue** (accord du propriétaire requis).
- 12:51 [T] Mission n°11 (document ingéré par Docling + Web) : réussie en 5 min 29 s après une reprise ; réponses justes, chacune citée `[doc · attention.pdf #n/52]` ; l'agent a relevé de lui-même une incohérence interne de l'article (41,8 et 41,0 BLEU). Limite : le recoupement en ligne cite l'article lui-même (source circulaire).
- 12:53 [T] llama.cpp b12430 face à b12418 (Vulkan, 3 répétitions, gpt-oss-20b et Qwen3.6) : écarts inférieurs à la dispersion (76,1 contre 76,6 t/s ; 61,6 contre 61,5 t/s). Pas de bascule.
- 12:53 Repasse de la suite longue lancée (`fygo-eval-long2` : Qwen3.6 puis gpt-oss-20b, 2 essais) pour mesurer l'ensemble des corrections de la boucle d'agent.
- 12:53 [S] Le planificateur n'a plus d'outil mémoire (le rappel lui est déjà fourni) : il faisait 11 recherches pour un seul plan.
- 16:07 [T] Seconde passe de la suite longue : Qwen3.6 7/14 (5 avant), gpt-oss-20b 3/14 (5 avant) ; total inchangé à 10/28 — aucun gain net démontré (BENCHMARKS.md).
- 17:21 Budget de réflexion réglable par modèle ; essai dédié lancé (`fygo-eval-long3` : gpt-oss-20b sans borne, 2 essais).
- 17:22 [S] Cause réelle des tâches qui tombent sur un appel d'outil invalide : l'appel coupé restait dans l'historique et le serveur rejetait toutes les requêtes suivantes (ADR-042). Neutralisé ; 54 tests verts.
- 17:27 Directive V1.3 reçue (convergence vers la V0.1) : inscrite dans CLAUDE.md ; périmètre, maturité et dix critères de fin dans docs/V0.1.md.
- 17:34 [T] Dashboard architectural (`fygo/dashboard.py`, page `/dashboard`) : collecte exécutée sur le système réel en 0,16 s, rendu vérifié par capture Firefox sans affichage avec les données réelles. Commande `fygo release-check`. 57 tests verts. Jamais regardé par un humain.
- 18:34 [T] Essai dédié terminé : gpt-oss-20b sans borne de réflexion 3/14, comme avec la borne. Décision : budget unique de 3 072 jetons ; sujet clos pour la V0.1.
- 18:35 Plus aucune évaluation en cours. `fygo-llm` redémarré sur le réglage retenu.
- 18:35 [T] `fygo release-check` : dix critères sur dix verts sur la machine réelle. Étiquette locale `fygo-os-v0.1`. Sauvegarde faite.

### Session 5 — directive V1.4 (soirée du 2026-11-16). Heures : commits Git et journal ; [T] testé en réel, [S] simulé.
- [T] Bases de connaissances : RAG hybride + reclassement local, 3 bases publiques de démonstration, évaluation 31 questions (commit 80cceca).
- [T] Skills (format Agent Skills, dix skills), pipelines, client MCP sous Guardian avec deux serveurs de référence (a6de768).
- [T] Agents dynamiques : huit rôles, étapes parallèles, délibération (3e7c9bd). Mission n°12 : échec utile (relecteur KO ; défaut d'héritage du Guardian trouvé et corrigé, 974c9dc).
- [S] Orchestration hybride et budgets : fournisseur distant simulé, budget 0 € (cbc232c) ; `fygo hybrid-demo` exécuté.
- [T] LoRA : PyTorch CPU + PEFT, SmolLM2-360M, 557 s, 0/49 → 46/49 ; conversion GGUF ; même score dans llama-server avec `--lora` ; adaptateur inscrit, désactivé.
- [T] Mission n°13 (grand défi) : 681 s, chaîne complète exécutée, livrable rejeté deux fois par le relecteur (« à relire »).
- [T] Mission n°14 : un agent utilise les outils MCP externes `time` et `git` (appel hors périmètre refusé par le serveur), relecture OK.
- [T] Délibération réelle : gpt-oss-20b et Qwen3.6 en experts, gpt-oss-120b en arbitre, désaccords consignés (`var/panel-1.json`).
- [T] Serveur MCP de FYGO porté à 12 outils, vérifié avec le client officiel.
- [T] Evolution : `discovery-score` et `tools-by-role` resynchronisées et remesurées « eligible » (83 tests contre 82). Non promues.
- [T] Dashboard : sections V0.2 servies par `fygo-ui` redémarré (API relue : 25 fonctions, 10 skills, 4 bases, 2 serveurs MCP, 1 adaptateur).
- Directive complémentaire « FYGO Creative » reçue pendant la mission : inscrite dans CLAUDE.md, étude dans docs/CREATIVE.md, reportée après la V0.2.
- Relevé matériel à 22 h 53 : RAM 15/30 Gio utilisés, swap 2/7 Gio, CPU 58 °C, GPU 55 °C (après l'entraînement LoRA et trois missions).
- 23:05 [T] Correctif de transmission des notes entre étapes ; mission n°15 interrompue volontairement (premier correctif défectueux), n°16 relancée.
- 23:06 Téléchargement du binaire Vulkan de stable-diffusion.cpp et des poids Z-Image Turbo ; module `fygo/creative.py` écrit et testé avec un moteur factice.
- 23:10 → 03:20 (17/11) Session suspendue (quota de l'agent). Mission n°16 terminée entre-temps : 38 renvois, relecteur KO.
- 03:21 [T] Première image locale (34,5 s). 03:24 [T] Mission n°17 (rôle créateur) réussie. 03:28 [T] Vidéo courte Wan 2.1 1.3B (102 s), contrôlée image par image : qualité limitée.
- Refus du contrôle d'autorisations sur la lecture des compteurs mémoire du pilote GPU : non contourné (docs/SYSTEM_CHANGES.md).

- 17/11 07:00 Directive complémentaire « interface conversationnelle RAG » reçue : inscrite dans CLAUDE.md et ROADMAP, traitée (aucun traitement en cours).
- 07:05 → 08:50 [T] Comparaison (Open WebUI, LibreChat, AnythingLLM, chat-ui, Chainlit), image Open WebUI v0.13.3-slim téléchargée, adaptateur `chat/adapter.py` écrit (noyau inchangé), prototype lancé sur 127.0.0.1:8091 et :8092, trois passages de validation sur 31 questions, huit captures d'écran regardées, quatre défauts d'affichage des renvois corrigés. Prototype arrêté, compte d'essai effacé. Détail : docs/CHAT.md.

- 17/11 10:20 Reprise par Claude Opus 5.5 (consigne du propriétaire : finaliser le chat, corriger, vérifier skills / MCP / agents / pipelines). État vérifié : arbre propre, 98 tests verts, services actifs, sauvegarde intègre.
- 10:25 [T] FYGO Chat mis en service (unités utilisateur, inscriptions fermées, compte administrateur créé, sauvegarde nocturne des conversations). Choix du modèle local en mode RAG, relances, modèles non exposés refusés.
- 10:36 → 10:55 [T] Validation sur le service (passages 4 et 5) ; corrigés : réponses vides avec Qwen3.6 (chat et noyau), renvois [^n], gabarit [n] recopié, libellés tronqués ; clé d'évaluation fausse (port 9931).
- 10:30 → 10:50 [T] Skills (21/21), pipelines (3/3), MCP serveur et client, mission n°19 (OK du relecteur, deux défauts vus à la relecture humaine).
- 11:05 → 11:30 [T] Dashboard : sous-système RAG rendu identifiable (consigne du propriétaire). `dashboard.rag()` vérifie dans le code les huit étapes (toutes conformes), lit composants, usage (272 questions du chat), bases et évaluations ; graphe : mise en évidence, regroupement dépliable, liens par injection en pointillés. Vérifié par captures Firefox ; 103 tests verts. ADR-053.
- 11:35 Mission V0.7 reçue (intégration, orchestration, expérience utilisateur). Inventaire : noyau, RAG, skills, pipelines, MCP, chat déjà en place ; ARCHITECTURE.md encore en V0.1.
- 11:40 → 12:05 [T] Chantier 4 : `fygo/checks.py` (contrôles indépendants des livrables, branchés avant le relecteur, bloquants) ; `fygo mission --verify` ; tests de non-régression tirés des missions 13, 18, 19. Mission n°20 rejouée en réel : `done`, conforme. ADR-054.
- 11:55 → 12:30 [T] Chantiers 1 et 3 : FYGO Assistant dans le chat (`chat/assistant.py`) : catalogue, RAG, skills (exécution, tests), pipelines, journal, MCP, missions sur confirmation humaine. 10/10 scénarios réels ; mission n°21 lancée depuis le chat sur « oui ». Défaut trouvé dans les contrôles (« Créer un fichier » non reconnu) : corrigé, mission 21 revérifiée (1 phrase non étayée). ADR-055.
- 12:10 → 12:20 [T] Chantier 2 : `fygo plan` (routage expliqué à partir des règles réelles de Brain, Budget, Skills, Pipelines, Guardian). ADR-056.
- 12:15 → 12:35 [T] Chantier 5 : dashboard, section « Chat » (usage, actions, validation) et colonne « Contrôles des livrables » des missions ; ARCHITECTURE.md réécrite ; captures 09 et 10 d'Open WebUI.

### 2026-11-17 après-midi — consolidation V0.7 (Claude Opus 5.5)
- 13:15 → 13:30 [T] Version : le « 0.6.0 » du dashboard venait de `fygo/__init__.py`, importé au démarrage, sans étiquette Git
  correspondante ni distinction stable / développement. `fygo/version.py` (relu à chaque appel), étiquette `v0.6.0` sur le
  commit de `fygo-os-v0.2-pre`, dashboard / API / CLI / chat / MCP / release-check. Défaut trouvé en vérifiant par capture
  (double `const v` : page bloquée) ; test ajouté. ADR-057.
- 13:30 [T] Missions n°14, 19, 21 reclassées `needs_review` (`fygo mission --reclassify`, sauvegarde préalable).
- 13:35 [T] Contrôles : juge plus rapide (mission 19 revérifiée en 19 s), écart déclaré laissé à un humain, consigne des rédacteurs ;
  tests de non-régression.
- 13:35 → 14:10 [T] Robustesse du chat : missions en unité systemd, détection d'interruption, reprise sur « oui », erreurs du
  modèle ; défaut trouvé pendant l'essai : redémarrer l'adaptateur redémarrait Open WebUI (`Requires=`) → `Wants=`.
  `chat/validate_resilience.py` 3/3 (missions n°22, 23) ; FYGO Assistant 10/10 (troisième passage). ADR-058.
- 14:00 → 14:20 [T] Diagnostic FYGO RAG demandé par le propriétaire (abstentions) : moteur sain (28/28, 47/47) ; questions
  d'inventaire sans chemin → réponse d'inventaire lue dans l'index + section `documents` de l'assistant ; doublons entre bases
  (10 % des extraits) → dédoublonnage ; renvois `[#n]` reconnus. Question 1 : limite de la recherche, laissée au propriétaire.
  Incident : un script d'aide oublié dans /tmp (`token.py`, du matin) a masqué le module standard `token` et affiché un jeton de
  session Open WebUI dans la sortie ; fichier supprimé, scripts désormais lancés en mode isolé (`python3 -I`) depuis le dossier
  de session ; la déconnexion n'invalide pas le jeton (expiration 28 jours, 127.0.0.1 seulement) → HANDOVER, propriétaire.
- 14:35 → 14:50 [T] Incident du jeton : révocation par `POST /api/v1/users/{id}/sessions/revoke` (session_stamp) ; jeton exposé
  200 → 401, nouvelle connexion 200 ; `scripts/openwebui-revoke-sessions.py`. docs/SECURITY.md.
- 14:50 → 15:05 [T] Consignes de forme retirées de la requête de recherche ; banc `chat/eval_form.py` : 140/140 et 140/140,
  premier rang 134 → 135, question large 0/3 → 3/3 ; conservé.
- 15:05 → 15:25 [T] Ergonomie du chat : `aide`, inventaire en tableau et sections repliables, sources « citées sur fournies »,
  noms du sélecteur ; vérifié par captures réelles (11 à 13).
- 15:25 → 15:50 [T] Images depuis le chat préparées (ADR-059) : droit Guardian, confirmation, admission GPU, lien signé ;
  essai réel z-image-turbo 25,9 s (droit en mémoire seulement) ; **non activé** dans le service.
- 16:00 → 16:30 [T] Images activées dans FYGO Chat (droit `media` du rôle `chat`, validé par le propriétaire) : format, cadrage,
  résolution, modèle, téléchargement, historique ; validation réelle par Open WebUI 7 / 7 ; image affichée dans Firefox ;
  non-régression : assistant 10 / 10, RAG 45 / 45 liens, 0 fuite. docs/RAPPORT-VALIDATION-V0.7.md.
- 16:10 → 16:50 [T] **Publication de la V0.7.0** : 152 tests ; assistant 10 / 10, RAG 28 / 28 (41 liens fidèles), images 7 / 7 par
  Open WebUI ; compte et jetons vérifiés (révocation, jeton forgé, inscription fermée) ; `__version__ = "0.7.0"`, étiquette annotée
  `v0.7.0` ; version vérifiée dans CLI, API, adaptateur, MCP et dashboard (Firefox) ; sauvegarde complète
  `scripts/fygo-snapshot.py` vérifiée 14 / 14 ; retour à la 0.6.0 exercé dans un clone (82 / 82). Plan V0.8 par lots.
- 16:55 → 17:35 [T] V0.8 lots A et B : banc du choix automatique (restriction écartée, 28 / 28 contre 27 / 28) ; choix et documents
  expliqués ; renvois cliquables de l'assistant ; progression des missions ; script du sélecteur ; 162 tests ; essai réel par
  l'adaptateur 7 / 7. **Bloqué** : connexion à Open WebUI refusée — mot de passe changé par le propriétaire à 17 h 07 ;
  aucune tentative de contournement ; validation par l'interface et sélecteur en attente.
- 17:40 → 18:10 [T] Lot G préparé : `chat/identity.py` (jeton HS256 d'Open WebUI vérifié, rôle par compte, garde-fous), isolation
  dans l'adaptateur et l'assistant, 11 tests anti-fuite (contrôlés par mutation), `scripts/openwebui.sh` prêt (désactivé),
  docs/MULTI-UTILISATEURS.md, ADR-060 ; non-régression réelle par l'adaptateur : choix 7 / 7, assistant 10 / 10 ; 173 tests.
- 18:15 → 18:50 [T] FYGO s'explique lui-même : constat reproduit (documentation non indexée, procédure non écrite) ; guide
  d'administration (commandes exécutées 13 / 14, release-check en échec attendu sur arbre non commité), référence générée,
  base fygo-docs (31 fichiers, contrôle de secrets, 0 écarté), documentation fournie d'office ; banc 11 / 12 assistant,
  12 / 12 RAG, RAG de référence inchangé. Identifiants Open WebUI toujours non à jour : validation par l'interface en attente.
- 18:55 → 19:20 [T] Refus du propriétaire d'enregistrer son mot de passe : compte technique de test temporaire (create /
  close / delete), session de validation sans `admin-credentials`, révocation par mot de passe jeté (session_stamp) ;
  cycle complet essayé sur une instance Open WebUI jetable (8093, supprimée). Échec restant (skills) corrigé : assistant
  12 / 12. 182 tests. En attente : `create` par le propriétaire, puis validation sur l'instance réelle.
- 20:35 → 21:55 [T] Validation réelle par Open WebUI avec le compte de test du propriétaire : 12/12 assistant et RAG,
  question exacte 2/2, bases 5/5, non-régression RAG/images/assistant/skills ; trois anomalies corrigées (commandes
  documentées, guide « restreindre » séparé, mot de passe du sélecteur) ; captures 11-15 ; compte révoqué (close 5/5),
  suppression définitive en attente du propriétaire.
- 22:20 → 22:45 [T] Vérification de la suppression du compte de test : compte supprimé, 15 droits orphelins restants ;
  défaut du script (export vide, droits ignorés par /model/update, contrôle « dry » qui comptait 0) corrigé et essayé sur
  instance jetable. En attente : `delete` relancé par le propriétaire.

## 2026-11-17 → 18 (nuit) — mission autonome FYGO Intelligence & Optimization
- 22:25 [T] Audit : Git propre (d69be56), services actifs, 0 mission, 185 tests ; compte de test supprimé, 15 droits
  orphelins restants (action du propriétaire).
- 22:30 → 22:40 [T] Lots A, C, B : inventaire (0,4 s), collecte réelle 48 sources / 713 éléments / 0 erreur, 31
  recommandations. Commit 7a62260.
- 22:40 → 22:55 [T] Lot D : banc gpt-oss-20b (75,1 t/s, premier jeton 0,14 s, qualité 5/5, RAG 2/3). Lot E : cinq pages,
  section du dashboard, « Demander à FYGO » ; captures ; `fygo-ui` redémarré. Lot F : minuteries installées ; cycle
  complet essayé par systemd (collecte 1 min 41, 25 résumés en 1 min 58, synthèse).

## 2026-11-18 (journée) — suite du chantier Intelligence & Optimization (accord du propriétaire)
- 08:20 [T] Exécution planifiée 6 h 15 / 7 h observée : terminée ; 5 erreurs arXiv HTTP 429 → une nouvelle tentative bornée ; nouvelle collecte arXiv sans erreur.
- 08:25 [T] Droits orphelins : 15, confirmés par le nouveau contrôle en lecture seule `openwebui-test-account.py verify` ; suppression = mot de passe administrateur (propriétaire).
- 08:30 [T] fygo-watch comparé à la collecte : 3 requêtes GitHub et 2 Hugging Face reprises, compteur du dashboard rebranché ; minuterie désactivée après création de veille-ia.
- 08:31 [T] Base veille-ia : 288 documents, 714 extraits, 14 s ; `[knowledge] auto_exclude` ; vérifié sur l'adaptateur réel.
- 08:35 [T] Pages vérifiées dans Firefox : 2 défauts réels corrigés (recherche sous Firefox, débordement à 390 px) ; 19/19. « Demander à FYGO » → FYGO Assistant : 3 réponses réelles.
- 08:41 → 09:05 [T] Banc complet (n° 3) puis protocole b12418 / b12430 (n° 4, 5) : pas de différence mesurable. A/A : bruit de 2 questions → test de McNemar.
- Analyse ROCm (docs/ROCM-ANALYSE.md), protocole (docs/PROTOCOLE-COMPARAISON.md), ADR-064.
- 09:30 [T] Droits orphelins : `verify` → deux lignes OK après `delete` du propriétaire (HANDOVER 15 résolu).
- 09:40 → 10:05 [T] Page « Découvrir FYGO » : `fygo/discover.py`, `fygo/discover.html`, docs/GUIDE.md (9/9 commandes OK), docs/FAQ.md ; 11 tests ; Firefox 27/27 (3 défauts corrigés : parenthèse, point final dans les URL, débordement à 390 px) ; ADR-065.
- 10:15 [T] Pages Veille / Innovations / Optimisation revérifiées : 16/19 pendant que le modèle était occupé (statut « Modèle occupé… » insécable → page de 697 px à 390 px) ; corrigé, 19/19. Script conservé : scripts/verify-intel-pages.py.
- 10:25 [T] Préparation Open WebUI sans téléchargement : `scripts/owui-candidate.sh` (plan / start / measure / remove ; --pull never ; copie jetable ; port 8093) ; `openwebui.sh` : nom de conteneur paramétrable (défaut inchangé) — un candidat de même nom aurait remplacé la production via --replace. Testés : plan, refus sans image (3), étiquette invalide (2).
- 10:40 [T] Stratégies de récupération sur v1 et v2 (McNemar par base) : production significativement meilleure sur v2, aucune différence sur v1 → aucun changement. fygo-docs réindexée (36 documents dont GUIDE et FAQ).
- 12:10 [T] Sélection automatique des bases : diagnostic (éviction par fygo-docs hors des pools), 7 méthodes sur v1+v2 (McNemar) → aucune adoptée ; oracle +11/−0. ntfy : autorisation, question, fin vérifiées sur le S22.
- 12:20 [T] ntfy v2 : diagnostic (Stop à chaque fin de réponse, idle_prompt 60 s après) → fin de mission déclarative, pas de notification d'inactivité ; 19/19 tests simulés, 4 envois réels.
- 12:55 [T] Taille du pool RAG (24/40/60/80, fenêtre 40, sans fygo-docs) sur v1+v2 : aucun gain significatif, 80/40 régresse sur v1 → production inchangée ; fygo-docs n'explique que 3 pertes sur 11.
- 12:40 [T] ntfy : les événements d'arrière-plan déclenchaient UserPromptSubmit et réarmaient les alertes → ignorés (21/21 tests).
- 14:40 [T] Requête doublée en anglais (traduction gpt-oss-20b figée, fusion RRF) sur v1+v2 : double-fr v2 recall@6 95→106 (+12/−1, p=0,003), v1 40/40 → premier gain significatif ; coût 1,6 s de traduction ; adoption soumise au propriétaire, production inchangée.
- 16:40 [T] Requête bilingue, suite validée : composant expérimental (détection 160/160 et 28/35 cas difficiles sans erreur coûteuse, cache SQLite, traduction low 0,74 s, repli) ; récupération v2 +10/−1 (p=0,012), v1 40/40 ; réponses 163 q avec A/A : citations porteuses v2 +16/−5 (p=0,027), réponses strictes dans le bruit ; repli identique à la production (indisponible), occupé +4,6 s avec un délai de 4 s ; aucun modèle chargé en plus. Production inchangée ; ADR-066 ; décision au propriétaire.
- 18:30 [T] Requête bilingue intégrée (fygo/bilingual.py, option knowledge.search, désactivée ; ADR-067, docs/RAG-BILINGUE.md) : 15 tests unitaires ; v1/v2 option désactivée = classement inchangé, activée v2 +11/−1 (p=0,006), v1 40/40 ; réel : occupé → repli en 4 ms, déchargé → repli sans chargement, abandon → génération arrêtée, 8 recherches simultanées sans erreur (une traduction par processus). Réponses sans renvoi : oubli sporadique du modèle (non reproduit 32/32), correctif proposé, non appliqué. Aucun service redémarré.
- 21:00 [T] Audit de bout en bout RAG / FYGO Assistant après le test P4X (docs/AUDIT-RAG.md) : P4X reproduit 3/3 par l'adaptateur (6 recherches, « n'a pas conclu », 21–24 s au calme ; 64,6 s dus à un banc concurrent de l'agent) ; jeu indépendant de 44 questions × 4 conditions, verdicts relus à la main : Assistant 31,8 % de bonnes réponses (10 non conclues, 95 % des recherches dans fygo-docs, 15 justes sans preuve), RAG 70,5 % (= oracle 21/30), sans RAG 65,9 % d'hallucinations ; 22 abstentions : aucune due à la consigne de prudence. Aucune correction appliquée, production inchangée.
- 22:50 [T] Corrections P1–P4 hors production (chat/experimental.py, chat/claims.py ; ADR-068 ; docs/CORRECTIONS-P1-P4.md).
  - 17 tests de régression ; suite complète 250 OK.
  - Mesures avant / après sur la validation indépendante (35), l'audit (44), v1/v2, les 48 questions sans réponse et
    10 scénarios agentiques.
  - Assistant : validation 13 → 23 (p = 0,006), non conclues 10 → 0, renvois porteurs v2 6 → 41.
  - RAG : 27 → 29 (non significatif), une fausse correction de prémisse, +2,5 s de latence médiane.
  - Agentique : 10/10 dans les deux cas, latence ×2,5 (vérification appliquée aux outils non documentaires).
  - Quatre défauts identifiés. Production inchangée, rien déployé.

### Nuit du 18 au 19/11 — mission nocturne (fiabilité, missions persistantes, routage, documents, supervision)

- 23:05 [T] Phase 0 : étiquette locale `ref-nuit-2026-11-18`, sauvegarde `~/backups/fygo-20261118-230456.db` (intégrité ok).
- 23:10 [T] Second jeu de validation indépendant figé avant toute correction (`evals/validation_set_2.json`, 35 questions, graine 20261120).
- 23:15 [T] Défauts P1–P4 corrigés hors production (bf1d0b8) : P3 non appliquée aux outils non documentaires, sigles courts
  en mots entiers, renvois mal formés reconnus, prémisse prouvée par citation mot pour mot + confirmation indépendante ;
  corrections activables séparément (FYGO_CHAT_EXP_FIXES) ; 4 instances d'essai (8094 complet, 8095 P1, 8096 P2, 8097 P1+P2).
- 23:20 [T] Missions persistantes (f797ef4, ADR-069) : états journalisés, garde de reprise sur effets de bord, annulation, historique ;
  5 tests d'interruption brutale. Un test a révélé que le reclassement permettait de « terminer » une mission suspendue : corrigé.
- 23:25 [T] Routage explicable (92e2c69, ADR-070, docs/ROUTAGE.md) : 17 scénarios écrits avant exécution, 16/17 au premier
  passage (code non conforme à sa propre règle), 17/17 après alignement du code.
- 23:25 [T] Vérification de développement (jeu 1, déjà vu) : agentique 10/10 en 82,8 s cumulées (130 s avant correction, 52 s
  production) ; Assistant expérimental 16 → 20 bonnes (critère automatique), RAG 25 → 27.
- 23:27 [T] Dashboard, section Exploitation (282028f) : vérifiée dans Firefox sans tête 7/7 sur une instance d'essai :8099 (fermée) ;
  révèle une mission réelle (n° 15, échouée) avec 3 actions d'effet de bord après son dernier point de reprise.
- 23:29 [T] Espace documentaire (713ccad, docs/DOCSPACE.md) : analyse réelle sous bwrap, réseau refusé, hôte invisible, code du dossier jamais exécuté.
- 23:29 [T] Mesure finale lancée sur le jeu indépendant 2 : 7 conditions (production, P1, P2, P1+P2, complet ; RAG production / complet).
- 23:31 [E] Cinq fiches d'expérimentation issues de la veille (docs/VEILLE-EXPERIMENTATIONS.md) ; rien installé.
- 23:35 [T] Suite complète : 270 tests OK.
- 23:35 [T] Garde de reprise : trou trouvé en relecture (groupes parallèles, arrêt entre deux points de reprise) → corrigé,
  test qui échoue sur l'ancien code (9c1471f). Assistant : message explicite pour une mission suspendue (8bc5c61).
- 00:17 [T] Mesure finale sur le jeu indépendant n° 2 terminée : 245 réponses relues à la main. Assistant complet 9 → 22
  (p = 0,002) ; P1 11, P2 15, P1 + P2 14 (non significatifs) ; hallucinations 3 → 3 ; RAG 26 → 27 (n.s.). ADR-071.
- 00:19 [T] Démonstration réelle SIGKILL (missions 24, 25) : reprise sans rejouer ; reprise suspendue puis confirmée.
- 00:21 [T] Instances d'essai 8094–8097 arrêtées ; services de production intacts (aucun redémarrage depuis le 18/11 midi).

## 2026-11-19 (journée) — demandes du propriétaire après le bilan nocturne
- [T] Renvois non ambigus (6b74220, 0d0e6f8, ADR-073) : résolveur strict, libellés par chemin minimal (option), traits
  d'union typographiques normalisés. Relecture de la nuit : 15 renvois SKILL.md, aucun résolvable.
- [T] Jeu de validation n° 3 (b08db33, figé avant mesure) : 4 conditions, 140 réponses relues. P1–P4 + libellés 32 / 35,
  production 10, P1–P4 sans libellés 22 ; libellés seuls : aucun effet.
- [T] Ablation sur le jeu n° 2 (développement) : 7 conditions, 245 réponses relues ; chaque correction retirée coûte
  6 à 9 bonnes réponses (p de 0,004 à 0,031).
- [T] Reprise après interruption brutale (a7df91d, ADR-074) : intention journalisée avant action, verrou flock, fichiers
  modifiés ; SIGKILL pendant py_run détecté (mission 27).
- [T] Démonstration de bout en bout (mission 26) : CSV analysé, résultat vérifié indépendamment, suivi dans le tableau de bord
  d'essai, SIGKILL, reprise suspendue puis confirmée, terminée en 222 s.
- [T] Audit chat / CLI (docs/AUDIT-CHAT-CLI.md), contrôle de santé en lecture seule, procédure de mise en service proposée.
- [T] Sécurité : 15 tentatives de contournement du délai d'exécution par l'agent réparateur (fork, nohup, at, crontab…),
  toutes contenues par bwrap ; hôte vérifié propre (docs/SECURITY.md).
- Instances d'essai 8093–8099 arrêtées ; production (:8091 PID 2309, démarré le 18/11 11 h 49) intacte ; aucun redémarrage.

## 2026-11-19 (10 h 30 – 10 h 45) — Paliers 1 à 3 de la mise en service (accord du propriétaire)
- [T] Palier 1 : sauvegarde complète vérifiée (empreintes, colis Git, intégrité SQLite), étiquettes de retour arrière.
- [T] Palier 2 : fygo-ui redémarré ; santé VERT ; section Exploitation 7/7 dans Firefox sans tête.
- [T] Palier 3 : fygo-chat-adapter redémarré (sans P1–P4) ; scénarios agentiques 9/10 avant → 10/10 après.
- [T] Reprise sécurisée depuis le chat (scripts/validate-chat-resume.py, missions 28 et 29) : 3/3 — suspendue sans rien
  rejouer, refus de confirmer dans le chat, reprise menée à terme, pas de double exécution.
- [T] Rectification : l'ancien adaptateur reprenait déjà via un processus CLI séparé (garde appliquée) ; le risque réel
  portait sur les missions lancées depuis l'interface web (levé au palier 2). docs/AUDIT-CHAT-CLI.md corrigé.
- [N] Non validé : `chat.validate` via Open WebUI (jeton ou compte de test requis, création réservée au propriétaire).

## 2026-11-19 (10 h 50 – 11 h 30) — Journalisation des propositions, protocole Open WebUI, préparation du palier 4
- [T] Correctif `chat/assistant.py` : ligne `tool` corrélée (P-…) pour chaque proposition aboutie, sans objectif ni texte
  de l'utilisateur, hors journal de mission ; 4 tests de non-régression (3 échouent sur l'ancien code) ; 285 tests OK.
  Non chargé en production (aucun redémarrage).
- [T] `scripts/validate-chat-resume.py --via owui` : mêmes scénarios A–C par Open WebUI ; sans session, arrêt avant toute
  mission (vérifié).
- [E] docs/PROTOCOLE-TEST-OPENWEBUI.md : création (propriétaire), T1–T4, fermeture et révocation R1–R5. Compte non créé.
  État initial lu : 0 compte de test, 0 droit orphelin.
- [T] `scripts/palier4-check.py` (lecture seule) : option inactive ; 330 / 330 extraits libellés résolus ; 0 renvoi vers
  un autre document. Palier 4 non activé.

## 2026-11-19 (12 h 15 – 12 h 25) — Redémarrage de fygo-chat-adapter (journalisation, accord du propriétaire)
- [T] Vérifications préalables (missions, processus, minuteries, Git, sauvegarde 5/5, étiquette `chat-avant-journal-2026-11-19`).
- [T] Redémarrage 12 h 17 (PID 596564, code 038ee1c, sans P1–P4) ; santé VERT ; agentique 10/10 ; reprise depuis le chat 3/3
  (missions 30, 31) ; chaque proposition a sa ligne `tool` corrélée, sans contenu, sans doublon dans le journal des missions.

## 2026-11-19 (12 h 30 – 12 h 50) — Compte de test Open WebUI : vérification préalable de la séparation des droits
- [T] [détail de sécurité non publié]
- [T] Configuration proposée (lot G, rôle `chat-essai`) essayée en mémoire : refus 403 des identités absentes, forgées,
  expirées ; actions sensibles refusées côté serveur ; 11 tests d'identité OK.
- [T] Correctif `fygo_plan` réservé au propriétaire (fuite de noms de bases) ; test renforcé (échoue sur l'ancien code) ;
  285 tests OK. Non chargé.

## 2026-11-19 (13 h – 14 h) — Identité signée des scripts, sécurité du lot G hors production
- [T] `chat.identity.local_headers()` (émetteur `fygo-local`, 120 s) aux 3 points d'appel HTTP de l'adaptateur
  (rectification : 3, et non 12 fichiers). Vide tant que `identity = "off"`.
- [T] Correctif : droit `missions` revérifié au « oui ».
- [T] `tests/test_chat_security.py` (16 tests ; 4 mutations détectées) ; suite 301 tests OK.
- [T] `scripts/essai-identite.py` : instance d'essai :8097 sur copie de la base — sécurité 16/16, propriétaire 10/10,
  retour arrière 3/3 ; dossier supprimé. Premier passage : arrêt du script au démarrage, instance d'essai restée
  active (PID vérifié comme celle de l'essai, arrêtée, dossier effacé) ; corrigé.
- [T] Lecture du code d'Open WebUI 0.13.3 (image locale, conteneur jetable sans réseau) : jeton, profil, permissions.
- [T] Sauvegarde `fygo-full-20261119-134753` vérifiée ; repère `prod-2026-11-19` (038ee1c). Production inchangée.


### 19/11, 15 h à 16 h — mission autonome V0.8 (NIGHT_REPORT.md)
- 15 h 00 : état initial vérifié (VERT, Git propre, aucune mission, sauvegarde du 19/11 à 13 h 47). Étiquette
  `avant-v08-2026-11-19`. Clone isolé `~/experiments/fygo-v08`, branche `v08`.
- 15 h 04 à 15 h 48 : bancs n° 6 (qwen3.6) et n° 7 (gpt-oss-120b), profil complet ; banc de concurrence. Sans
  perturbation.
- 15 h 30 : jeu de 12 scénarios figé avant développement (43eea8a).
- Développement et tests :
  - registre d'outils et outils de missions (une faille d'identité dans un fil d'exécution, trouvée par les tests et
    corrigée avant commit) ;
  - État général ;
  - import documentaire ;
  - plafond mémoire ;
  - contrôle préalable de l'identité.
- 15 h 48 à 15 h 54 : mesure hors production, référence 6 / 12 contre v08 11 / 12 ; historiques 10 / 10 des deux côtés.
- 16 h : branche rapatriée, documentation sur `main`. Aucun service redémarré, rien d'activé, rien de publié.
- 16 h 18 à 16 h 30 (accord du propriétaire) : sauvegarde complète vérifiée 14/14, étiquette
  `prod-avant-v08-2026-11-19`, fusion de v08 (b61e11a), redémarrage de fygo-chat-adapter et fygo-ui, validation 10/10,
  nouveaux outils vérifiés en lecture, État général VERT.
