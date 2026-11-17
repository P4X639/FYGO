# INSTALLATIONS — logiciels, modèles, images et services installés

Aucun paquet système ni paquet Python n'a été installé, aucun privilège administrateur
utilisé. Tout est dans le dossier personnel de `compte-dev`.

## Logiciels

| Composant | Version | Source | Emplacement | Vérification |
|---|---|---|---|---|
| llama.cpp (binaires Vulkan + CPU) | b12418 (commit b54752df4) | `github.com/ggml-org/llama.cpp/releases/download/b12418/llama-b12418-bin-ubuntu-vulkan-x64.tar.gz` | `~/upstream/llama.cpp-b12418-vulkan/` | sha256 de l'archive `84e6f74d…c6d24ff2` (calculé localement ; pas d'empreinte publiée à comparer) |
| llama.cpp (binaires ROCm 10.0) | b12418 | même publication, `llama-b12418-bin-ubuntu-rocm-10.0-x64.tar.gz` | `~/upstream/llama.cpp-b12418-rocm/` | sha256 `8c48e698…1a0f9088` (calculé localement) ; inutilisable sur l'hôte (bibliothèques ROCm absentes) ; ROCm passe par le conteneur ci-dessous |

Déjà présents sur le système et utilisés : Python 3.14.4, git 2.53.0, curl, jq, bwrap.

## Modèles (`~/models`, empreintes dans `~/models/SHA256SUMS`)

| Fichier | Dépôt Hugging Face | Taille | SHA-256 | Conforme à l'empreinte publiée |
|---|---|---|---|---|
| `gpt-oss-20b-MXFP4.gguf` | ggml-org/gpt-oss-20b-GGUF | 12,1 Go | `27cd6c43…6ae35901` | oui |
| `Qwen3.6-35B-A3B-UD-Q4_K_M.gguf` | unsloth/Qwen3.6-35B-A3B-GGUF | 22,1 Go | `ac0e2c11…53e31a61` | oui |
| `Qwen3-Embedding-0.6B-Q8_0.gguf` | Qwen/Qwen3-Embedding-0.6B-GGUF | 0,64 Go | `06507c7b…49c3e439` | oui |
| `gpt-oss-120b-MXFP4.gguf` | ggml-org/gpt-oss-120b-GGUF | 63,4 Go | `582bd40f…8904a0c622d` | oui |

Téléchargé, mesuré puis **supprimé** le 2026-11-15 : `Qwen3.8-27B-UD-Q5_K_M.gguf`
(unsloth/Qwen3.8-27B-GGUF, 19,9 Go, Apache-2.0, empreinte conforme) — modèle dense à
11 t/s, pas meilleur que les autres sur la suite agentique (BENCHMARKS.md).

## Réinstallation

```bash
mkdir -p ~/upstream/llama.cpp-b12418-vulkan && cd ~/upstream
curl -L -o llama-b12418-vulkan.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/b12418/llama-b12418-bin-ubuntu-vulkan-x64.tar.gz
tar -xzf llama-b12418-vulkan.tar.gz -C llama.cpp-b12418-vulkan
cd ~/models
curl -L -O https://huggingface.co/ggml-org/gpt-oss-20b-GGUF/resolve/main/gpt-oss-20b-MXFP4.gguf
curl -L -O https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/main/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf
curl -L -O https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/main/Qwen3-Embedding-0.6B-Q8_0.gguf
curl -L -O https://huggingface.co/ggml-org/gpt-oss-120b-GGUF/resolve/main/gpt-oss-120b-MXFP4.gguf
sha256sum -c SHA256SUMS
```

Changer de version de llama.cpp : décompresser la nouvelle archive à côté et modifier
`paths.llama_bin` dans `fygo.toml`.

## Images de conteneur (Podman rootless, stockage de l'utilisateur)

| Image | Taille | Usage | Précautions |
|---|---|---|---|
| `docker.io/kyuz0/amd-strix-halo-toolboxes:rocm-10.0` (id `5dcd2260f3d9`) | 6,1 Go | llama.cpp b12418 + ROCm 10.0 sur Fedora 44, pour mesurer ROCm sans rien installer sur l'hôte | image communautaire non auditée, licence non indiquée par le dépôt : exécutée sans réseau, modèles en lecture seule, uniquement pour des mesures ; à ne pas redistribuer |
| `docker.io/library/alpine:3.22` | 8,6 Mo | essai de Podman | — |
| `ghcr.io/open-webui/open-webui:v0.13.3-slim` (2026-11-17) | 627 Mo | interface de chat FYGO Chat (docs/CHAT.md), 127.0.0.1:8092 | version épinglée ; lancée par `scripts/openwebui.sh` (sans privilège, mémoire plafonnée à 3 Go, ne voit de l'hôte que le port de l'adaptateur) ; licence à clause de marque |

