# NIGHT_REPORT — mission du 16 novembre 2026 (directive V1.4)

Rédigé à 23 h le 16/11 par l'agent de développement (Claude Fable 5.2). Livraison :
**préversion `fygo-os-v0.2-pre`** (version 0.6.0), pas une V0.2 définitive — la raison est au
paragraphe « Ce qui ne marche pas encore ». La V0.1 (`fygo-os-v0.1`) est intacte.

Convention : **[T]** exécuté en réel sur cette machine · **[S]** simulé · **[E]** étudié, non exécuté.

## En bref

- Le RAG, les skills, les pipelines et MCP (client et serveur) fonctionnent en réel et sont mesurés.
- Les agents savent maintenant se répartir en rôles, travailler à deux en parallèle et délibérer ;
  la mécanique tourne, **mais les rapports de deux missions sur trois ont été rejetés par le relecteur**.
- Tout ce qui touche à un modèle distant est **simulé** : aucun fournisseur réel, 0 € dépensé.
- Un adaptateur LoRA a réellement été entraîné sur le CPU, converti et servi par llama-server.
- Aucune promotion, aucun sudo, aucune publication, aucun accès hors du compte `compte-dev`.

## Ce qui fonctionne réellement [T]

| Fonction | Mesure ou preuve |
|---|---|
| Bases de connaissances (4 bases, 7 352 extraits, documents publics) | réponses exactes 12/28 sans RAG, 26/28 avec ; 0 citation invalide ; bon document au 1er rang : 0,96 |
| Reclassement local (Qwen3-Reranker-0.6B dans llama-server) | 0,7 s par requête |
| Dix skills au format Agent Skills, testés | `python3 -m fygo skills test <nom>` |
| Trois pipelines (anonymisation → modèle → restauration ; réponse sourcée ; extraction JSON) | exécutés en réel ; le modèle n'a vu que des jetons à la place des courriels et téléphones |
| Client MCP sous Guardian | mission n°14 : un agent appelle `time` (Paris, Tokyo) et `git` ; un appel hors du dépôt autorisé est refusé ; relecture OK |
| Serveur MCP de FYGO, 12 outils | vérifié avec le client officiel du SDK MCP |
| Étapes parallèles sur deux modèles | n°12 : 105 s ; n°13 : 181 s ; n°14 : 80 s |
| Délibération (deux experts, un arbitre) | une exécution : gpt-oss-20b + Qwen3.6, arbitre gpt-oss-120b ; les critiques ont relevé de vraies erreurs |
| LoRA sur CPU (SmolLM2-360M, tâche jouet) | 557 s ; 0/49 → 46/49, même score dans llama-server avec `--lora` |
| Evolution | `discovery-score` et `tools-by-role` remesurées « eligible » (83 tests contre 82) |
| Dashboard | sections V0.2 servies sur données réelles (25 fonctions, 10 skills, 4 bases, 2 serveurs MCP, 1 adaptateur) |
| Socle V0.1 | `fygo release-check` : voir « Vérifications finales » |

## Ce qui est simulé [S]

- **Fournisseurs distants** (OpenAI, Anthropic, Gemini, Mistral…) : aucun n'est branché. Un faux
  service local (`fygo/simprovider.py`) répond « [SIMULATION] … » avec des prix fictifs.
- **Escalade vers un modèle distant, coûts d'API** : démontrés seulement avec ce faux service
  (`fygo hybrid-demo` : neuf appels sur les cinq modes ; blocage au plafond, repli local).
- Le gestionnaire de budgets lui-même est réel (réservation atomique vérifiée avec 12 fils concurrents),
  mais il n'a jamais compté un euro réel. Les lignes de démonstration du grand livre portent `simulated = 1`.

## Ce qui ne marche pas encore

1. **Qualité des livrables multi-agents.** Missions n°12 (LoRA contre QLoRA) et n°13 (grand défi,
   681 s, 51 appels de modèle) : toute la chaîne s'exécute, mais le rapport final ne reprend pas les
   renvois exacts fournis par le documentaliste, et la n°13 décrit une méthode en partie inventée
   (« nous avons exécuté llama-bench »). Le relecteur indépendant les a rejetées deux fois chacune :
   état « à relire ». Les chiffres locaux cités dans la n°13 sont justes. C'est la raison du mot « préversion ».
2. **Grand défi incomplet** : pas d'escalade (même simulée) à l'intérieur de la mission, pas d'outil
   MCP utilisé dans la n°13 (prouvé séparément par la n°14).
3. L'anonymisation ne reconnaît pas les noms propres.
4. La sélection automatique des skills n'a été réglée que sur cinq objectifs.
5. La délibération n'a été exécutée qu'une fois : son apport n'est pas mesuré.

