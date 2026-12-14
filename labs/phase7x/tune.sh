#!/usr/bin/env bash
# Phase 7X tuning for the 35B MoE on the patched build: threads, ubatch, ncmoe at 16k depth.
# Each config is one llama-bench call, with peak VRAM polled by nvidia-smi. Results in $W.
set -uo pipefail
W=/srv/models/phase7x/tune; mkdir -p $W
B=$HOME/src/llama.cpp-maxwell/build-cuda-maxwell/bin
C=/srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf
run() { local name=$1; shift; local o=$W/$name.md; [ -s $o ] && return
  echo "[$(date +%T)] $name"
  $B/llama-bench -m $C -ngl 99 -fa 1 -r 2 -o md "$@" > $o.tmp 2>&1 & local pid=$! peak=0 u
  while kill -0 $pid 2>/dev/null; do
    u=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits); [ "$u" -gt "$peak" ] && peak=$u; sleep 1; done
  wait $pid; echo "peak VRAM MiB: $peak" >> $o.tmp
  grep -qE 'tg128|pp' $o.tmp && ! grep -q 'error:' $o.tmp && mv $o.tmp $o || echo "  $name failed"; }
# Usage: tune.sh NAME llama-bench-args...   (or no args for the default set below)
if [ $# -gt 0 ]; then run "$@"; exit; fi
for t in 5 7 8; do run t$t-d16k -ncmoe 38 -t $t -p 0 -n 128 -d 16384; done
for ub in 1024 1536; do for n in 38 39; do
  run ub$ub-n$n-d16k -ncmoe $n -t 8 -b 2048 -ub $ub -p 2048 -n 128 -d 16384; done; done