Commande type : `podman run --rm --network none --userns keep-id --group-add keep-groups --device /dev/kfd --device /dev/dri -v ~/models:/models:ro <image> llama-bench …`
Le profil seccomp par défaut a été conservé (l'option `seccomp=unconfined` suggérée par le dépôt n'a pas été nécessaire).
Suppression : `podman rmi <image>`.

## Services utilisateur (systemd --user, linger actif)

| Unité | Rôle | Écoute |
|---|---|---|
| `~/.config/systemd/user/fygo-llm.service` | llama-server routeur, profil `auto` (Vulkan d'après le plan) | 127.0.0.1:8080, clé d'API |
| `~/.config/systemd/user/fygo-ui.service` | interface de supervision | 127.0.0.1:8090 |
| `~/.config/systemd/user/fygo-search.service` | SearXNG en conteneur Podman sans privilège (`scripts/searxng.sh run`) | 127.0.0.1:8888 |

Sources : `deploy/`. Installation : `scripts/install-services.sh`. Désinstallation : ROLLBACK.md.

## Recherche web (2026-11-15)

- Image `docker.io/searxng/searxng:latest` (identifiant `9eef1e913e4e`, 283 Mo, version
  2026.11.15-2d500cb6b), stockage Podman de l'utilisateur. Suppression : `podman rmi docker.io/searxng/searxng`.
- Réglages : gabarit `deploy/searxng/settings.yml.in` ; fichier réel avec clé aléatoire dans
  `var/searxng/settings.yml` (non versionné), monté en lecture seule.
- Conteneur : 1 Gio de mémoire au plus, 256 processus, `no-new-privileges`, `--pull never`.
- Unité transitoire `fygo-night` / `fygo-eval` (systemd-run) : lancements ponctuels des
  évaluations de nuit, sans fichier installé.

## Environnement virtuel d'outils (2026-11-16) — `~/upstream/venv-tools` (≈ 450 Mo)

Hors du noyau (qui reste sans dépendance). Créé par :
`python3 -m venv ~/upstream/venv-tools && ~/upstream/venv-tools/bin/pip install --only-binary :all: mcp trafilatura "markitdown[pdf,docx,xlsx,pptx]" pypdf`
(roues binaires uniquement : aucun script d'installation exécuté). Source : pypi.org.

| Paquet | Version | Licence | Usage |
|---|---|---|---|
| trafilatura | 2.3.1 | Apache-2.0 | extraction du texte utile des pages lues par `web_fetch` (processus séparé, sans réseau) |
| lxml / lxml_html_clean / jusText / courlan / htmldate | 6.1.3 / 0.4.6 / 3.0.2 / 1.4.0 / 1.11.0 | BSD / BSD / BSD-2 / Apache-2.0 / Apache-2.0 | dépendances de trafilatura |
| markitdown[pdf,docx,xlsx,pptx] | 0.1.9 | MIT | conversion des documents bureautiques pour `fygo ingest` (dépendances : pandas, openpyxl, python-pptx, mammoth, magika, onnxruntime, pdfminer) |
| pypdf | 7.1.0 | BSD-3-Clause | texte des PDF pour `fygo ingest` |
| mcp (SDK officiel) | 2.3.0 | MIT | client de contrôle d'interopérabilité (`scripts/mcp-client-check.py`) uniquement |
| tld | 0.13.2 | MPL-1.1 OU GPL-2.0 OU LGPL-2.1 (au choix) | dépendance transitive, non modifiée |
| certifi | 2026.10.23 | MPL-2.0 | dépendance transitive, non modifiée |

Autres dépendances transitives : MIT, BSD ou Apache-2.0 (liste : `~/upstream/venv-tools/bin/pip list`).
Désinstallation : `rm -rf ~/upstream/venv-tools` et vider `[search] extractor_python` (repli automatique).

## llama.cpp b12430 (2026-11-16) — en attente de mesure, non utilisé par le service
`~/upstream/llama.cpp-b12430-vulkan/llama-b12430` ; archive officielle
`llama-b12430-bin-ubuntu-vulkan-x64.tar.gz` (36 Mo, sha256
`eca761a812dfa0159d8bba5f898aa209699d45d453f18cbca00ca45abc788147`), licence MIT.
Suppression : `rm -rf ~/upstream/llama.cpp-b12430-vulkan ~/upstream/llama-b12430-vulkan.tar.gz`.

## Docling (2026-11-16) — `~/upstream/venv-docling` (1,8 Go) et `~/models/docling/hf` (0,5 Go)
`python3 -m venv ~/upstream/venv-docling` ; `pip install --only-binary :all: torch torchvision --index-url https://download.pytorch.org/whl/cpu` ;
`pip install --only-binary :all: docling` (docling 2.150.1 MIT, torch 2.15.0+cpu BSD-3, transformers 5.23.0 Apache-2.0, rapidocr 3.10.0 Apache-2.0).
Modèles téléchargés au premier lancement depuis huggingface.co et modelscope.cn (licences des modèles de mise en page : à relire avant usage commercial).
Essais : `~/experiments/docling-eval`. Suppression : `rm -rf ~/upstream/venv-docling ~/models/docling ~/experiments/docling-eval`.


## V0.2 (2026-11-16) — ajouts hors noyau, tous dans l'espace utilisateur
- `~/models/Qwen3-Reranker-0.6B-Q8_0.gguf` (ggml-org, Apache-2.0) : reclassement, servi par `fygo-llm` (`[models."rerank"]`).
- `~/upstream/venv-mcp` : `mcp-server-time`, `mcp-server-git` 2026.11.11 (MIT), serveurs MCP de référence lancés sous bwrap.
- `~/experiments/venv-sqlitevec` : sqlite-vec 0.1.9 (Apache-2.0), essai seulement, non utilisé.
- `~/experiments/kb-demo` : corpus public de démonstration (liste et licences : `kb/demo-sources.tsv` ; reconstruire : `scripts/kb-demo-fetch.sh` puis `scripts/kb-demo-build.py`).
- `~/upstream/venv-lora` (1,3 Go) : torch 2.15.0+cpu (BSD-3), transformers 5.23.0, peft 0.21.3, accelerate 1.16.0, safetensors 0.8.0 (Apache-2.0), gguf 0.19.0 (MIT).
- `~/models/hf` : `HuggingFaceTB/SmolLM2-360M-Instruct` (Apache-2.0, 0,7 Go), modèle de base de l'essai LoRA.
- `~/upstream/llama.cpp-b12418-src` (192 Mo, MIT) : sources de llama.cpp à la même version que le binaire, pour les scripts de conversion GGUF. Rien n'est compilé.
- `~/experiments/lora-demo` : jeu de données synthétique (généré par `adapt/make_dataset.py`, CC0) et adaptateurs.
Suppression : `rm -rf ~/upstream/venv-mcp ~/upstream/venv-lora ~/upstream/llama.cpp-b12418-src ~/experiments/{venv-sqlitevec,kb-demo,lora-demo} ~/models/hf ~/models/Qwen3-Reranker-0.6B-Q8_0.gguf`
(puis retirer `[models."rerank"]` et `[mcp.servers.*]` de `fygo.toml`).

## FYGO Creative (2026-11-16 et 17) — moteur et poids multimédias
- `~/upstream/sdcpp-master-532d2c1/` : `sd.zip` (sha256 `ca30fe17…`) depuis les versions GitHub de leejet/stable-diffusion.cpp, extrait dans `bin/`. Rien de compilé, rien d'installé dans le système.
- `~/models/creative/` (13 Go) : `z_image_turbo-Q4_K.gguf`, `Qwen3-4B-Instruct-2507-Q4_K_M.gguf`, `ae.safetensors`, `wan2.1_t2v_1.3B_fp16.safetensors`, `wan_2.1_vae.safetensors`, `umt5-xxl-encoder-Q4_K_M.gguf` (Hugging Face, dépôts publics non restreints).
Suppression : `rm -rf ~/upstream/sdcpp-master-532d2c1 ~/models/creative` puis `[creative] enabled = false` (ou retirer la section) dans `fygo.toml`.

## FYGO Chat (2026-11-17) — interface conversationnelle, prototype non mis en service

- Image `ghcr.io/open-webui/open-webui:v0.13.3-slim` (627 Mo, stockage Podman de l'utilisateur).
- Selenium 4.52 ajouté à `~/upstream/venv-tools` (captures d'écran avec le Firefox déjà présent ; rien d'autre installé).
- Données d'essai : `~/experiments/openwebui/` (compte jetable, effacé après validation). Données de service prévues :
  `var/openwebui/data` (hors Git). Clé de l'adaptateur : `var/chat-adapter-key` (0600, hors Git).
- Aucune unité systemd installée : `deploy/fygo-chat-adapter.service` et `deploy/fygo-chat.service` sont des propositions.
- Suppression : docs/CHAT.md, section 5.