## Expériences

| Expérience | Résultat |
|---|---|
| RAG avec / sans | réussie : +14 réponses exactes sur 28 |
| sqlite-vec | 9 fois plus rapide que le balayage Python, **non retenu** (le reclassement domine) |
| Entraînement LoRA CPU + conversion GGUF | réussie |
| Mission n°12 | échec utile : a révélé que le Guardian d'une mission n'héritait ni des bases, ni des skills, ni de MCP (corrigé, testé) |
| Mission n°13 (grand défi) | exécution complète, livrable rejeté |
| Mission n°14 (MCP externe) | réussie |
| Planification d'une évaluation longue de nuit par minuterie | **refusée par le contrôle d'autorisations** de Claude Code ; non contournée, non relancée |
| QLoRA, Unsloth, GraphRAG, LightRAG | non essayés (CUDA requis ou coût d'indexation) : docs/DISCOVERY.md |

## Composants intégrés ou installés (tous dans l'espace utilisateur)

Qwen3-Reranker-0.6B (Apache-2.0) · serveurs MCP `time` et `git` (MIT) · PyTorch CPU, Transformers, PEFT
(BSD / Apache-2.0) · SmolLM2-360M (Apache-2.0) · sources de llama.cpp b12418 pour la conversion (MIT) ·
sqlite-vec (essai). Détail, tailles et commande de suppression : docs/INSTALLATIONS.md, docs/LICENSES.md.
Évaluation de 24 composants (LangGraph, LiteLLM, Qdrant, DSPy…) : docs/DISCOVERY.md.

## Décisions prises (ADR-044 à 050, docs/DECISIONS.md)

RAG dans SQLite plutôt qu'une base vectorielle externe · format ouvert Agent Skills, un skill ne donne jamais
de droit · pipelines déclaratifs · serveurs MCP isolés, en liste blanche, épinglés par empreinte · un modèle
distant ne passe jamais par le routage ordinaire et jamais sur un appel confidentiel · mode livré `local-only`,
budget 0 € · LoRA hors noyau, sur CPU, sans présumer de CUDA.

## Ressources consommées (16/11, 17 h à 23 h)

- Modèles locaux : 535 appels, 2,7 millions de jetons lus, 0,36 million générés, environ 103 minutes de calcul GPU.
- Entraînement LoRA : 557 s sur 16 fils CPU, environ 8 Go de RAM.
- Disque : `~/models` 94 Go, `~/upstream` 5,5 Go, `~/experiments` 1,4 Go ; 1,7 To libres.
- À 22 h 53 : RAM 15/30 Gio, swap 2/7 Gio, CPU 58 °C, GPU 55 °C. Aucun incident de stabilité.
- Dépense : 0 €. Réseau sortant : téléchargements publics (PyPI, Hugging Face, GitHub, PyTorch), recherches
  web des agents par SearXNG, relevés des API publiques GitHub et Hugging Face ; aucune donnée du projet envoyée.

## Risques

- `models_max = 4` (reclassement + embeddings + deux modèles) : le swap est à 2 Gio ; effet sous charge non mesuré.
- Le contrôle d'injection MCP repose sur des motifs : la vraie protection est la liste blanche et l'isolation.
- Le corpus de démonstration est sous licences variées : usage local seulement, non redistribué.
- Jamais fait : redémarrage de la machine, usage prolongé, regard humain sur l'interface.

## Décisions qui vous reviennent

1. Promouvoir ou non `discovery-score` et `tools-by-role` (`python3 -m fygo evolve promote <nom> --approve`).
2. Brancher ou non un fournisseur distant réel, et avec quel budget (aujourd'hui : aucun, 0 €).
3. FYGO Creative (directive reçue pendant la nuit) : l'étude est faite (docs/CREATIVE.md) ; rien n'est
   installé. Voir « Extension Creative » ci-dessous si une section a été ajoutée après 23 h.
4. Relancer ou non une évaluation longue de nuit (refusée par le contrôle d'autorisations quand je l'ai planifiée).
5. Regarder le dashboard et un livrable de mission.

## Prochaines étapes proposées

docs/NEXT_STEPS.md : d'abord la qualité des rapports de mission, puis le démonstrateur image, puis les
métriques RAG plus fines. Feuille de route : docs/ROADMAP.md.

## Vérifications finales

Exécutées le 16/11 à 23 h 01, hors bac à sable, sur la machine réelle :

- `python3 -m unittest discover -s tests -t .` : 82 tests verts (ils ne valent pas preuve de fonctionnement ; les preuves sont ci-dessus).
- `python3 -m fygo release-check` : **les dix critères de la V0.1 sont verts** (services, diagnostic, écoute locale seulement, aucun dépôt distant, arbre propre).
- Sauvegarde `~/backups/fygo-20261116-230112.db`, contrôle d'intégrité SQLite « ok ». Sauvegarde de la V0.1 conservée : `fygo-20261116-183513.db`.
- Étiquette Git locale `fygo-os-v0.2-pre`. Retour arrière : docs/ROLLBACK.md, « Revenir de la V0.2 à la V0.1 ».

## Extension Creative et suites (ajout du 17/11 à 3 h 30, après l'étiquette `fygo-os-v0.2-pre`)

La session a été suspendue de 23 h 10 à 3 h 20 (quota d'utilisation de l'agent) ; aucun traitement n'a tourné pendant ce temps.

- **Qualité des rapports de mission, une correction mesurée** : les notes transmises au rédacteur étaient coupées par la
  fin, donc sans les extraits du documentaliste. Corrigé. Grand défi rejoué (mission n°16) : **38 renvois** dans le rapport
  contre 0, et une rubrique honnête « ce qui n'a pas été fait ». Le relecteur le rejette encore (vérification indépendante
  jugée insuffisante) : progrès réel, problème non clos. La mission n°15 a été interrompue par moi (premier correctif
  défectueux, attrapé par le test).
- **FYGO Creative [T]** : première image générée en local (Z-Image Turbo, 1024 × 1024, 34,5 s, regardée : conforme) ;
  mission n°17 où l'orchestrateur confie l'image à un rôle « créateur » puis fait rédiger la fiche de provenance
  (relecture OK) ; une vidéo courte (Wan 2.1 1.3B, 33 images, 102 s) techniquement réussie mais de **qualité limitée**
  (presque immobile, stries). Tout le reste de Creative est planifié : docs/CREATIVE.md, section 6.
- Refus du contrôle d'autorisations : lecture directe des compteurs de mémoire du pilote GPU. Non contourné ; la mémoire
  GPU pendant une génération n'est donc pas mesurée.
- Nouveaux éléments à relire par vous : licences des poids multimédias (docs/LICENSES.md) ; `var/creative/phare-1.png`
  et `voilier-1.webm`.
- **Dernière mesure (3 h 50)** : grand défi rejoué une troisième fois (mission n°18) avec le rétablissement automatique des
  renvois : 12 renvois exacts, plus aucun préfixe faux, mais toujours rejeté (quatre recommandations au lieu de trois,
  fichier mal nommé ; le relecteur s'est lui-même trompé sur un extrait). J'arrête d'itérer : quatre missions de ce type,
  quatre rejets. **Les missions multi-agents longues ne produisent pas encore un livrable fiable sans relecture humaine.**
  Bilan des missions de la nuit : n°14 (MCP) et n°17 (image) réussies ; n°12, 13, 16, 18 à relire ; n°15 interrompue par moi.

## Interface conversationnelle RAG (ajout du 17/11 à 8 h 55, directive complémentaire reçue à 7 h)

- **Recommandation** : Open WebUI (un seul conteneur, RAG interne désactivable, affiche les sources reçues) plutôt que
  LibreChat (cinq à six services, MongoDB, RAG propre qui ferait doublon). Comparaison complète : docs/CHAT.md.
- **Prototype [T]** : Open WebUI v0.13.3 en conteneur sans privilège sur 127.0.0.1:8092, relié au RAG existant par un
  adaptateur hors noyau (`chat/adapter.py`, 127.0.0.1:8091). Aucune réindexation, aucune ligne de `fygo/` modifiée,
  clé du routeur non exposée, bases visibles selon le rôle `chat`.
- **Validation réelle [T]**, 31 questions à travers l'interface : 26 réponses exactes sur 28 (le RAG du noyau : 25 sur le
  même passage, 27 sur les deux précédents), 47 liens de source sur 47 fidèles à l'extrait en base, aucune source d'une autre
  base, 4,2 s par réponse en médiane, 0,35 Go de RAM pour le conteneur, mémoire GPU inchangée. Huit captures dans `docs/img/chat/`.
- **Non fait** : mise en service (prototype arrêté, compte d'essai effacé — c'est votre décision) ; cases à cocher pour
  choisir plusieurs bases (on écrit `@base1 @base2`) ; ajout de documents, agents, recherche web et Creative depuis le chat.
- **À savoir** : la licence d'Open WebUI interdit de retirer sa marque au-delà de 50 utilisateurs ; tant qu'aucun compte
  n'existe, le premier visiteur local de l'interface en devient administrateur.
