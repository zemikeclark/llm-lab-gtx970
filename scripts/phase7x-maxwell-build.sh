#!/usr/bin/env bash
# Phase 7X: third llama.cpp build, CUDA with the Maxwell MMVQ patch.
# Patch: patches/maxwell-mmvq-llama.cpp-v1.1.1.patch, from github.com/Escher2112/llama.cpp-maxwell
# (commit 4290b79, 2026-12-06). Read before use: it only changes the MMVQ launch shape for sm_5x,
# single-token decode (1 warp x 4 rows per block instead of 4 x 1). Not upstream; AI-written.
# The stock source in ~/src/llama.cpp is not touched: the patch goes into a separate worktree.
set -euo pipefail
TAG=${1:-v1.1.1}
SRC=$HOME/src/llama.cpp
WT=$HOME/src/llama.cpp-maxwell
P=$(cd "$(dirname "$0")/.." && pwd)/patches/maxwell-mmvq-llama.cpp-v1.1.1.patch
[ -d "$WT" ] || git -C "$SRC" worktree add --detach "$WT" "$TAG"
if ! grep -q MMVQ_PARAMETERS_MAXWELL "$WT/ggml/src/ggml-cuda/mmvq.cu"; then
  git -C "$WT" apply --check "$P" && git -C "$WT" apply "$P"
fi
git -C "$WT" diff --stat
cmake -S "$WT" -B "$WT/build-cuda-maxwell" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON \
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=52 \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.9/bin/nvcc -DCMAKE_CUDA_HOST_COMPILER=/usr/bin/g++-14 \
  -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=ON
cmake --build "$WT/build-cuda-maxwell" -j"$(nproc)" \
  --target llama-cli llama-bench llama-server llama-perplexity test-backend-ops
