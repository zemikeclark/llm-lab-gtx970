#!/usr/bin/env bash
# Tune the Maxwell patch's two compile-time knobs for the GTX 970 (it was tuned on a Quadro M4000).
#   NWARPS = warps per block, RPB = rows per block, for single-token MMVQ on sm_5x.
# Patch default: 1/4. Stock llama.cpp generic: 4/1.
# Each variant is a separate build dir on the same patched source (the macros are #ifndef guarded).
# Phase 1 builds everything first, phase 2 benchmarks with the machine otherwise quiet.
set -uo pipefail
S=$HOME/src/llama.cpp-maxwell; W=/srv/models/phase7x/patch-sweep; mkdir -p $W
VARIANTS="1x2 1x8 2x2 2x4 1x16"
for v in $VARIANTS; do
  nw=${v%x*}; rpb=${v#*x}; bd=$S/build-mx-$v
  [ -x $bd/bin/llama-bench ] && continue
  echo "[$(date +%T)] build $v"
  cmake -S $S -B $bd -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=52 \
    -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.9/bin/nvcc -DCMAKE_CUDA_HOST_COMPILER=/usr/bin/g++-14 \
    -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF \
    -DCMAKE_CUDA_FLAGS="-DGGML_CUDA_MMVQ_MAXWELL_NWARPS=$nw -DGGML_CUDA_MMVQ_MAXWELL_RPB=$rpb" > $W/cmake-$v.log 2>&1 &&
  cmake --build $bd -j 8 --target llama-bench > $W/build-$v.log 2>&1 || echo "  build $v failed"
done
A=/srv/models/gemma-4-E2B_q4_0-it.gguf; Bm=/srv/models/Qwen3.5-4B-Q4_0.gguf
C=/srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf
for v in base $VARIANTS; do
  [ $v = base ] && bin=$S/build-cuda-maxwell/bin || bin=$S/build-mx-$v/bin
  o=$W/bench-$v.md; [ -s $o ] && continue; echo "[$(date +%T)] bench $v"
  { $bin/llama-bench -m $A  -ngl 99 -fa 1 -t 4 -p 0 -n 128 -r 3 -o md
    $bin/llama-bench -m $Bm -ngl 99 -fa 1 -t 4 -p 0 -n 128 -r 3 -o md
    $bin/llama-bench -m $C  -ngl 99 -ncmoe 38 -fa 1 -t 8 -p 0 -n 128 -r 3 -o md; } > $o.tmp 2>&1
  [ $(grep -c tg128 $o.tmp) = 3 ] && mv $o.tmp $o || echo "  bench $v failed"
done
echo "[$(date +%T)] done"
for v in base $VARIANTS; do printf '%-5s' $v; grep tg128 $W/bench-$v.md 2>/dev/null | awk -F'|' '{printf "  %s", $(NF-1)}'; echo; done
