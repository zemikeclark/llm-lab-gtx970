#!/usr/bin/env bash
# Phase 3: llama.cpp, CPU only. Source in ~/src/llama.cpp, build in build-cpu/.
# No sudo needed. Usage: scripts/phase3-cpu-build.sh [tag]
set -euo pipefail
TAG=${1:-v1.1.1}
SRC=$HOME/src/llama.cpp
[ -d "$SRC/.git" ] || git clone https://github.com/ggml-org/llama.cpp.git "$SRC"
git -C "$SRC" fetch --tags -q
git -C "$SRC" checkout -q "$TAG"
# GGML_NATIVE tunes for this CPU (i7-4770K: AVX2 + FMA). No CUDA here; that is Phase 5.
cmake -S "$SRC" -B "$SRC/build-cpu" -DCMAKE_BUILD_TYPE=Release \
  -DGGML_NATIVE=ON -DGGML_CUDA=OFF -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF
cmake --build "$SRC/build-cpu" -j"$(nproc)" --target llama-cli llama-completion llama-bench llama-tokenize llama-gguf
"$SRC/build-cpu/bin/llama-cli" --version
