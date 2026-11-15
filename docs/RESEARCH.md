# RESEARCH — veille et sélection de composants

Statut : préliminaire (2026-11-15). Recherche web uniquement ; rien n'a été mesuré sur
cette machine. Les chiffres cités viennent de tiers et sont à reproduire localement.

## Backend d'inférence sur Strix Halo

- llama.cpp (MIT) est la base commune ; deux backends GPU pertinents : Vulkan et ROCm/HIP.
- Phoronix (2026, via Lemonade) : Vulkan reste régulièrement devant ROCm.
- Fil Level1Techs : ROCm ~2,3× plus rapide que Vulkan à contexte vide (46 contre 32 t/s),
  écart réduit à ~1,3× à contexte plein, Vulkan plus stable à contexte plein.
- Autres mesures tierces (méthodologie incertaine) : ROCm devant sur Qwen3-30B-A3B.
- Conclusion provisoire : compiler les deux, mesurer avec `llama-bench` au contexte visé ;
  Vulkan par défaut tant que les mesures locales ne disent pas autre chose.

Sources :
https://www.phoronix.com/review/lemonade-vulkan-rocm/2 ·
https://forum.level1techs.com/t/strix-halo-llm-inference-notes/249466/9 ·
https://github.com/ggml-org/llama.cpp/discussions/10879 ·
https://github.com/ggml-org/llama.cpp/discussions/15021 ·
https://github.com/visorcraft/strix-halo-llm-perf ·
https://slb350.github.io/strix-benchmarks/

## Modèles candidats pour 96 Gio de VRAM

Les classements trouvés sont en grande partie du contenu SEO peu fiable. À vérifier sur
Hugging Face (taille réelle du GGUF, licence) avant tout téléchargement.

- Classe rapide : MoE ~30–35B avec ~3B actifs (famille Qwen « A3B »), quantification Q4–Q6.
- Classe qualité : MoE ~120B (gpt-oss-120b, ≥ 80 Gio annoncés ; Qwen 122B-A10B Q4 ≈ 79 Gio,
  « serré » dans 96 Gio une fois le contexte compté).
- Les deux classes ne tiennent pas ensemble avec un grand contexte : il faudra un
  chargement à la demande (échange de modèles) plutôt qu'une cohabitation permanente.

Sources :
https://codersera.com/blog/amd-strix-halo-ryzen-ai-max-local-llm-setup-2026/ ·
https://discourse.nixos.org/t/how-to-llama-on-amd-strix-halo/74363?page=2 ·
https://community.frame.work/t/choosing-a-framework-desktop-for-local-ai-32gb-64gb-and-128gb/84573.md

## Composants à évaluer (non encore étudiés en détail)

| Besoin | Candidats | Licence (à revérifier) | Remarque |
|---|---|---|---|
| Échange de modèles | mode routeur de llama-server, llama-swap | MIT | éviter un service de plus si llama-server suffit |
| Passerelle multi-modèles | LiteLLM, routeur maison minimal | MIT | épingler les versions et vérifier les empreintes |
| Graphes d'agents | LangGraph, boucle maison | MIT | ne l'adopter que si la boucle simple ne suffit pas |
| Vecteurs | sqlite-vec, Qdrant | Apache-2.0 / MIT | commencer embarqué |
| Recherche web | SearXNG | AGPL-3.0 | usage en service non modifié, en conteneur |
| Évaluation | promptfoo | MIT | pour la porte de promotion d'Evolution |
| Traces | Langfuse, journal SQLite | MIT (cœur) | Langfuse est lourd ; commencer par SQLite |
| Documents | Docling | MIT | plus tard |

## Blocage du bac à sable Claude Code

Problème connu sur Ubuntu 24.04+ (restriction AppArmor des espaces de noms non
privilégiés) ; pas de correctif amont confirmé. Voir SYSTEM_CHANGES.md, D-001.
https://bugs.launchpad.net/bugs/2046477

## Mise à jour — session 2 (constats directs, 2026-11-15)

- llama.cpp publie des binaires Ubuntu précompilés Vulkan **et ROCm 10.0** à chaque build
  (b12418 utilisé) : la compilation locale n'est pas nécessaire.
- llama-server possède un mode routeur (`--models-preset`, `--models-max`,
  `--models-memory-margin`, `--sleep-idle-seconds`) : il couvre le besoin d'échange de
  modèles ; llama-swap et LiteLLM sont écartés à ce stade (ADR-003).
- Modèles observés sur Hugging Face (par téléchargements) : Qwen3.6-35B-A3B et sa variante
  MTP, Qwen3.8-27B (dense), Qwen3.8-Flash-Next, gpt-oss-20b/120b. Pas de petit Qwen3.8
  officiel : seulement des distillations tierces, écartées.
- Pistes non explorées, à évaluer : variantes « MTP » des GGUF Qwen (prédiction
  multi-jetons, gain de débit possible), décodage spéculatif de llama-server
  (`--spec-draft-*`, fichiers `eagle3-*` du dépôt gpt-oss), `ggml-rpc-server` pour le
  calcul réparti, Lemonade comme alternative au routeur.
- La veille automatique (`fygo discover`) fonctionne mais la recherche GitHub par mots-clés
  ramène beaucoup de bruit ; résultats stockés en mémoire (type `discovery`).

## Mise à jour — session 3 (nuit du 15 au 16 novembre 2026)

Constats directs, puis recoupés par une recherche (via le SearXNG local ; sources
externes non fiables par principe, citées comme indices, pas comme preuves) :

- **Emplacements parallèles et contexte.** Mesuré ici : `n_slots = 4`, `kv_unified = true`
  → les conversations se partagent `ctx-size`. Recoupé : discussion ggml-org/llama.cpp
  n°22658 et fil r/LocalLLaMA « How do parallel requests share context size ». Choix : `parallel = 1`.
- **Appel d'outil coupé par la limite de sortie.** Mesuré ici (mission n°5). Recoupé :
  tickets ggml-org/llama.cpp n°22072 et n°25510 (le serveur répond 500 au lieu d'un
  message exploitable). Pas de correctif amont repéré : le rattrapage est de notre côté.
- **SearXNG** retenu pour la recherche (métamoteur auto-hébergé, API JSON, image
  officielle) ; AGPL-3.0, donc service séparé uniquement.
- **MCP** : transport stdio, un message JSON-RPC par ligne ; implémenté sans SDK.

À étudier ensuite (non fait) : décodage spéculatif / modèle brouillon pour gpt-oss-120b ;
diffusion SSE réelle dans la passerelle ; extraction de texte plus propre que les
expressions régulières pour `web_fetch` ; serveur MCP en HTTP local pour plusieurs clients.
