# Mission n° 41 — à relire

> Ecrire quantification.md à partir de la base inference-locale, expliquant les formats de quantification GGUF (Q4_K_M, Q8_0…) et leurs compromis, avec renvois.

Durée : 620 s

## Étapes

- 1. researcher — faite : Search the web for documentation and articles on GGUF quantization formats (e.g., Q4_K_M, Q8_0, Q5_K_S, etc.), collecting details on memory footprint, inference speed, and typical use‑case trade‑offs.
- 2. librarian — faite : Query the inference‑locale knowledge base for all available GGUF quantization entries, extracting the exact numeric values (memory usage, FLOPs, latency) and their units, along with the reference exce
- 3. developer — faite : Compose quantification.md: structure the document with an introduction, a table of formats, sections explaining each format’s compression ratio, precision, and performance impact, and embed the citati
- 4. verifier — faite : Independently cross‑check all numeric claims (memory, latency, throughput) from steps 1 and 2 against external authoritative sources (e.g., official GGUF docs, benchmark papers). Flag any discrepancie
- 5. expert — faite : Provide a concise technical assessment of the trade‑offs between the listed GGUF formats, focusing on suitability for an AMD Strix Halo (Ryzen AI Max+ 395, Radeon 8060S, 128 GB unified memory) and non

## Contrôles automatiques

- ? livrable : aucun nom de fichier reconnu dans la consigne ; textes produits contrôlés : quantification.md
- ✔ renvois réels : quantification.md : 3 renvoi(s) de base, tous désignent un extrait existant
- ✔ renvois fournis : quantification.md : chaque renvoi a été fourni par kb_search
- ✔ bases demandées : quantification.md : renvois tous dans inference-locale
- ✔ affirmations étayées : 3 phrase(s) confrontée(s) à leur extrait (gpt-oss-20b) : 2 étayée(s), 1 non étayée(s), 0 contredite(s)
- ✔ images externes : aucune image externe dans les livrables
- ✔ chiffres retrouvés : 12 affirmation(s) chiffrée(s), toutes retrouvées dans une source (outil, extrait, données, consigne)

## Affirmations chiffrées

| Fichier | Nombre | Statut | Source |
|---|---|---|---|
| quantification.md | 16 | retrouvé | web_search n° 1 |
| quantification.md | 4.8 | retrouvé | web_fetch n° 3 |
| quantification.md | 5.7 | retrouvé | web_fetch n° 3 |
| quantification.md | 6.6 | retrouvé | web_fetch n° 3 |
| quantification.md | 8.5 | retrouvé | web_fetch n° 3 |
| quantification.md | 4.5 | retrouvé | web_fetch n° 3 |
| quantification.md | 4.3 | retrouvé | web_fetch n° 13 |
| quantification.md | 6.6 | retrouvé | web_fetch n° 3 |
| quantification.md | 4.5 | retrouvé | web_fetch n° 3 |
| quantification.md | 2 | retrouvé | web_search n° 1 |
| quantification.md | 4.3 | retrouvé | web_fetch n° 13 |
| quantification.md | 2 | retrouvé | web_search n° 1 |

## Outils et droits

- appels : 32 (ok : 31, denied : 1)
- refus du Guardian : 1
- boucles détectées : 0
- délais d'étape dépassés : 0
- reprises : 1 (bloquées : 0, fichiers partiels supprimés : 0)
- liste blanche : {"developer": ["exec", "kb", "memory", "read", "write"], "expert": ["kb", "memory", "read"], "librarian": ["kb", "memory", "read"], "researcher": ["kb", "mcp", "memory", "net", "read"], "reviewer": ["kb", "mcp", "memory", "read"], "verifier": ["kb", "mcp", "net", "read"]}

## Livrables

- quantification.md (4217 octets, sha256 c589beda764ddb86)

_« terminée » exige : chaque étape du plan validée, aucune étape en échec, livrables demandés présents et non vides, aucun contrôle bloquant (dont chaque nombre affirmé retrouvé dans une source), avis favorable du relecteur. Une étape exécutée n'est pas un résultat vérifié._
