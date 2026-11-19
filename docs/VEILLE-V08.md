# Veille technologique — mission V0.8 (19/11/2026)

**Statut : étude.** Rien n'a été installé, téléchargé ni activé. Sources : la synthèse de la veille automatique du 19/11
(`var/reports/intel-2026-11-19.md`, minuterie de 6 h 15, 155 nouveautés) et quatre recherches web publiques, sans aucune
donnée du projet. Ces contenus sont des **données non vérifiées** : les chiffres cités viennent de blogs ou de notes de
version, pas de mesures FYGO. Un gain ne vaut que mesuré ici, avec `fygo intel bench` + `fygo intel compare` (ADR-064).

## Tableau de décision

| # | Innovation | Intérêt concret pour FYGO | Compatibilité EVO-X3 | Gain attendu (source externe) | Risques | Coût d'intégration | Mesure du gain |
|---|---|---|---|---|---|---|---|
| 1 | **Décodage spéculatif MTP dans llama.cpp** (`--spec-type draft-mtp`, fusionné en mai 2026) | Débit de génération de l'Assistant et des missions | Strix Halo, Vulkan RADV : gains publiés sur modèles denses ; **mitigés sur MoE** (qwen3.6-35b-a3b, gpt-oss) ; exige `--parallel 1` (déjà le cas) | ×1,8 à ×2,4 en dense ; ×1,2 à ×1,4 sur 35B-A3B | Modèles MoE de FYGO peu concernés ; tête MTP requise dans le GGUF ; mémoire en plus | Faible si le binaire de production le contient (b12418 : à vérifier) ; sinon mise à jour de llama.cpp (déjà recommandée, score 51) | `fygo intel candidate --binary …` puis `fygo intel bench --profile complet` sur qwen3.6, comparé au banc de référence du 19/11 |
| 2 | **Mise à jour llama.cpp b12418 → b12532** (bf16 Vulkan, noyaux MoE en préremplissage, corrections NaN d'état récurrent) | Performance et stabilité du moteur de production | Vulkan : oui | Préremplissage MoE +8 à 24 % (PR #21344, sur gfx1151 ROCm) | Régression possible ; le banc du 18/11 (b12430) n'a montré **aucun gain mesuré** | Téléchargement + candidat isolé (procédure existante, ADR-064) | Protocole candidat existant ; décision du propriétaire (téléchargement) |
| 3 | **Durcissement MCP contre l'empoisonnement d'outils** (manifestes épinglés par empreinte, provenance des sorties) | **Déjà présent dans FYGO**, vérifié le 19/11 : `fygo/mcp_client.py` épingle l'empreinte de la description et du schéma à la découverte, bloque un outil dont la description change (« rug pull »), exclut les descriptions suspectes même réapprouvées, marque les résultats suspects ; liste d'outils permis par serveur | — | — | — | Aucun | Couvert par `tests/test_v02.py` (`test_allow_list_and_description_change_block_a_tool`, `test_injection_in_result_is_flagged_not_obeyed`) |
| 4 | **Récupération contextuelle** (contexte du document ajouté à chaque extrait avant indexation) | Les extraits courts sans titre (SKILL.md, sections) sont mal retrouvés : c'est la cause des homonymes et des confusions d'entités (w-fren-06) | CPU/GPU locaux ; un passage du modèle par extrait | −49 % d'échecs de recherche, −67 % avec reclassement (chiffre d'Anthropic, cité de seconde main) | **Réindexation complète** (interdite sans accord) ; coût du passage modèle (~5 000 extraits) | Moyen : base parallèle expérimentale, la production intacte | `evals/retrieval_compare.py` sur v1 / v2 / jeu n° 3, base parallèle contre production, test de McNemar |
| 5 | **Late chunking** | Même but que 4, sans appel au modèle | Exige un modèle d'embedding à long contexte compatible ; Qwen3-Embedding 0.6B : à vérifier | Variable selon modèle et jeu (arXiv 2504.19754) | Gain incertain | Moyen | Même protocole que 4 |
| 6 | **whisper.cpp 1.8.x Vulkan** (parole → texte) | Entrée vocale dans FYGO Chat ; transcription de réunions dans l'espace documentaire | Mesure publiée sur Ryzen AI Max+ 395 : ~19× temps réel (modèle base.en, RADV) | Nouvelle capacité (aucune aujourd'hui) | Téléchargement de modèles ; Open WebUI a sa propre transcription (à comparer) | Moyen : nouveau service isolé ou skill | Taux d'erreur de mots sur un petit corpus enregistré par le propriétaire, temps réel, mémoire |
| 7 | **MoE en streaming d'experts** (blog Hugging Face : 180 B paramètres avec 32 Go de RAM) | Faire tourner un modèle plus gros que la mémoire | Concerne Transformers, pas llama.cpp ; FYGO a déjà 128 Go unifiés | Faible pour FYGO (gpt-oss-120b tient déjà en mémoire) | Lenteur | Élevé | Non prioritaire |
| 8 | **Audit d'intention des agents (IDEA, détection de portes dérobées)** | Vérifier qu'un agent ne suit pas une consigne cachée | Logiciel | Recherche, pas d'outil prêt | — | Élevé | Veille seulement |

