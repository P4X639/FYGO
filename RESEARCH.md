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
