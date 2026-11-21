# FYGO OS V0.12 — veille et optimisation (chantier 10)

**Sources.**

- La veille déjà collectée par FYGO (`var/intel.db`, lue sans modification) :
  - 1 157 éléments, dont 163 versions, 221 publications et 85 innovations ;
  - 44 recommandations ;
  - 7 bancs.
- Les fiches des missions précédentes : docs/V010-INNOVATIONS.md, docs/INNOVATIONS-V09.md.

**Règles de la mission.**

- Rien n'a été installé ni téléchargé.
- Aucun poids de modèle ajouté.
- Aucun composant système modifié.

## 1. Tri des candidats

Critère de tri : un gain **mesurable sur l'EVO-X3** (gfx1151, Vulkan RADV, 96 Gio GPU) pour un usage réel de FYGO. Les
dépôts « moteur d'inférence pour Strix Halo » de la veille (MNN, kyojin, rulith, halogen, strixite, Qwenox…) n'ont qu'une
description d'auteur : projets non vérifiés, code externe. Ils restent en étude documentaire.

| Candidat | Source / licence | Compatibilité EVO-X3 | Bénéfice attendu | Coût d'intégration | Risques | Banc | Recommandation |
|---|---|---|---|---|---|---|---|
| **Décodage spéculatif n-grammes** (`--spec-type ngram-simple`) | llama.cpp, MIT — **déjà dans le binaire en service** | oui (mesuré V0.10) | débit sur les réponses qui recopient des extraits | une option par modèle, redémarrage de fygo-llm | sortie non identique bit à bit ; gain nul hors recopie | V0.10 : +13 à +41 % de débit au niveau serveur ; **V0.12 : mesure de bout en bout sur l'Assistant (§ 2)** | voir § 2 |
| **llama.cpp b12418 → b12556/b12557** | MIT, versions du 19/11 | Vulkan RADV : oui (publié) | notes : 11 passages sur les performances, 1 sur AMD | binaire à télécharger (~50 Mo), procédure candidate existante (ADR-064) | régression de performance ou d'appel d'outils | b12430 mesuré le 18/11 : **aucun gain** | **attendre** : téléchargement non autorisé ; à faire avec la procédure candidate quand il le sera |
| **Real-ESRGAN x4plus** (agrandissement réel) | BSD-3-Clause | sd.cpp `-M upscale` documenté, non vérifié | remplace un agrandissement qui est un Lanczos + raffinement (§ chantier 7) | 64 Mo à télécharger | aucun notable | non mesuré (téléchargement) | **demander l'accord** : gain qualitatif probable, risque nul |
| **FLUX.2 klein 4B** (édition guidée par instruction) | code MIT, poids Apache-2.0 | sd.cpp Vulkan documenté, non vérifié | la seule édition « remplace X par Y » qui manque ; l'édition par zone de z-image-turbo est limitée (chantier 7) | ~2,9 Go à télécharger, mode d'édition nouveau | 8 à 13 Gio GPU en concurrence avec les LLM | non mesuré (téléchargement) | **demander l'accord**, après le gestionnaire de ressources (chantier 3) |
| **Mise à jour Open WebUI v0.13.3 → v0.13.4** | BSD-3 modifiée | — | correctifs | essai isolé, redémarrage de fygo-chat | changement d'interface | — | faible priorité |
| **docling 2.150.1 → 2.151.1** | MIT | CPU | correctifs d'extraction | venv isolé existant | — | — | faible priorité ; à refaire avec le banc d'import (chantier 5) |
| Runtime ROCm en espace utilisateur | — | le runtime est absent (`/opt/rocm` n'existe pas) | inconnu face à Vulkan | téléchargement de plusieurs Go | gain non acquis | — | **écarté** pour la V0.12 |

## 2. Décodage spéculatif n-grammes : mesure de bout en bout (nouvelle)

En V0.10, la recommandation était de vérifier d'abord, sur la charge réelle de l'Assistant, que la latence baisse **et**
que la qualité ne bouge pas. Ce contrôle n'avait jamais été fait.

Banc : `~/experiments/fygo-v012-eval/bench-ngram.sh`.

- Serveur llama.cpp **isolé** (:8086), avec le même binaire et les mêmes réglages que le préréglage de production de
  gpt-oss-20b. On le fait tourner avec et sans `--spec-type ngram-simple`, en alternance (aucun, n-grammes, aucun,
  n-grammes).
- Assistant au palier 5 (« rc »), jeu 6.
- Embeddings et reclassement : production, en lecture.

Résultats : voir docs/V012-BENCHMARKS.md § n-grammes.
