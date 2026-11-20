# FYGO Creative — édition progressive d'une image (V0.10, branche `v010-creative`)

État au 2026-11-20. **Expérimental** (inpainting, variante, agrandissement, outpainting : **mesurés en réel** ; chat : testé
unitairement + chemin Guardian réel), développé dans le clone `~/experiments/fygo-v010-creative`, non déployé en production.
Ce document distingue partout : **mesuré ici** (exécuté sur la machine, fichiers à l'appui), **testé unitairement** (moteur
factice), **documenté par le projet amont** (non vérifié ici), **proposé** (rien d'installé).

## 0. Le constat et la réponse

Dans FYGO Chat, « ajoute des fleurs » sur l'image précédente a déclenché une **nouvelle** génération texte → image : le mouton,
le cadrage et la composition étaient perdus. Cause : FYGO ne savait faire que `txt2img` ; l'outil `image_propose` était le seul
disponible, et le modèle de langage l'a utilisé.

Réponse V0.10, **avec les seuls composants déjà installés** (stable-diffusion.cpp `master-1106-532d2c1`, Z-Image Turbo Q4_K) :

- un **projet d'édition** par image : `v0` = original copié et mis en lecture seule, puis `v1`, `v2`… chacune avec son parent,
  son opération, sa consigne, son masque, sa graine, sa force, son modèle, ses empreintes et sa durée (`history.json`) ;
- quatre opérations réelles : **inpainting masqué**, **variante image → image**, **outpainting**, **agrandissement** (Lanczos +
  raffinement — pas une super-résolution IA) ;
- une page **avant / après** statique (`compare.html`) et des planches PNG ;
- `python3 -m fygo creative start|edit|history` ;
- un outil Guardian `media_edit` (risque `media`) et un outil de chat `media_edit` **désactivé par défaut** qui, quand la demande
  porte sur l'image précédente, **propose une modification** de cette image (original conservé), confirmée par « oui ».

Ce qui reste hors de portée sans nouveau modèle : l'**édition guidée par instructions** (« remplace le mouton par une chèvre »,
« change l'heure du jour » en conservant tout le reste) — voir § 2 et § 8 (décision du propriétaire).

## 1. Ce que sait faire le moteur installé (lu dans `sd-cli --help`, version installée)

| Fonction | Option de `sd-cli` | Utilisable avec Z-Image Turbo ? |
|---|---|---|
| image → image | `-i/--init-img`, `--strength` (0 à 1, défaut 0,75) | **oui, mesuré** |
| inpainting avec masque | `--mask` (PNG ; **blanc = régénéré, noir = conservé** — vérifié ici) | **oui, mesuré** (img2img masqué : le modèle n'est pas un modèle d'inpainting dédié) |
| outpainting | pas d'option dédiée ; `--image-preprocess fit-pad` cale l'image d'entrée **mais impose la même géométrie au masque** (« mask geometry conflicts with init ») | **oui** : FYGO prépare lui-même la toile agrandie (PNG, stdlib), puis inpainting masqué de la bande |
| agrandissement « hires fix » | `--hires`, `--hires-upscaler Lanczos|Latent…` | prévu pour txt2img (2ᵉ passe) ; pour une image existante FYGO fait l'équivalent : Lanczos (`--image-preprocess …filter=lanczos`) + img2img à faible force |
| super-résolution ESRGAN | `-M upscale --upscale-model …` | **non : aucun modèle ESRGAN installé** (proposition § 8) |
| édition par instructions / images de référence | `-r/--ref-image`, `--ref-image-args`, `--llm_vision` | **non** : Z-Image Turbo n'est pas un modèle d'édition ; nécessite Qwen-Image-Edit, FLUX.2 klein ou FLUX.1 Kontext (§ 2) |
| ControlNet (contours, profondeur, pose) | `--control-net`, `--control-image`, `--control-type` | non : aucun ControlNet compatible installé |
| ADetailer (retouche automatique des visages) | `-M adetailer`, `--ad-model` | non : modèle de détection absent |
| formats d'entrée | PNG, JPEG (via stb_image) ; WebP (libwebp livrée) | FYGO accepte PNG, JPEG, WebP **reconnus par leur contenu** ; masques PNG |

## 2. Étude comparative

Licences : **du code** et **des poids**, relevées sur les fiches publiques le 20/11 (à relire avant tout téléchargement). « AMD »
= Radeon 8060S (gfx1151), Linux, mémoire unifiée.

| Besoin | Voie | Moteur | Modèle (poids) | Licence code / poids | Taille à télécharger | Mémoire | AMD Vulkan / ROCm | Latence | Qualité attendue | État ici |
|---|---|---|---|---|---|---|---|---|---|---|
| texte → image | diffusion | sd.cpp | Z-Image Turbo Q4_K + Qwen3-4B + VAE FLUX | MIT / Apache-2.0 | (installé, 6,7 Go) | ≈ 4 Gio VRAM + 6 Gio GTT (mesuré § 5) | **Vulkan mesuré** | 32–34 s à 832×1216 | bonne | **opérationnel** |
| image → image (variante) | img2img | sd.cpp | Z-Image Turbo | idem | 0 | idem | **Vulkan mesuré** | 18 s (0,3) à 23 s (0,5) | sujet conservé à force ≤ 0,5 ; recomposé au-delà | **mesuré** |
| inpainting avec masque | img2img masqué | sd.cpp | Z-Image Turbo | idem | 0 | idem | **Vulkan mesuré** | 32–34 s | bonne sur une bande (fleurs) ; couture invisible ici | **mesuré** |
| inpainting dédié | modèle « inpaint » (canal masque) | sd.cpp, ComfyUI | SDXL Inpainting 0.1 / FLUX.1 Fill dev | MIT / OpenRAIL++-M ; **FLUX.1 Fill dev : non commerciale** | 6,9 Go / 12–24 Go | 8–24 Gio | sd.cpp Vulkan : documenté | 20–60 s (estimé) | meilleure cohérence aux bords d'objets | proposé, **non prioritaire** (le masqué suffit ici) |
| outpainting | toile agrandie + masque | sd.cpp | Z-Image Turbo | idem | 0 | idem | **Vulkan mesuré** | 39–44 s | inégale : bonne vers le haut (ciel), médiocre sur le côté (couture, horizon non prolongé) | **mesuré** |
| édition par instructions | édition à référence | sd.cpp (`-r`) | **FLUX.2 klein 4B** (distillé, 4 pas) | MIT / **Apache-2.0** | GGUF Q4_K_M 2,6 Go (Q8_0 4,3 Go) + VAE FLUX.2 ≈ 0,3 Go + Qwen3-4B (**déjà installé**, à vérifier : la doc amont cite `qwen_3_4b`, base et non Instruct) | ≈ 8–13 Gio (fiche : « ~13 Go » en BF16) | sd.cpp Vulkan : documenté amont, **non vérifié** | quelques s à 30 s (4 pas, estimé) | multi-référence ; qualité d'édition à mesurer | **proposé, premier choix** (§ 8) |
| édition par instructions | édition à référence | sd.cpp (`-r`, `--model-args qwen_image_zero_cond_t=true`) | **Qwen-Image-Edit-2511** | MIT / **Apache-2.0** | GGUF Q4_K_M 12,8 Go (Q8_0 22,4 Go) + Qwen2.5-VL-7B (≈ 5–8 Go) + VAE Qwen-Image (≈ 0,25 Go) | ≈ 20–30 Gio (estimé) ; possible grâce à la mémoire unifiée | sd.cpp Vulkan : documenté amont ; ComfyUI ROCm : rapporté par des utilisateurs | 1 à 3 min (20B, estimé) | référence open source de l'édition (texte dans l'image, conservation) | proposé, **second choix** (lourd) |
| édition par instructions | édition à référence | sd.cpp / ComfyUI | FLUX.1 Kontext dev | MIT / **licence non commerciale FLUX.1 [dev]** | ≈ 7–12 Go GGUF + T5-XXL + CLIP-L | ≈ 16 Gio | documenté | ≈ 1 min | bonne | **écarté** (licence) |
| édition par instructions | — | — | Z-Image-Edit (Tongyi) | Apache-2.0 annoncée | poids **non publiés** d'après la fiche Z-Image-Turbo (« to be released ») | — | — | — | — | à surveiller (veille) |
| conservation du sujet (identité) | IP-Adapter, PuLID, PhotoMaker | sd.cpp | selon modèle de base (SD/SDXL/FLUX) | variable | 0,1–2 Go | — | documenté | — | utile pour des personnes ; peu utile ici | non prioritaire |
| conservation de la composition | ControlNet (canny, depth) | sd.cpp | ControlNet SDXL / FLUX | Apache-2.0 (code) ; poids selon base | 1,2–3,6 Go | +2–4 Gio | documenté | +20 % | garde les contours | non prioritaire (inpainting masqué conserve déjà l'extérieur du masque) |
| variantes | img2img, graines | sd.cpp | Z-Image Turbo | idem | 0 | idem | mesuré | 18–23 s | bonne | **mesuré** |
| agrandissement (sans IA) | Lanczos + img2img faible force | sd.cpp | Z-Image Turbo | idem | 0 | idem | **mesuré** | 28 s (×1,25) | net mais **réinvente** des détails ; limité par `max_pixels` (1536²) | **mesuré** |
| super-résolution IA | ESRGAN | sd.cpp `-M upscale` | Real-ESRGAN x4plus (photo) / x4plus_anime_6B | BSD-3-Clause / BSD-3-Clause | 64 Mo / 18 Mo | < 2 Gio | sd.cpp Vulkan : documenté | quelques s | fidèle (pas de réinvention), ×4 | proposé (§ 8), **petit et sans risque de licence** |
| moteur alternatif | graphe de nœuds | ComfyUI | tous les ci-dessus | GPL-3.0 / selon poids | + PyTorch ROCm (≈ 5–10 Go) | — | ROCm « TheRock » gfx1151 : rapporté, instable | — | le plus complet (masques à la main, workflows) | **non retenu maintenant** : pile Python lourde, aucun besoin que sd.cpp ne couvre |

Sources : `sd-cli --help` (binaire installé) ; documentation amont stable-diffusion.cpp (`docs/models/qwen_image_edit.md`,
`flux2.md`, `esrgan.md`, README « Image Edit Models ») ; fiches Hugging Face `black-forest-labs/FLUX.2-klein-4B` (Apache-2.0),
`unsloth/FLUX.2-klein-4B-GGUF`, `unsloth/Qwen-Image-Edit-2511-GGUF` (Apache-2.0, tailles des fichiers), `Tongyi-MAI/Z-Image-Turbo`.

### Matrice AMD (Strix Halo, Linux) pour l'édition

| Voie | État |
|---|---|
| sd.cpp Vulkan — img2img, inpainting masqué, outpainting, Lanczos + raffinement (Z-Image Turbo) | **mesuré ici** (§ 5) |
| sd.cpp Vulkan — édition à référence (`-r`) : FLUX.2 klein, Qwen-Image-Edit | documenté amont, **non vérifié** (modèles absents) |
| sd.cpp Vulkan — ESRGAN `-M upscale` | documenté amont, non vérifié (modèle absent) |
| sd.cpp ROCm | binaire amont existant ; ROCm disponible ici seulement en conteneur ; non essayé |
| ComfyUI / Diffusers sur PyTorch ROCm | rapporté par des utilisateurs de gfx1151, **ne pas présumer** |

## 3. Architecture du prototype

```
fygo creative start|edit|history          outil de chat media_edit (désactivé)        outil Guardian media_edit (agents : désactivé)
            │                                   │ proposition → « oui »                      │
            │                                   └──────────► Guardian.call(rôle, "media_edit")  (droit « media », journal)
            ▼                                                               ▼
   fygo/creative_edit.py  Editor : projet, versions, masques, history.json, compare.html, confinement des entrées
            │
            ▼
   fygo/creative.py  Creative.generate(task ∈ img2img|inpaint|outpaint|upscale, init_img, mask, strength, preprocess, protect)
            │   admission GPU (chat) · verrou « une charge lourde » · provenance (init_sha256, mask_sha256, sha256)
            ▼
   bwrap (sans réseau, /home masqué, dossier du projet seul en écriture, versions existantes remontées en LECTURE SEULE)
            ▼
   sd-cli (Vulkan) : -i vN.png [--mask vM-mask.png] --strength … [--image-preprocess …]  →  vM.png (nouveau fichier)
```

Disposition d'un projet (`var/creative/projects/<nom>/` en ligne de commande, `var/media/chat/edits/<p-…>/` depuis le chat) :

| Fichier | Rôle |
|---|---|
| `v0.png` (ou `.jpg`, `.webp`) | original, copié une fois, `chmod 0444`, empreinte vérifiée avant chaque édition |
| `vN.png` | version N ; `0444` ; jamais réécrite (refus si le nom existe) |
| `vN-mask.png` | masque utilisé (blanc = régénéré) ; `0444` |
| `history.json` | `{id, parent, op, task, prompt, seed, strength, steps, model, license, width, height, sha256, parent_sha256, mask_file, mask_sha256, mask{zone, part, rect…}, seconds, date, methode}` |
| `compare.html` | page statique avant / après / masque, chemins relatifs, aucune ressource externe |

Choix d'implémentation :

- **stdlib seulement dans `fygo/`** (AGENTS.md) : dimensions lues dans les en-têtes PNG / JPEG / WebP, masques écrits en PNG
  niveaux de gris avec `zlib`. Pillow, présent sur la machine, n'est utilisé que par l'outil de mesure
  `scripts/creative-edit-quality.py` (hors de FYGO).
- **Le moteur fait le redimensionnement** (Lanczos, `--image-preprocess`) ; **la toile d'outpainting est préparée par FYGO** :
  décodeur / encodeur PNG 8 bits minimal en stdlib (`png_read_rgb`, `write_canvas` ; 0,4 s pour 832×1216, octets identiques à
  Pillow — test `TestPngDecoder`), image parente collée sur une toile grise, enregistrée en `vN-canvas.png` (lecture seule).
  Raison : sd-cli applique au masque la géométrie de l'image d'entrée ; avec `fit-pad`, la bande ajoutée restait « à
  conserver » (premier essai, v4), et une règle propre au masque est refusée. Outpainting d'un parent JPEG / WebP : refusé
  (repartir d'une version PNG produite par FYGO).
- **Chat** : le résultat d'une modification est copié en `P-<proposition>.png` (nom contrôlé par l'adaptateur, lien signé) ;
  une modification d'une image déjà modifiée continue le même projet à partir de la bonne version (`chat_media_edited`).
  La proposition dit en clair « Modifier l'image P-… (original conservé, nouvelle version) : … », jamais « générer ».

## 4. Sécurité

| Risque | Mesure | Vérifié par |
|---|---|---|
| lecture d'un fichier arbitraire | `fygo creative start` n'accepte qu'une source dans `[creative.edit] input_roots` (chemin **résolu**, liens suivis) ; Guardian : espace de travail seul (`_path`) ; chat : seulement les images `P-…` **de ce compte** | `test_refusals_and_confinement` (chemin hors racine, lien sortant), `TestImageEditFromChat` |
| fichier piégé / faux format | format reconnu **par le contenu** (PNG, JPEG, WebP) ; taille ≤ `max_bytes` (25 Mio) ; pixels ≤ `max_pixels` (1536²) ; masque fourni : PNG aux dimensions du parent | `test_mask_and_headers`, `test_refusals_and_confinement` |
| écrasement de l'original | copie en `v0` (`0444`) ; source jamais ouverte en écriture ; sortie refusée si elle existe ; dans bwrap, toutes les versions existantes sont remontées **en lecture seule** ; empreinte de la version parente revérifiée avant chaque édition | tests + essai réel (§ 5) |
| image d'entrée hors du dossier du moteur | `Creative.generate` exige `init_img` et `mask` **dans** le dossier de sortie (seul dossier visible dans bwrap) | `test_generate_guards` |
| injection d'arguments | règles `--image-preprocess` construites par FYGO et filtrées (`[a-z_=,#0-9A-Fa-f-]+`) ; noms de projet `[a-z0-9][a-z0-9_-]{0,47}` | `test_generate_guards`, `test_refusals_and_confinement` |
| saturation GPU | même verrou et même admission que la génération (mémoire GPU libre, RAM, unités `fygo-eval*`…) | tests d'admission existants |
| présentation trompeuse | une régénération n'est jamais appelée « modification » ; l'agrandissement est étiqueté « Lanczos + raffinement, pas une super-résolution IA » dans l'historique, la réponse du chat et la page de comparaison | `test_outpaint_and_upscale_geometry` |

## 5. Mesures réelles (20/11, Radeon 8060S, Vulkan, sous `flock ~/experiments/.gpu-bench.lock`)

Moteur lancé par `fygo/creative.py` sous bwrap sans réseau ; Z-Image Turbo Q4_K, 8 pas, `--offload-to-cpu`. Mesures par
`scripts/creative-edit-bench.py` : durée totale (chargement des modèles compris, à froid à chaque appel), RSS maximal des
processus `sd-cli`, pic des compteurs globaux du pilote (`mem_info_vram_used`, `mem_info_gtt_used`) **au-dessus du niveau
mesuré juste avant** (d'autres modèles étaient chargés : niveau de base 16 puis 76 Gio de VRAM, l'écart reste stable).
Conservation : `scripts/creative-edit-quality.py` (PSNR et écart absolu moyen sur 0–255, parent → version).
Journal brut : `var/reports/creative-v010/bench.jsonl` ; qualité : `qualite-mouton.json` ; planches `planche-mouton-vN.png` ;
page `var/creative/projects/mouton/compare.html` (hors git, `var/` ignoré).

| Opération (version) | Taille | Force | Durée (s) | RSS sd-cli | Δ VRAM | Δ GTT | Conservation mesurée |
|---|---|---|---|---|---|---|---|
| texte → image (v0, référence) | 832×1216 | — | 32,0 | — | — | — | — |
| inpainting bas 30 % (v1, graine 11) | 832×1216 | 1,0 | 33,8 | 0,50 Gio | 4,17 Gio | 6,05 Gio | hors masque : **40,7 dB**, écart 1,79 ; dans le masque : 24,8 dB (régénéré) |
| inpainting bas 30 % (v6, graine 12) | 832×1216 | 1,0 | 31,9 | 0,51 | 4,14 | 6,05 | hors masque 40,4 dB, écart 1,85 |
| variante (v2, graine 21) | 832×1216 | 0,5 | 23,1 | 0,41 | 4,15 | 6,05 | image entière : 26,7 dB, écart 19,3 |
| variante (v7, graine 22) | 832×1216 | 0,5 | 22,4 | 0,41 | 4,14 | 6,05 | 26,9 dB, écart 19,1 |
| variante (v3, graine 21) | 832×1216 | 0,3 | 18,4 | 0,38 | 4,15 | 6,05 | 28,4 dB, écart 11,9 |
| outpainting droite +256 (v4, **défaut**) | 1088×1216 | 1,0 | 42,4 | 0,54 | 4,31 | 6,07 | bande ajoutée restée grise : voir ci-dessous |
| outpainting droite +256, toile FYGO (v8) | 1088×1216 | 1,0 | 43,5 | 0,54 | 4,31 | 6,07 | original : **39,3 dB**, écart 1,72 |
| outpainting haut +256, toile FYGO (v9) | 832×1472 | 1,0 | 38,9 | 0,54 | 4,25 | 6,07 | original : 35,7 dB, écart 3,28 |
| agrandissement ×1,25 (v5) | 1040×1520 | 0,3 | 27,9 | 0,43 | 5,26 | 6,05 | 28,6 dB contre le parent agrandi en Lanczos |
| chemin Guardian (`media_edit`, rôle chat), inpainting | 832×1216 | 1,0 | 31,9 | — | — | — | source intacte (empreinte), v0 en 0444, copie `P-000000000002.png`, journal Guardian « ok » |

La durée est dominée par le chargement à froid (encodeur Qwen3-4B, modèle, VAE) : la variante à 0,3 ne fait que ≈ 3 pas
de débruitage sur 8 et dure 18 s. Un serveur résident (`sd-server`, livré avec le binaire) diviserait probablement ces durées :
**non mesuré**.

### Qualité observée (images regardées)

- **Inpainting « ajoute des fleurs » (v1)** : coquelicots, boutons-d'or, marguerites dans le tiers bas ; mouton, tête, toison,
  collines et cadrage **identiques** ; aucune couture visible à la limite du masque. Les pattes, coupées par la zone, sont
  redessinées : naturelles avec la graine 11, un peu moins avec la graine 12 (pattes arrière épaissies). Bon résultat : c'est
  exactement le cas d'usage du constat.
- **Variante 0,5 (v2, v7)** : même composition, même pose ; toison et fleurs redessinées, fleurs étendues à toute la prairie.
  La lumière dorée demandée est **à peine visible** : à cette force, le modèle conserve l'éclairage. **0,3 (v3)** : quasi
  identique au parent. Pour changer l'ambiance, il faut ≥ 0,6–0,7, au prix du sujet — limite attendue de l'img2img.
- **Agrandissement ×1,25 (v5)** : fidèle et net, sans artefact ; pas de détail réellement nouveau (et il n'en faut pas).
- **Outpainting (v4)** : **défaut trouvé** — la bande ajoutée est restée grise, seule une couture de ≈ 36 px a été
  régénérée (un arbre et un second mouton coupé). Masque correct (vérifié pixel par pixel) : sd-cli applique au masque le même
  calage `fit-pad` que l'image d'entrée, la bande ajoutée devenant « à conserver ». Règle explicite
  tentée ensuite (règle propre au masque) : **refusée par sd-cli** (« mask geometry conflicts with init; configure geometry on
  init and filter on mask »). Correction retenue : toile préparée par FYGO, sans prétraitement (voir § 3).
- **Outpainting avec toile FYGO (v8, v9)** : la bande est régénérée et l'original conservé. **Vers le haut (v9) : bon** —
  ciel nuageux et collines prolongés de façon cohérente, mouton intact. **Vers la droite (v8) : médiocre** — couture verticale
  nette, la bande montre une prairie fleurie vue de plus haut qui ne prolonge ni l'horizon ni les collines. Une graine par
  côté : à confirmer. Pistes non essayées (pas de boucle d'optimisation) : remplir la bande en prolongeant les pixels du bord
  au lieu du gris, recouvrement plus large (64–96 px) et fondu (`--feather`), force < 1 sur la couture.

## 6. Commandes pour essayer (dans le clone ; GPU : hors bac à sable Claude Code, sous le verrou des bancs)

```sh
cd ~/experiments/fygo-v010-creative
L=~/experiments/.gpu-bench.lock
# 1. image de base (texte → image), placée dans une racine d'entrée autorisée
flock $L python3 -m fygo creative generate "a white fluffy sheep standing in a green meadow, full body, soft morning light, rolling hills in the background, photorealistic" --out var/creative --file mouton.png --width 832 --height 1216 --seed 7
# 2. projet d'édition : v0 = copie en lecture seule
python3 -m fygo creative start --project mouton --source var/creative/mouton.png
# 3. « ajoute des fleurs » dans le bas (30 % de la hauteur) — consigne = image ENTIÈRE souhaitée
flock $L python3 -m fygo creative edit "a white fluffy sheep standing in a green meadow full of colorful wildflowers, red poppies, yellow buttercups and white daisies in the foreground grass, photorealistic" --project mouton --op inpaint --region bas --frac 0.3 --seed 11
# 4. variante globale à partir de v1 (force 0,3 léger … 0,8 fort)
flock $L python3 -m fygo creative edit "… , golden hour warm light" --project mouton --op variant --parent v1 --strength 0.5 --seed 21
# 5. outpainting : 256 px de plus à droite
flock $L python3 -m fygo creative edit "… , wide meadow extending to the right" --project mouton --op outpaint --parent v1 --direction droite --pixels 256 --seed 31
# 6. agrandissement ×1,25 (Lanczos + raffinement, pas une super-résolution IA)
flock $L python3 -m fygo creative edit "… , sharp detailed photo" --project mouton --op upscale --parent v1 --scale 1.25 --strength 0.3 --seed 41
# 7. historique et comparaison
python3 -m fygo creative history --project mouton
xdg-open var/creative/projects/mouton/compare.html
# mesures (latence, RSS de sd-cli, pic VRAM / GTT) et conservation (PSNR hors masque)
flock $L python3 scripts/creative-edit-bench.py --label essai --log var/reports/creative-v010/bench.jsonl -- python3 -m fygo creative edit "…" --project mouton --op inpaint
python3 scripts/creative-edit-quality.py var/creative/projects/mouton --out var/reports/creative-v010
# chemin Guardian (comme le chat après « oui »), dans un espace d'essai
flock $L python3 scripts/creative-edit-guardian-trial.py var/creative/mouton.png
```

Masque fourni : `--op inpaint --mask chemin.png` (PNG niveaux de gris ou RVB, mêmes dimensions que la version parente, blanc =
régénéré, dans une racine autorisée). Fondu de la couture : `--feather 16`.

## 7. Limites connues

- **Pas d'édition par instructions** : avec Z-Image Turbo, une modification passe par une **zone** (masque) ou une **force**
  globale ; la consigne doit décrire l'image entière souhaitée. « Remplace le mouton par une chèvre » est faisable par
  inpainting d'une zone centrale, mais sans garantie de conserver la pose ni l'éclairage ; « change la saison » demande une
  variante globale, qui redessine aussi le sujet.
- **Zones rectangulaires nommées** (bas, haut, gauche, droite, centre) : pas de segmentation automatique d'objet (« seulement
  le ciel », « seulement le mouton ») — elle demanderait un modèle de segmentation (non installé). Un masque PNG fourni à la
  main reste possible en ligne de commande, pas depuis le chat.
- **Bande inpaintée qui coupe le sujet** : dans l'essai, les pattes du mouton sont dans la zone ; elles sont redessinées
  (cohérentes ici, mais rien ne le garantit).
- **Hors masque, l'image n'est pas bit à bit identique** : aller-retour par le VAE (PSNR ≈ 40 dB hors masque, écart moyen
  ≈ 1,8 / 255 — invisible à l'œil, mesuré § 5). Un recollage exact des pixels d'origine hors masque demanderait de décoder les
  pixels (Pillow ou code PNG maison) : non fait.
- **Outpainting latéral** peu cohérent dans l'essai (couture, horizon non prolongé) ; vers le haut, bon. Parent PNG requis.
- **Agrandissement** borné par `max_pixels` (1536² ≈ 2,36 Mpx : ×1,25 au plus pour 832×1216) et **réinventant** les détails ;
  une vraie super-résolution fidèle demande ESRGAN (§ 8).
- **Chat** : outil `media_edit` testé unitairement (faux moteur, faux modèle) et chemin Guardian essayé en réel ; **pas**
  d'essai de bout en bout par Open WebUI avec un vrai modèle de langage (il faudrait une instance d'essai de l'adaptateur ; la
  production est hors périmètre). Le choix « modifier » plutôt que « générer » repose sur la description des outils et une
  consigne système ; il n'est **pas** imposé par une règle déterministe : à mesurer avant activation (§ 8).
- Une seule édition à la fois (verrou commun avec la génération) ; pas d'annulation d'une version (on repart d'un parent).

## 8. Décisions qui demandent l'accord du propriétaire (rien n'a été téléchargé ni activé)

| Décision | Proposition | Coût | Risque / licence |
|---|---|---|---|
| A. Activer `media_edit` dans le chat | `[creative.edit] chat = true` puis `systemctl --user restart fygo-chat-adapter` ; **avant** : essai sur une instance d'essai de l'adaptateur (scripts/essai.py) avec gpt-oss : « ajoute des fleurs » après une image → la proposition doit être une modification (jeu de 10 formulations, mesure du taux de bon choix) | 0 | faible : proposition + « oui », Guardian, admission GPU |
| B. Proposer `media_edit` aux agents | `[creative.edit] agents = true` (rôle `creator`) | 0 | faible |
| C. **Télécharger FLUX.2 klein 4B** (édition par instructions, multi-référence) | GGUF Q4_K_M 2,6 Go (ou Q8_0 4,3 Go) + VAE FLUX.2 ≈ 0,3 Go ; encodeur Qwen3-4B : vérifier si celui installé (Instruct-2507) convient, sinon ≈ 2,5 Go ; puis moteur `sdcpp` avec `-r` (adaptateur à écrire : tâche `edit`) | ≈ 3 à 7 Go disque ; ≈ 8–13 Gio mémoire | **Apache-2.0** (poids) ; à vérifier : prise en charge `-r` par le binaire installé `532d2c1` |
| D. Télécharger Qwen-Image-Edit-2511 | GGUF Q4_K_M 12,8 Go + Qwen2.5-VL-7B (≈ 5–8 Go) + VAE ≈ 0,25 Go | ≈ 19–21 Go ; ≈ 20–30 Gio mémoire ; minutes par image | **Apache-2.0** ; lourd : seulement si C est insuffisant |
| E. Télécharger Real-ESRGAN x4plus | `RealESRGAN_x4plus.pth` ≈ 64 Mo ; `sd-cli -M upscale --upscale-model …` (tâche `upscale` réelle) ; relever `max_pixels` pour cette seule tâche | 64 Mo | **BSD-3-Clause** ; aucun risque notable |
| F. FLUX.1 Kontext dev / FLUX.1 Fill dev | **écartés** : licence non commerciale | — | — |

Ordre conseillé : A (gratuit, après essai) → E (petit) → C (édition par instructions) → D seulement si nécessaire.

## 9. Entrées de portail proposées (`fygo/services.toml` n'est pas modifié par ce chantier)

```toml
[[service]]
id = "creative-edition"
nom = "FYGO Creative — édition d'images"
description = "Modifier une image existante sans la régénérer : inpainting masqué, variante, outpainting, agrandissement ; original conservé, versions et historique."
categorie = "creatif"
maturite = "experimental"
acces = "proprietaire"
depend = "creative"
prerequis = "Mémoire GPU libre suffisante (même contrôle d'admission que la génération)."
vue = "interface"
commande = "python3 -m fygo creative edit \"consigne\" --project NOM --op inpaint|variant|outpaint|upscale"
doc = "docs/CREATIVE-EDITION.md"
```

et, dans l'entrée existante `fygo-chat`, une fois la décision A prise : description complétée par « modification de l'image
précédente sur confirmation ».

## 10. Preuves et reprise

Fichiers conservés (hors git, `var/` ignoré) dans `~/experiments/fygo-v010-creative/` :

- `var/creative/projects/mouton/` : v0 (original, sha256 `f0df1d09…`), v1 (fleurs), v2–v9, masques, toiles, `history.json`,
  `compare.html` ;
- `var/reports/creative-v010/` : `bench.jsonl` (toutes les exécutions, échecs compris), `qualite-mouton.json`,
  `planche-mouton-v1.png` … `v9.png`, `guardian-trial.json`, journaux des lots `run-batch*.log`, `tests-full.log` ;
- `var/media-essai/20261120-101414/` : essai du chemin Guardian (source `P-000000000001.png` intacte, copie `P-000000000002.png`).

Reprise : décisions du § 8 (A en premier : essai de l'outil de chat sur une instance d'essai, jeu de formulations « modifier »
contre « nouvelle image ») ; pistes d'outpainting latéral (§ 5) ; `sd-server` résident pour réduire les durées (non mesuré).
