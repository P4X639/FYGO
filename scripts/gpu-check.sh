#!/usr/bin/env bash
# Validation GPU à lancer hors bac à sable (terminal normal). Non destructif.
# Mesure Vulkan pour chaque modèle local et enregistre les résultats dans la base.
set -uo pipefail
cd "$(dirname "$0")/.."
ls -l /dev/dri /dev/kfd 2>&1
vulkaninfo --summary 2>&1 | grep -E "deviceName|driverInfo" || echo "vulkaninfo: aucun périphérique"
export FYGO_PROFILE=gpu
for m in gpt-oss-20b qwen3.6-35b-a3b; do
  echo "== $m (ngl=999)"; python3 -m fygo bench "$m" --ngl 999 --threads 8 --prompt 512 --gen 128
  echo "== $m (ngl=999, contexte long)"; python3 -m fygo bench "$m" --ngl 999 --threads 8 --prompt 8192 --gen 128
done
if [ -d ~/upstream/llama.cpp-b12418-rocm/llama-b12418 ]; then
  export FYGO_LLAMA_BIN=~/upstream/llama.cpp-b12418-rocm/llama-b12418
  for m in gpt-oss-20b qwen3.6-35b-a3b; do
    echo "== ROCm : $m (ngl=999)"; python3 -m fygo bench "$m" --ngl 999 --threads 8 --prompt 512 --gen 128
    echo "== ROCm : $m (ngl=999, contexte long)"; python3 -m fygo bench "$m" --ngl 999 --threads 8 --prompt 8192 --gen 128
  done
  unset FYGO_LLAMA_BIN
fi
python3 -m fygo doctor
scripts/with-llm.sh bash -c 'for m in gpt-oss-20b qwen3.6-35b-a3b; do python3 -m fygo eval $m; done'
