# V0.22 — Ressources : garder chaud, changements de modèle, puissance, VRAM, thermique, ubatch 2048 (26/11/2026)

**Mesuré** sur le routeur de PRODUCTION (:8080, llama-server b12418 Vulkan, `--models-max 4 --models-memory-margin 16384
--sleep-idle-seconds 900`), avec des charges courtes sous le verrou GPU (`evals/v022_ressources/mesure_g.py`).

- **Passage retenu** : `mesures-g2.json`, de 15 h 58 à 16 h 01.
- **Premier passage écarté** (`mesures-g.json`, 15 h 54) : faussé par la mission M1 de l'essai v022a (unité
  `fygo-mission-p-c4fca12b7469`), qui appelait le routeur hors du verrou (qwen3.6 et 120b chargés, environ 86 W « au
  repos »). Il est conservé tel quel.
- **Capteur de puissance** : `power1_average` d'amdgpu, puissance du SoC selon le pilote. La consommation des paquets CPU
  (RAPL) n'est pas lisible sans privilège : **non mesurée**.

## 1. Garder chaud (gpt-oss-20b, 8 h → 22 h)

| Mesure | Valeur |
|---|---|
| Premier fragment, modèle chargé (3 essais) | **0,04 à 0,05 s** |
| Premier fragment après déchargement (chargement compris) | **6,3 s** (6,8 s au passage perturbé ; 6,2 s le 25/11) |
| VRAM occupée par gpt-oss-20b | **12,0 Gio** (2,37 → 14,36 Gio) |
| Puissance au repos, 20b chargé / déchargé (médiane sur 30 s) | **6,9 W / 7,1 W** : aucun écart mesurable (9,45 / 9,56 W le 25/11) |
| Sollicitations du minuteur depuis son activation | **29** aux heures d'usage (médiane 0,14 s, au plus 1,57 s) |
| Sollicitations évitées | **20** pendant un banc GPU (verrou), **52** hors de la plage horaire |

**Bénéfice** : environ 6,3 s gagnées sur la première question après plus de 15 min d'inactivité, pour un coût électrique
nul au repos (dans la précision du capteur) et 12 Gio de VRAM réservés.

## 2. Changements de modèle et VRAM

| Étape | Premier fragment | VRAM après | Modèles chargés après |
|---|---|---|---|
| Usage : 20b + embed | — | 14,4 Gio | gpt-oss-20b, embed |
| qwen3.6-35b-a3b (chargement) | **12,0 s** | 35,6 Gio (+21,2) | 20b, qwen3.6, embed |
| qwen3.6 à chaud | 0,04 s | 35,6 Gio | idem |
| **gpt-oss-120b (chargement, 20b et qwen chargés)** | **41,7 s** | 82,2 Gio | **120b et qwen3.6** : le routeur a déchargé 20b **et embed** |
| 120b à chaud | 0,06 s | 82,2 Gio | idem |
| Retour au 20b | 7,0 s | 73,0 Gio | 120b et 20b : qwen3.6 déchargé |
| Déchargement du 120b | — | 12,9 Gio | 20b |

**Lecture**

- **Le garder chaud n'empêche pas le chargement du 120b.** Le routeur libère de la place lui-même (marge de 16 Gio).
- Si le minuteur resollicite le 20b alors que le 120b est chargé, les deux cohabitent (73 Gio) en évinçant qwen3.6.
- **Effet de bord à connaître** : charger le 120b décharge aussi `embed`. La recherche hybride suivante paie le rechargement
  du modèle d'embedding (0,6 B, temps non mesuré ici).
- **La VRAM est libérée** au déchargement : 12,0 Gio pour le 20b. Après le déchargement du 120b, on revient à 12,9 Gio
  (20b seul).

## 3. Thermique et puissance en charge

| Charge | GPU max | CPU max | Puissance max |
|---|---|---|---|
| Jeu 12, 4 passages (65 min, 2 s d'échantillonnage) | 87 °C (médiane 73 °C) | 93,8 °C | 133 W |
| Scénarios quotidiens, essai (32) | 85 °C | 90,1 °C | 129 W |
| Scénarios quotidiens, production (24) | 85 °C | 93,3 °C | 126 W |
| Mesures G (3 min) | 60 °C | — | 67 W |

La garde thermique (GPU ≥ 95 °C ou CPU ≥ 98 °C pendant 30 s) ne s'est jamais déclenchée.

## 4. Stabilité de `ubatch = 2048` (journal fygo-llm, du 25/11 à 20 h 21 au 26/11 à 16 h, environ 20 h de service)

- 0 « out of memory » ou `ErrorOutOfDeviceMemory`.
- 0 `GGML_ASSERT` ou abandon.
- 0 erreur HTTP 5xx.
- 0 redémarrage du service.
- 15 chargements de modèle et 24 mises en sommeil, normales.
- Avertissements récurrents, connus et sans effet :
  - « making room for prompt cache entry » (653) ;
  - « Flash Attention over K/V rows not supported » (9, au chargement).

**Verdict : stable sur 20 h**, avec les bancs du 25 et du 26/11.

## 5. Recommandations

- **Garder chaud** : le maintenir. Le coût au repos est nul et le gain de 6,3 s est réel.
- **120b** : documenter dans le GUIDE qu'un premier appel coûte environ 42 s et décharge embed et 20b. Le 20b revient en
  7 s.
- **Missions lancées depuis le chat** : elles appellent le routeur hors du verrou GPU. Toute mesure doit vérifier qu'aucune
  unité `fygo-mission-*` ne tourne, ce qui a été appris ici à nos dépens.
