# LICENSES

FYGO OS est distribué sous licence Apache 2.0 (identifiant SPDX `Apache-2.0` ; fichiers [LICENSE](../LICENSE) et
[NOTICE](../NOTICE)), © 2026 Norbert COLIN, dans la limite des droits que détient le titulaire (décision du 02/12/2026,
ADR-085). Cette licence ne s'applique **pas** aux logiciels, bibliothèques et modèles d'IA ci-dessous, qui gardent leurs
propres licences et conditions d'usage, ni aux contenus de tiers recensés dans [LICENCES-TIERS.md](../LICENCES-TIERS.md).

## Composants utilisés

| Composant | Licence | Mode d'usage | Usage commercial |
|---|---|---|---|
| llama.cpp | MIT (fichier `LICENSE` de l'archive) | binaires non modifiés, processus séparé | permis |
| gpt-oss-20b | Apache-2.0 (fiche du dépôt) | poids non modifiés | permis |
| Qwen3.6-35B-A3B (quantification Unsloth) | Apache-2.0 (fiche du dépôt) | poids non modifiés | permis |
| Qwen3-Embedding-0.6B | Apache-2.0 (fiche du dépôt) | poids non modifiés | permis |
| gpt-oss-120b | Apache-2.0 (fiche du dépôt) | poids non modifiés | permis |
| Image `kyuz0/amd-strix-halo-toolboxes` | non indiquée par le dépôt | mesures locales uniquement, non redistribuée, non intégrée | **à clarifier avant tout autre usage** |
| SearXNG (image `docker.io/searxng/searxng`, version 2026.11.15-2d500cb6b) | AGPL-3.0-or-later (étiquette de l'image) | service HTTP séparé, non modifié, non redistribué ; aucun code repris | permis en l'état ; toute modification ou offre à des tiers impose de publier les sources modifiées |
| trafilatura 2.3.1 et dépendances (environnement virtuel `~/upstream/venv-tools`) | Apache-2.0 ; dépendances BSD, MIT, MPL-2.0 (certifi), triple licence MPL/GPL/LGPL (tld) | processus séparé, non modifié, non redistribué | permis |
| MarkItDown 0.1.9 / pypdf 7.1.0 (même environnement virtuel) | MIT / BSD-3-Clause | processus séparé, non modifiés | permis |
| Docling 2.150.1 (environnement `~/upstream/venv-docling`) et ses modèles de mise en page | MIT (code) ; modèles : **licences à relire** | processus séparé, facultatif | code : permis ; modèles : à confirmer |
| SDK `mcp` 2.3.0 | MIT | outil de contrôle, hors du produit | permis |
| Python et sa bibliothèque standard | PSF | exécution | permis |

Les licences des modèles ont été lues dans les métadonnées de l'API Hugging Face le
2026-11-15 ; relire le texte complet de chaque fiche avant toute exploitation commerciale.

### Ajouts de la V0.2 (2026-11-16)

| Composant | Licence | Usage |
|---|---|---|
| Qwen3-Reranker-0.6B (GGUF ggml-org) | Apache-2.0 | reclassement RAG |
| mcp-server-time, mcp-server-git | MIT | serveurs MCP externes de démonstration, processus séparés |
| PEFT, Transformers, accelerate, safetensors | Apache-2.0 | entraînement LoRA hors noyau |
| PyTorch (roue CPU) | BSD-3-Clause | idem |
| gguf (paquet Python), sources de llama.cpp | MIT | conversion d'adaptateurs |
| SmolLM2-360M-Instruct | Apache-2.0 | modèle de base de l'essai LoRA |
| sqlite-vec | Apache-2.0 | essai, non intégré |
| Format Agent Skills | spécification ouverte | format des skills ; aucun contenu tiers repris |
| Corpus de démonstration | par document, voir `kb/demo-sources.tsv` | bases de connaissances locales ; **non redistribué** |

### Ajouts FYGO Creative (2026-11-17)

| Composant | Licence | Usage |
|---|---|---|
| stable-diffusion.cpp (binaire officiel) | MIT | moteur multimédia, processus séparé |
| Z-Image Turbo (GGUF leejet) | Apache-2.0 (fiche du dépôt) | texte → image |
| Qwen3-4B-Instruct-2507 (GGUF unsloth) | Apache-2.0 (fiche du dépôt) | encodeur de texte de Z-Image |
| VAE FLUX `ae.safetensors` (dépôt Comfy-Org/Z-Image-Turbo) | Apache-2.0 (fiche du dépôt) | décodeur d'image |
| Wan 2.1 T2V 1.3B et son VAE (reconditionnement Comfy-Org) | Apache-2.0 d'après le dépôt d'origine Wan-Video ; **fiche du reconditionnement non relue** | texte → vidéo |
| umT5-XXL encodeur (GGUF city96) | Apache-2.0 (fiche du dépôt) | encodeur de texte de Wan |

Les licences des poids sont relevées sur les fiches des dépôts, par l'API publique ; à relire par le propriétaire avant tout usage commercial des contenus générés.

## FYGO Chat (2026-11-17)

| Composant | Licence | Mode d'usage | Usage commercial |
|---|---|---|---|
| Open WebUI v0.13.3 | « Open WebUI License » (BSD-3-Clause + clause 4 : interdiction de retirer ou remplacer la marque « Open WebUI », sauf déploiement de 50 utilisateurs au plus sur 30 jours, accord écrit ou licence entreprise) — fichier `LICENSE` lu le 17/11 | image officielle non modifiée, service séparé ; seul le nom affiché est réglé par la variable prévue (`WEBUI_NAME`), le logo et la mention d'origine restent | permis ; **ne pas renommer ni redistribuer au-delà de 50 utilisateurs sans relire la clause** |
| Selenium 4.52 | Apache-2.0 | outil de capture d'écran, hors noyau | permis |

## Si FYGO OS est fourni comme service à des tiers

Ces conditions viennent des composants, pas de la licence de FYGO OS :

- Open WebUI : au-delà de 50 utilisateurs sur 30 jours, ne pas retirer ni remplacer sa marque sans licence entreprise ;
- SearXNG (AGPL-3.0) : utiliser l'image non modifiée, ou publier les sources modifiées ;
- modèles fournis avec le service : joindre leurs licences et respecter leurs conditions d'usage (politique d'usage de
  gpt-oss, fiches des reconditionnements et des modèles de Docling à relire).

## Règle pour les ajouts

Privilégier MIT, Apache-2.0, BSD. Tout composant sous licence à réciprocité (GPL, AGPL —
par exemple SearXNG, AGPL-3.0) ne doit être utilisé que comme service séparé non
modifié, jamais lié ni copié dans `fygo/`. Chaque ajout est consigné ici et dans
DECISIONS.md.
