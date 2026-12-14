#!/usr/bin/env bash
# Phase 5: Gemma 4 E2B QAT Q4_0 on CPU, CUDA and Vulkan, plus a -ngl sweep. Output: markdown tables.
# The model has 35 layers; -ngl 99 means all of them. -fa (Flash Attention) is set explicitly.
set -euo pipefail
L=$HOME/src/llama.cpp
M=/srv/models/gemma-4-E2B_q4_0-it.gguf
R="-p 512 -n 128 -r 3 -o md"
run() { echo; echo "### $1"; shift; "$@" 2>/dev/null | grep -E '^\|'; }
run "CPU, 4 threads"            $L/build-cpu/bin/llama-bench    -m $M -t 4 $R
run "CUDA, all layers, FA off/on" $L/build-cuda/bin/llama-bench -m $M -ngl 99 -fa 0,1 $R
run "Vulkan, all layers, FA off/on" $L/build-vulkan/bin/llama-bench -m $M -ngl 99 -fa 0,1 $R
run "CUDA, -ngl sweep (FA on, 4 CPU threads)" $L/build-cuda/bin/llama-bench -m $M -t 4 -fa 1 \
    -ngl 0,5,10,15,20,25,30,35 $R
