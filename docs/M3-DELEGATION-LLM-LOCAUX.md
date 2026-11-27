# M3 — FYGO au service de son propre développement : délégation aux LLM locaux (étude de faisabilité, 27/11/2026)

**Nature :** étude seulement. Rien d'installé, rien d'activé, aucun réglage de Claude Code modifié, aucun banc, aucun
sous-agent. Les chiffres de modèles viennent des mesures déjà publiées (`docs/BENCHMARKS.md`, jeu n° 13 de la V0.24) ; les
chiffres de consommation de Claude Code viennent de la transcription de cette session (lecture seule).
**Placement :** feuille de route **après la V1.0** ; aucun élément de cette étude ne retarde la V1.0.

## 1. Mécanismes existants (constatés)

| Mécanisme | Où | Joignable depuis Claude Code aujourd'hui ? | Limites |
|---|---|---|---|
| `python3 -m fygo ask QUESTION [--category …] [--prefer quality|speed] [--check]` | `fygo/__main__.py:39-41` | oui, par Bash **hors bac à sable** (le bac à sable n'atteint pas 127.0.0.1:8080), donc une autorisation par appel | texte libre en sortie, sans schéma ; pas de choix explicite du modèle ; pas de découpage d'un gros fichier |
| Serveur MCP `python3 -m fygo mcp` (stdio, aucun port) | `fygo/mcp.py`, 12 outils | **non branché** : `enabledMcpjsonServers` vide dans `~/.claude.json` ; `.mcp.json` du dépôt illisible depuis le bac à sable (fichier protégé, non contourné) | expose aussi des outils qui **écrivent ou exécutent** (`fygo_mission`, `fygo_memory_save`, `fygo_skill_run`) : inacceptables tels quels pour la délégation |
| Outils MCP en lecture : `fygo_ask`, `fygo_kb_search`, `fygo_kb_ask` (citations vérifiées), `fygo_status`, `fygo_report` | `fygo/mcp.py` | idem | `fygo_kb_ask` vérifie déjà les citations (`chat/claims`) : base réutilisable pour la validation |
| Routeur llama.cpp (API OpenAI, clé locale) | 127.0.0.1:8080 | hors bac à sable ; clé dans `var/` | sorties structurées possibles (schéma JSON / grammaire de llama.cpp), **non utilisées** aujourd'hui par `fygo ask` |
| Journalisation des appels locaux | évènement `llm` (`model`, `seconds`, `tps`, `usage.prompt_tokens`, `completion_tokens`) | — | suffit pour compter les jetons **locaux** |
| Verrou GPU des bancs | `~/experiments/.gpu-bench.lock` (`flock`) | — | utilisé par les bancs, pas par `fygo ask` |

## 2. Ce que coûte réellement le quota distant (constaté dans cette session)

Un seul appel d'outil de cette session : `input_tokens` 2, `cache_creation_input_tokens` 5 241,
**`cache_read_input_tokens` 232 865**, `output_tokens` 591. La consommation est dominée par **la taille du contexte
relue à chaque appel**, bien plus que par le contenu d'un fichier lu une fois.

Conséquences pour la délégation :
1. Elle n'économise du quota que si elle **évite d'introduire durablement un gros contenu** dans le contexte
   (journal, fichier volumineux, documentation), qui serait sinon relu à chaque appel suivant.
2. Chaque délégation **ajoute** au moins un appel d'outil, donc une relecture du contexte. Une délégation pour un petit
   contenu (quelques milliers de jetons) **coûte plus qu'elle n'économise**.
3. Seuil indicatif, à valider par la mesure (§ 7) : déléguer quand le contenu évité dépasse environ **10 000 jetons**,
   ou quand il resterait dans le contexte pendant de nombreux appels.

## 3. Pertinence des modèles (d'après les résultats disponibles)

| Modèle | Débit génération / lecture d'invite (Vulkan) | Qualité mesurée | VRAM, réveil | Pour la délégation |
|---|---|---|---|---|
| **gpt-oss-20b** | 73–77 t/s / ≈ 2 350 t/s | jeu 13 (RAG) 88,3 % ; `hard` 19/19 ; agentique 8/10 | 13 Gio, chaud de 8 h à 22 h (0 s) | **par défaut** : extraction, tri de journaux, classification, synthèse découpée. 30 000 jetons lus en ≈ 13 s |
| **qwen3.6-35b-a3b** | 60 t/s / ≈ 1 600 t/s | jeu 13 **96,3 %** (2,3 fois plus lent) ; `hard` 18/19 ; agentique 8–9/10 | 21 Gio, réveil 8 s | analyse de documentation, propositions de tests, brouillons de rapports, synthèse d'expériences |
| **gpt-oss-120b** | 54,5 t/s / ≈ 1 100 t/s | agentique **10/10** ; jeu 13 85 % | 62 Gio, réveil 21 s ; entre en concurrence avec les bancs et les modèles du chat (`models_max = 3`) | lots différés seulement, sous verrou GPU : analyse statique d'un module, revue de propositions de tests |

Contexte configuré : 32 768 jetons pour les trois. Un fichier au-delà d'environ 25 000 jetons doit être **découpé de façon
déterministe**, puis synthétisé par morceaux (carte puis réduction).

## 4. Cas d'usage

| Cas | Valeur pour le quota | Modèle | Sortie structurée | Validation indépendante | Verdict |
|---|---|---|---|---|---|
| Analyse de journaux | **élevée** (journaux de dizaines de milliers de lignes, M2) | 20b | catégories + **motif** de reconnaissance + exemples cités par ligne | les **comptes sont calculés par un script** à partir des motifs, jamais par le modèle ; chaque exemple est vérifié présent à la ligne citée | **prioritaire** |
| Synthèse de fichiers volumineux | **élevée** | 20b, qwen3.6 | points + citation (fichier:ligne + extrait exact) | extrait recherché mot pour mot à la ligne ; point rejeté sinon | **prioritaire** |
| Analyse de documentation | élevée (HANDOVER : 1 300 lignes ; rapports) | qwen3.6 | réponses avec renvois | `fygo_kb_ask` vérifie déjà les citations | **prioritaire** |
| Classification des anomalies | moyenne | 20b | étiquette fermée (liste donnée), justification citée | étiquette dans la liste ; échantillon relu par Claude | utile |
| Synthèse de résultats expérimentaux | moyenne | qwen3.6 | tableau de chiffres **recopiés** avec origine | chaque nombre retrouvé dans les résultats bruts (règle des livrables V0.25) ; le modèle ne calcule pas | utile |
| Préparation de rapports | moyenne | qwen3.6 | plan + paragraphes avec renvois | relecture par Claude, qui reste l'auteur | utile, gain modeste |
| Propositions de tests | faible à moyenne | qwen3.6, 120b | liste de cas (entrée, attendu, risque visé) en JSON | Claude choisit et écrit les tests ; **aucun code généré n'est exécuté automatiquement** | après les trois premiers |
| Analyse statique du code | faible | 120b | constats avec fichier:ligne | les outils déterministes (`ast`, `grep`, M1) restent la référence ; le modèle propose, un script vérifie l'existence de la ligne | **non prioritaire** : l'analyse déterministe est plus sûre et gratuite |
| Analyse des innovations (veille) | moyenne | 20b (déjà utilisé par la synthèse de veille) | fiche par élément | sources de la veille (`intel.db`) | déjà en partie en place (M4) |

## 5. Exigences et parades

| Exigence | Parade proposée |
|---|---|
| Entrées et sorties structurées | requête JSON (tâche, fichiers, schéma de sortie, modèle, limite de jetons) ; sortie contrainte par le **schéma JSON / la grammaire de llama.cpp** ; réponse hors schéma = échec, pas de réparation libre |
| Validation indépendante | validateur **déterministe** propre à chaque tâche : extraits exacts retrouvés aux lignes citées, étiquettes dans une liste fermée, nombres présents dans la source, comptes recalculés par script. Seuls les éléments validés sont rendus à Claude, avec le **taux de rejet** |
| Hallucinations | sorties **extractives** (citations obligatoires) ; abstention permise et préférée ; résultat entier refusé au-delà de 20 % d'éléments rejetés (seuil à fixer avant mesure) ; contrôle par échantillon de Claude sur les tâches nouvelles |
| Aucune exécution automatique de code généré | la délégation ne produit que des **données** (JSON, texte) ; aucun outil d'exécution exposé (`fygo_skill_run`, `fygo_mission` exclus) ; un code proposé reste du texte, lu et décidé par Claude |
| Aucun élargissement des permissions | lecture de fichiers limitée aux chemins passés explicitement et à `~/workspace`, `~/experiments` ; aucune écriture hors de son journal ; pas de nouvelle règle d'autorisation de Claude Code sans accord du propriétaire ; le branchement MCP (§ 6, étape 2) est un réglage soumis à son accord |
| Respect du verrou GPU | `flock --shared --nonblock` sur `~/experiments/.gpu-bench.lock` ; les bancs prennent un verrou exclusif ; si un banc tourne, la délégation **refuse** (et Claude travaille sans) ; 120b seulement si aucun banc et aucune mission |
| Aucun service distant supplémentaire | seul 127.0.0.1:8080 est appelé ; aucun accès réseau sortant ; vérifiable par le même contrôle que la garde de sortie du chat |
| Données personnelles | les contenus restent sur la machine ; le journal de délégation garde les empreintes et les comptes, pas le contenu |

## 6. Architecture progressive (après la V1.0)

| Étape | Contenu | Installation | Effort | Critère de passage à l'étape suivante |
|---|---|---|---|---|
| **0 — Essai manuel** | Claude appelle `python3 -m fygo ask` (hors bac à sable, autorisation à chaque appel) sur 3 cas prioritaires, avec un validateur écrit à la main | aucune | 0,5 mission | mesure § 7 sur au moins 10 tâches appariées par cas |
| **1 — Commande `fygo delegate`** | `fygo delegate TÂCHE --entree FICHIER… --schema NOM [--modele 20b|qwen|120b]` : découpage déterministe, sortie sous schéma, validateurs par tâche (`journaux`, `synthese`, `doc`, `classement`, `resultats`), verrou GPU, évènement `delegation` (jetons locaux, durée, taux de rejet, empreintes) ; lecture seule | aucune (llama.cpp déjà là) | 1,5 à 2 missions | économie distante ≥ 30 % à qualité égale sur 2 cas au moins ; 0 élément non validé transmis |
| **2 — MCP restreint** | `python3 -m fygo mcp --profil delegation` : **uniquement** `fygo_delegate`, `fygo_kb_search`, `fygo_kb_ask`, `fygo_status` ; aucun outil d'écriture ni d'exécution ; ajout dans `.mcp.json` **sur accord du propriétaire** (le serveur MCP n'est pas soumis au bac à sable de Bash, d'où l'importance d'un profil fermé) | aucune | 0,5 mission | test : chaque outil exclu est refusé ; journal d'appel complet |
| **3 — Règles d'usage** | consigne dans `CLAUDE.md` ou un skill : quand déléguer (seuil § 2), quel modèle, quand ne pas déléguer (secrets, décisions, code à écrire) | aucune | 0,25 mission | revue mensuelle des mesures |

Total : 2,5 à 3,5 missions, réparties sur V1.1 et V1.2.

## 7. Mesure des économies réelles

- **Jetons distants**, lus dans la transcription de la session (`~/.claude/projects/…/*.jsonl`), champs `usage`
  de chaque message : `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens` et `output_tokens`,
  **présentés séparément**. Leur pondération dans le quota n'est pas publiée, donc pas de total unique inventé ; le
  pourcentage de quota affiché par claude.ai n'est pas lisible depuis la machine (relevé manuel du propriétaire).
- **Jetons locaux**, lus dans l'évènement `delegation` (ou `llm`) : `prompt_tokens`, `completion_tokens`, durée, modèle.
- **Protocole** (`docs/PROTOCOLE-EXPERIMENTAL.md`) :
  - tâches réelles appariées, gelées avant la mesure, d'au moins 10 par cas ;
  - chaque tâche est faite **avec** et **sans** délégation, dans des sessions neuves au contexte de départ comparable ;
  - des marqueurs de début et de fin dans la transcription délimitent la tâche ;
  - critères fixés avant la mesure : économie distante par catégorie de jetons ; qualité (éléments justes, éléments faux
    acceptés = 0, oublis) ; durée ; taux de rejet du validateur ; refus pour cause de verrou GPU.
- **Décision par cas d'usage :** conserver si l'économie sur `cache_read` + `cache_creation` est d'au moins 30 % **et**
  qu'aucun élément faux n'est accepté ; sinon abandonner le cas (une mesure, une décision).

## 8. Risques

| Risque | Effet | Parade |
|---|---|---|
| Synthèse plausible mais fausse | décision de Claude sur une base erronée | sorties extractives validées ; abstention ; échantillon relu |
| Délégation plus coûteuse qu'économe | quota consommé en plus | seuil de taille ; mesure § 7 avant généralisation |
| Contention GPU avec les bancs ou le chat | banc faussé, chat ralenti | verrou partagé non bloquant ; 20b par défaut (déjà chaud) ; 120b en lot seulement |
| Profil MCP trop large | exécution ou écriture non voulue | profil fermé, testé ; accord du propriétaire |
| Confiance excessive | erreurs d'architecture ou de sécurité non vues | décisions, sécurité et code restent à Claude, la délégation ne fait que lire et résumer |

## 9. Conclusion

La délégation est **faisable sans installation**. Les briques sont là : routeur, `fygo ask`, serveur MCP, vérification des
citations, journal des jetons, verrou GPU. Elle n'est **rentable que pour les gros contenus** (journaux, fichiers volumineux,
documentation), parce que le quota distant est dominé par la relecture du contexte. La garantie de qualité repose sur des
**validateurs déterministes**, pas sur la confiance dans le modèle. Recommandation : étape 0 puis étape 1 en V1.1, sur trois
cas (journaux, synthèse de fichiers, documentation), avec gpt-oss-20b par défaut et qwen3.6 pour la documentation ;
étape 2 (MCP restreint) en V1.2, sur accord.
