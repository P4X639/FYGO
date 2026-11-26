# Mission n° 36 — à relire

> compare llama.cpp with Vulkan and with ROCm on Strix Halo, using inference-locale and fygo-docs bases; produce comparaison.md with a table and citations

Durée : 1118 s

## Étapes

- 1. researcher — faite : Search the Web for recent benchmarks and articles comparing llama.cpp using Vulkan versus ROCm on an AMD Strix Halo (Ryzen AI Max+ 395, Radeon 8060S, 128 GB unified memory). Gather performance metrics
- 2. librarian — faite : Query the "defi-inference" knowledge base for llama.cpp documentation, ROCm integration notes, Lemonade usage, quantization techniques, speculative decoding, key‑value cache management, and the BENCHM
- 3. analyst — faite : Parse the collected data, compute comparative metrics (e.g., tokens per second, latency per token, memory footprint) for each configuration (Vulkan, ROCm, any hybrid setups). Store results in a struct
- 4. expert — faite : Interpret the computed metrics, highlight which backend performs best under which conditions, and note any caveats or trade‑offs (e.g., precision, stability, ease of deployment).
- 5. developer — faite : Generate the final `comparaison.md` file containing a clear table of results, concise explanations, and proper citations for every data point. Ensure the markdown is ready for inclusion in the FYGO OS
- 6. verifier — faite : Cross‑check all numeric claims in the table against the sources retrieved by the researcher and librarian to confirm accuracy.

## Contrôles automatiques

- ? livrable : aucun nom de fichier reconnu dans la consigne ; textes produits contrôlés : comparaison.md, strx_halo_benchmarks_analysis.md
- ✔ renvois réels : comparaison.md : 14 renvoi(s) de base, tous désignent un extrait existant
- ✔ renvois fournis : comparaison.md : chaque renvoi a été fourni par kb_search
- ✔ renvois réels : strx_halo_benchmarks_analysis.md : 2 renvoi(s) de base, tous désignent un extrait existant
- ✔ renvois fournis : strx_halo_benchmarks_analysis.md : chaque renvoi a été fourni par kb_search
- ✘ affirmations étayées : 7 phrase(s) confrontée(s) à leur extrait (gpt-oss-20b) : 3 étayée(s), 3 non étayée(s), 1 contredite(s) — « - **Génération** : Vulkan est en avance de 3,8 à 9,2 % sur les deux modèles testés . » (Extrait montre augmentation de 85‑125 %, pas 3,8‑9,2 % comme affirmé.)
- ✔ images externes : aucune image externe dans les livrables
- ✔ chiffres retrouvés : 68 affirmation(s) chiffrée(s), toutes retrouvées dans une source (outil, extrait, données, consigne)

## Affirmations chiffrées

[texte retiré par précaution]

## Outils et droits

- appels : 56 (ok : 49, error : 4, denied : 3)
- refus du Guardian : 3
- boucles détectées : 0
- délais d'étape dépassés : 0
- reprises : 0 (bloquées : 0, fichiers partiels supprimés : 0)
- liste blanche : {"analyst": ["exec", "kb", "mcp", "read", "write"], "developer": ["exec", "kb", "memory", "read", "write"], "expert": ["kb", "memory", "read"], "librarian": ["kb", "memory", "read"], "researcher": ["kb", "mcp", "memory", "net", "read"], "reviewer": ["kb", "mcp", "memory", "read"], "verifier": ["kb", "mcp", "net", "read"]}

## Livrables

- comparaison.md (2129 octets, sha256 8be4603e4244e0da)
- strx_halo_benchmarks_analysis.md (1793 octets, sha256 f3fd555bfdb6d6ae)

_« terminée » exige : chaque étape du plan validée, aucune étape en échec, livrables demandés présents et non vides, aucun contrôle bloquant (dont chaque nombre affirmé retrouvé dans une source), avis favorable du relecteur. Une étape exécutée n'est pas un résultat vérifié._
