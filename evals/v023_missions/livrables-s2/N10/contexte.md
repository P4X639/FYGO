# Impact de la taille du contexte sur la mémoire utilisée par llama.cpp

## Introduction

La taille du contexte (`n_ctx`) dans `llama.cpp` influence directement la mémoire allouée, en particulier pour le cache KV (Key-Value). Cette relation est documentée dans le système de "Memory-based unloading" du serveur HTTP de llama.cpp.

## Tableau : Relation entre taille du contexte et mémoire

| Taille du contexte (n_ctx) | Mémoire de contexte (CUDA0) | Mémoire de contexte (Host) | Mémoire de modèle (CUDA0) |
|---------------------------|-----------------------------|----------------------------|---------------------------|
| 4 096 (min)               | 536 870 912 octets (~512 MiB) | 0 octets                   | 4 986 635 264 octets (~4,6 GiB) |
| 131 072 (max/effective)   | *non spécifié dans l'extrait* | *non spécifié dans l'extrait* | *non spécifié dans l'extrait* |

**Note :** Les valeurs pour `n_ctx = 131 072` ne sont pas explicitement détaillées dans l'extrait source (masquées par `/* ... */`). Seules les valeurs pour `n_ctx = 4 096` sont fournies.

## Détails des mesures

### Mémoire minimale (n_ctx = 4 096)

Lorsque le contexte est à sa valeur minimale (4 096 tokens par défaut, configurable via `--fit-ctx`) :

- **CUDA0** : 536 870 912 octets pour le contexte, 4 986 635 264 octets pour le modèle
- **Host (CPU)** : 0 octet pour le contexte, 263 454 720 octets pour le modèle

### Mémoire maximale et effective

- **max** : correspond à la mémoire nécessaire au plus grand contexte que `--fit` peut allouer selon la mémoire disponible sur le dispositif
- **effective** : correspond à la mémoire réellement allouée lors du chargement d'un modèle. Avec `--fit` activé (par défaut), un modèle prend le plus grand contexte possible au moment du chargement, donc la valeur effective est généralement proche de `max`

## Citation des sources

### Source 1 : Fonctionnement du Memory-based unloading

> How it works:
> - On startup, and whenever a model is added or its preset changes, the router spawns one short-lived `llama-server` child per model (one at a time, in the background) that reads the model metadata without allocating memory and reports two measurements:
>   - `min`: the memory the model needs at the smallest context that `--fit` may pick, i.e. `--fit-ctx` (default 4096) times the number of sequences, with the device placement from its preset. If the preset pins the context with `-c`, or sets `--fit off`, this is the memory at that context.
>   - `max`: the memory it needs at the largest context that `--fit` picks given the device memory free at that moment. This is a snapshot: it changes as other models load and unload.
> - When an instance is loaded, it reports the memory it actually allocated (`effective`). With `--fit` on (the default) an instance takes the largest context that fits at load time, so it typically ends up close to `max`. Pin the context with `-c` in the preset of a model if you want it to leave room for other models.

*[inference-locale · server-README.md #156/174]*

### Source 2 : Structure JSON des mesures de mémoire

```json
"memory": {
  "status": "measured", // unmeasured | measuring | measured | failed
  "min": {
    "n_ctx": 4096,
    "devices": [
      { "kind": "device", "name": "CUDA0", "total": 25757220864, "free": 24387584000, "model": 4986635264, "context": 536870912, "compute": 301989888 },
      { "kind": "host",   "name": "Host", "model": 263454720, "context": 0, "compute": 16793600 }
    ]
  },
  "max":       { "n_ctx": 131072, "devices": [ /* ... */ ] },
  "effective": { "n_ctx": 131072, "devices": [ /* ... */ ] } // null unless the model is loaded
}
```

*[inference-locale · server-README.md #159/174]*

## Analyse

1. **Mémoire de modèle constante** : La mémoire allouée pour le modèle lui-même (4 986 635 264 octets sur CUDA0) ne dépend pas de la taille du contexte.

2. **Mémoire de contexte proportionnelle** : La mémoire de contexte (536 870 912 octets pour 4 096 tokens sur CUDA0) est proportionnelle à `n_ctx`. On peut estimer un ratio d'environ 131 072 octets par token (128 KiB/token).

3. **Différence GPU/CPU** : Sur le dispositif CUDA0, la mémoire de contexte est significative (512 MiB pour 4 096 tokens), tandis que sur le Host (CPU), elle est nulle dans cet exemple. Cela suggère que le cache KV est principalement alloué sur le GPU.

4. **Comportement de `--fit`** : Par défaut, `--fit` alloue le plus grand contexte possible, donc la mémoire effective est proche de `max`. Pour contrôler précisément la mémoire allouée, il faut épingler le contexte avec `-c` dans le preset du modèle.
