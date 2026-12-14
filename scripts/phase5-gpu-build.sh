#!/usr/bin/env bash
# Phase 5b: llama.cpp GPU builds next to build-cpu: build-cuda (sm_52) and build-vulkan.
# Needs phase2-cuda.sh and phase5-vulkan-deps.sh first. No sudo. Usage: phase5-gpu-build.sh [tag]
set -euo pipefail
TAG=${1:-v1.1.1}
SRC=$HOME/src/llama.cpp
git -C "$SRC" fetch --tags -q && git -C "$SRC" checkout -q "$TAG"
TARGETS=(llama-cli llama-completion llama-bench llama-server llama-tokenize llama-quantize llama-perplexity llama-imatrix)
# CUDA 12.9 accepts gcc 14 at most (system gcc is 15). sm_52 = Maxwell GM204, the GTX 970.
cmake -S "$SRC" -B "$SRC/build-cuda" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON \
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=52 \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.9/bin/nvcc -DCMAKE_CUDA_HOST_COMPILER=/usr/bin/g++-14 \
  -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF
cmake --build "$SRC/build-cuda" -j"$(nproc)" --target "${TARGETS[@]}"
cmake -S "$SRC" -B "$SRC/build-vulkan" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON \
  -DGGML_VULKAN=ON -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF
cmake --build "$SRC/build-vulkan" -j"$(nproc)" --target "${TARGETS[@]}"
for b in cuda vulkan; do "$SRC/build-$b/bin/llama-cli" --list-devices 2>&1 | tail -3; done