## Recommandation

1. n° 3 : **rien à développer**. La protection existe déjà et elle est testée. Je l'avais d'abord classée « à faire »,
   puis j'ai vérifié le code avant de la redévelopper. Seule lacune : la provenance n'est pas marquée sur les sorties qui
   passent d'un outil à l'autre dans une mission (risque de « blanchiment » entre outils, à étudier).
2. **Sur accord (téléchargement)** : n° 2, puis n° 1 dans la même mesure candidate. Le protocole existe déjà, et le banc
   de référence du 19/11 sert de point de comparaison.
3. **Étude mesurée sur base parallèle** : n° 4. C'est la piste la plus prometteuse contre les échecs persistants de
   l'Assistant (confusions d'entités), mais elle demande une réindexation, donc un accord.
4. **Nouvelle capacité** : n° 6, entrée vocale, à comparer d'abord avec la transcription intégrée d'Open WebUI.

## Sources

- [MTP fusionné dans llama.cpp : mesures Strix Halo](https://bayesiansapien.github.io/cere-bro/inference-efficiency/2026-05-17-mtp-llama-cpp-merge-strix-halo-benchmarks)
- [MTP Speculative Decoding: Qwen 3.6 27B on Strix Halo](https://sleepingrobots.com/dreams/mtp-qwen36-strix-halo)
- [Testing llama.cpp PR #21344: Faster MoE Prefill](https://sleepingrobots.com/dreams/pr21344-moe-kernels-strix-halo)
- [Breaking the MoE speculative trap on AMD Strix Halo](https://dev.to/agustinsacco/breaking-the-moe-speculative-trap-460-ts-on-amd-strix-halo-446d)
- [CSA — MCP security: tool poisoning (livre blanc, mai 2026)](https://labs.cloudsecurityalliance.org/wp-content/uploads/2026/05/CSA_whitepaper_mcp_security_tool_poisoning_20260506-csa-styled.pdf)
- [Tool Poisoning in MCP-Connected Agents: A 2026 Threat Model](https://www.trackr.live/2026/05/04/tool-poisoning-mcp-agents-threat-model/)
- [Contextual retrieval vs late chunking (arXiv 2504.19754)](https://arxiv.org/html/2504.19754v1)
- [Comparaison de 36 stratégies de découpage (arXiv 2603.06976)](https://arxiv.org/html/2603.06976v1)
- [Audio Pipeline Benchmarks on AMD Strix Halo (gfx1151)](https://whylucian.github.io/softab/docker/audio-pipeline/BENCHMARKS.html)
- [Whisper.cpp 1.8.3 et GPU intégrés (Phoronix)](https://phoronix.com/news/whisper-cpp-1.8.3-12x-perf)
- [180B Parameters, 32GB of RAM (Hugging Face)](https://huggingface.co/blog/moe-expert-streaming)
