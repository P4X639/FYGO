# V0.19 — Chantier E : performances des modèles locaux (mission 12 h, 23/11/2026)

## Ce qui n'a pas été refait (déjà mesuré)

Vulkan contre ROCm, b12418 contre b12430, débit de génération et premier jeton à vide, concurrence : docs/BENCHMARKS.md,
docs/LABO-MODELES.md, docs/MODELES-V09.md. Conclusions inchangées : Vulkan b12418 reste le moteur de production.

## Question nouvelle : la lecture des longues invites RAG

L'Assistant envoie des invites de 3 000 à 6 000 jetons (6 extraits). Le temps avant premier jeton y est dominé par la
lecture de l'invite. Le préréglage de production (`var/llama-preset-gpu.ini`) ne fixe ni le micro-lot (`ubatch`, défaut
512) ni la flash attention (défaut « auto » de llama-server).

### 1. llama-bench (b12418 Vulkan, binaire de production, 3 répétitions, 23/11 22 h 43 → 22 h 47) — mesuré

Débit de lecture d'invite (jetons/s, moyenne ± écart-type). `fa` = flash attention.

| Modèle | Réglage | pp512 | pp4096 | tg128 |
|---|---|---|---|---|
| gpt-oss-20b | ub 512, fa 0 | 1 850 ± 21 | 1 519 ± 10 | 75,8 |
| | ub 512, fa 1 | 2 404 ± 29 | 2 313 ± 11 | 77,4 |
| | ub 1024, fa 1 | 2 408 ± 30 | 2 472 ± 9 | 77,5 |
| | **ub 2048, fa 1** | 2 419 ± 6 | **2 532 ± 31** | 77,0 |
| | ub 2048, fa 0 | 1 832 ± 13 | 1 205 ± 0 | 75,3 |
| qwen3.6-35b-a3b | ub 512, fa 0 | 1 619 ± 5 | 1 431 ± 9 | 62,0 |
| | ub 512, fa 1 | 1 642 ± 4 | 1 608 ± 13 | 61,8 |
| | ub 1024, fa 1 | 1 655 ± 6 | 1 896 ± 3 | 62,0 |
| | **ub 2048, fa 1** | 1 668 ± 4 | **2 077 ± 4** | 62,1 |

- Flash attention activée : indispensable à la lecture (gpt-oss pp4096 : 1 519 → 2 313 t/s, +52 %).
- Avec flash attention, ub 2048 contre 512 : **+9,5 %** (gpt-oss) et **+29 %** (Qwen3.6) sur 4 096 jetons ; aucun effet
  sur les invites courtes (pp512) ni sur la génération (tg128, écarts < 1 %).
- Sans flash attention, un grand micro-lot **dégrade** gpt-oss (1 519 → 1 205) : les deux réglages vont ensemble.

### 2. Premier jeton réel par l'API (instance d'essai :8085, jamais le routeur de production) — mesuré

`ttft.py` : llama-server b12418, gpt-oss-20b, réglages du préréglage de production (ctx 32 768, parallel 1, ngl 999,
8 threads), invite RAG de **5 187 jetons**, 6 requêtes à invite différente (cache désactivé), la première écartée.

| Micro-lot | Lecture médiane | Plage | Débit de lecture | Bout en bout (1 jeton) |
|---|---|---|---|---|
| 512 (production) | 2 503 ms | 2 418 – 2 571 | 2 072 t/s | 2,54 s |
| **2 048** | **2 258 ms** | 2 182 – 2 304 | 2 303 t/s | 2,29 s |

**Gain : −245 ms (−9,8 %)** sur le premier jeton d'une réponse RAG typique ; les plages ne se recouvrent pas. Le serveur
active déjà la flash attention en mode « auto » (même débit que llama-bench fa 1).

### Non mesuré

- Mémoire GPU supplémentaire du tampon de calcul à ub 2048 (journal du serveur non verbeux) : à relever au déploiement
  (mesure `ressources.gpu_vram_utilisee_gio` de la surveillance, avant/après) ; ordre de grandeur attendu : quelques
  centaines de Mio, à comparer aux 96 Gio.
- Qualité : le micro-lot ne change pas le calcul (même modèle, mêmes poids, mêmes jetons) ; aucune évaluation de justesse
  dédiée n'a été faite.
- Qwen3.6 par l'API (seulement llama-bench).

## Candidat prêt (désactivé par défaut)

`llm_server.ubatch` dans `fygo.toml` (`fygo/compute.py`) : absent → préréglage strictement inchangé (test
`tests/test_v019_surveillance.py::Ubatch`). Déploiement, **sur accord** :

```
# dans fygo.toml, section [llm_server] : ubatch = 2048
systemctl --user restart fygo-llm          # régénère var/llama-preset-gpu.ini (ubatch-size, batch-size)
grep ubatch var/llama-preset-gpu.ini
```

Retour arrière : retirer la ligne, `systemctl --user restart fygo-llm`.

Coût machine du chantier : 4 min de GPU (llama-bench) + 2 min (instance d'essai), aucun modèle téléchargé, aucun moteur
installé.
