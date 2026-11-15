# BENCHMARKS — mesures réellement exécutées

Machine : Ryzen AI MAX+ 395, Radeon 8060S (96 Gio de VRAM réservée), Ubuntu 26.04.1,
Mesa 26.0.8 (RADV), llama.cpp b12418. Toutes les mesures datent du 2026-11-15 et sont
dans la table `bench` de `var/fygo.db`. Rien ici n'est repris d'une source tierce.

## 1. Débit par backend (llama-bench, 2 répétitions, génération de 128 jetons)

Commande : `python3 -m fygo autotune` (CPU et Vulkan) ; ROCm : même llama-bench dans le
conteneur `kyuz0/amd-strix-halo-toolboxes:rocm-10.0` (voir INSTALLATIONS.md).

| Modèle | Backend | Génération (t/s) | Invite 512 | Invite 4 096 | Invite 16 384 | Mémoire au pic |
|---|---|---|---|---|---|---|
| gpt-oss-20b MXFP4 (12,1 Go) | CPU pur, 16 threads | 40,9 | 243 | 220 | — | 21,1 Gio RAM |
| | **Vulkan**, 8 threads | **75,9** | **2 383** | **2 301** | 1 957 | 11,8 Gio GPU |
| | ROCm 10.0 (conteneur) | 73,1 | 2 092 | 2 118 | 1 772 | non relevée |
| Qwen3.6-35B-A3B UD-Q4_K_M (22,1 Go) | CPU pur, 16 threads | 27,4 ¹ | 226 ¹ | — | — | ≈ 3 Gio en swap ¹ |
| | **Vulkan**, 8 threads | **61,6** | 1 665 | 1 609 | 1 412 | 21,3 Gio GPU |
| | ROCm 10.0 (conteneur) | 56,4 | 1 544 | **1 675** | 1 389 | non relevée |

¹ Mesure isolée faite plus tôt dans le bac à sable ; `autotune` écarte désormais cette
configuration (modèle > 60 % de la RAM système).

Lecture :
- **Vulkan contre CPU** : génération × 1,9 (gpt-oss-20b) et × 2,2 (Qwen) ; traitement de
  l'invite × 10. Latence d'un échange type (4 000 jetons d'invite + 400 générés) :
  28,1 s en CPU, 7,0 s en Vulkan pour gpt-oss-20b ; 9,0 s en Vulkan pour Qwen.
- **Vulkan contre ROCm** : Vulkan devant en génération (+4 % et +9 %), équivalent sur
  l'invite (ROCm devant d'un cheveu sur Qwen à 4 096). Aucun plantage d'un côté ni de
  l'autre jusqu'à 16 384 jetons. Les écarts d'invite sont du même ordre que la dispersion
  entre répétitions de ROCm (écart-type jusqu'à 100 t/s à 512) : ne pas sur-interpréter.
  Flash attention forcée (`-fa on`) sous ROCm : aucun effet mesurable.
- **Stabilité au contexte long** : le débit d'invite baisse de 15 % (Vulkan) à 16 384
  jetons, sans erreur.
- **Threads** : en CPU, 16 threads battent 32 (41 contre 23 t/s). En Vulkan, 8 ou 16
  threads donnent le même débit (61,6 contre 61,5 t/s) : le CPU n'est pas le facteur limitant.
- **Piège de mesure** : avec `-ngl 0`, un build Vulkan délègue encore des opérations au
  GPU (invite à 1 282 t/s au lieu de 243). La base CPU exige `-dev none` ; `fygo bench`
  et les préréglages l'appliquent désormais.

Décision qui en découle : Vulkan pour tous les modèles (plan dans
`var/compute-plan.json`) ; ROCm reste disponible par conteneur pour re-mesurer plus tard.

## 2. Qualité (suites locales, température 0, 4 096 jetons au plus)

| Modèle | Contexte | `core` (14) | `hard` (19) | Débit en service |
|---|---|---|---|---|
| gpt-oss-20b | CPU, bac à sable | 14/14 | 18/19, 18/19 (2 passes) | 39 t/s |
| gpt-oss-20b | Vulkan, service | — | 19/19 | 73 t/s |
| Qwen3.6-35B-A3B | CPU, bac à sable | — | 18/19 | 27 t/s |
| Qwen3.6-35B-A3B | Vulkan, service | — | 18/19 | 60 t/s |

Tous les échecs concernent la même tâche (`hc3`) et la même cause : le raisonnement
boucle, épuise les 4 096 jetons et la réponse est vide. Ce n'est pas déterministe
(gpt-oss-20b : échec sur 2 passes CPU, réussite sur la passe GPU). **Ces suites ne
départagent pas les modèles** ; l'écart d'un point est dans le bruit.

## 3. Service et bout en bout (services systemd, Vulkan)

- Les deux modèles de conversation et le modèle d'embedding chargés ensemble :
  34,1 Gio de VRAM utilisés sur 96.
- Mission n°1 (CPU, un seul modèle) : réussie, relecture non indépendante.
- Mission n°2 (GPU) : travail correct mais verdict `needs_review` — le relecteur
  indépendant ne voyait que le compte rendu. Défaut corrigé (preuves + accès en lecture).
- Mission n°3 (GPU, après correction) : réussie en 1 min 47 s, relue par Qwen3.6-35B
  (indépendant de l'auteur gpt-oss-20b), fichier vérifié par le relecteur lui-même.

## 4. Non mesuré

Consommation électrique ; débit en requêtes parallèles ; modèles de plus de 22 Go ;
décodage spéculatif et variantes MTP ; temps de chargement à froid par backend.
