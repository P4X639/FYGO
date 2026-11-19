#!/usr/bin/env bash
# Recopie les jeux publics de la démonstration dans demo/entrees (non versionnés) et contrôle leur empreinte.
set -euo pipefail
cd "$(dirname "$0")"
cp /usr/share/distro-info/ubuntu.csv entrees/ubuntu.csv                                  # distro-info-data (ISC)
cp ~/upstream/llama.cpp-b12418-src/docs/ops/CPU.csv entrees/llamacpp-ops-CPU.csv          # llama.cpp b12418 (MIT)
sha256sum -c <<'SUMS'
4d885d8ebe21b26874eb20b54e484f4a0842f5537233952a151ba5300b560358  entrees/ubuntu.csv
2974ec405179f27273ee24b8fe8faa7b6dd715e486e6c6e0304d1b8a4af90008  entrees/llamacpp-ops-CPU.csv
SUMS
