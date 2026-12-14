#!/usr/bin/env bash
# Phase 7X benchmarks. Configs from the plan:
#   A  Gemma 4 E2B QAT Q4_0, all in GPU
#   B  Qwen3.5-4B Q4_0, all in GPU
#   C  Qwen3.6-35B-A3B UD-IQ3_XXS, attention + shared weights in GPU, experts of N layers on the CPU
# Builds: stock CUDA, patched CUDA (Maxwell MMVQ patch), Vulkan. FA on, -t 4 (Phase 3 best).
# Run nothing else at the same time: MoE decode depends on the CPU and RAM.
set -uo pipefail
W=/srv/models/phase7x; mkdir -p $W
declare -A BIN=( [stock]=$HOME/src/llama.cpp/build-cuda/bin [maxwell]=$HOME/src/llama.cpp-maxwell/build-cuda-maxwell/bin
                 [vulkan]=$HOME/src/llama.cpp/build-vulkan/bin )
A=/srv/models/gemma-4-E2B_q4_0-it.gguf
Bm=/srv/models/Qwen3.5-4B-Q4_0.gguf
C=/srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf
NCMOE=${NCMOE:-}     # set after the sweep (step 1)
log() { echo "[$(date +%T)] $*"; }
bench() { local o=$1; shift; [ -s $o ] && return; log "$(basename $o)"
  "$@" -fa 1 -t 4 -r 2 -o md > $o.tmp 2>&1; grep -q tg128 $o.tmp && mv $o.tmp $o || { echo "  FAILED, see $o.tmp"; }; }

# 1. Sweep -ncmoe for C on stock CUDA: how many layers' experts stay on the CPU. Record VRAM too.
for n in 40 39 38 37 36; do
  o=$W/ncmoe-$n.md; [ -s $o ] && continue; log "ncmoe $n"
  ${BIN[stock]}/llama-bench -m $C -ngl 99 -ncmoe $n -fa 1 -t 4 -p 512 -n 128 -r 2 -o md > $o.tmp 2>&1 &
  pid=$!; peak=0; while kill -0 $pid 2>/dev/null; do
    u=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits); [ "$u" -gt "$peak" ] && peak=$u; sleep 1; done
  wait $pid; echo "peak VRAM MiB: $peak" >> $o.tmp
  grep -q tg128 $o.tmp && mv $o.tmp $o || echo "  ncmoe $n failed"
done
[ -z "$NCMOE" ] && { log "sweep done; set NCMOE and run again"; exit 0; }

# 2. The gate grid: A, B, C on each build. Depth 0 and 16384 (the 16k context the gate asks for).
for b in stock maxwell vulkan; do
  bench $W/A-$b.md ${BIN[$b]}/llama-bench -m $A  -ngl 99 -p 512 -n 128 -d 0,16384
  bench $W/B-$b.md ${BIN[$b]}/llama-bench -m $Bm -ngl 99 -p 512 -n 128 -d 0,16384
  bench $W/C-$b.md ${BIN[$b]}/llama-bench -m $C  -ngl 99 -ncmoe $NCMOE -p 512 -n 128 -d 0,16384
done
log done
