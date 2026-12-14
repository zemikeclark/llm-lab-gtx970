#!/usr/bin/env bash
# Phase 6: quantize Gemma 4 E2B from BF16 myself, with and without an importance matrix (imatrix),
# then measure size, speed, perplexity and KL divergence against BF16. Compare with Google's QAT Q4_0.
# Each step is skipped if its output exists, so the script can be run again after a stop.
# Calibration text (imatrix) = WikiText-2 train. Test text (PPL, KLD) = WikiText-2 test. They do not overlap.
set -euo pipefail
B=$HOME/src/llama.cpp/build-cuda/bin
W=/srv/models/phase6; mkdir -p $W/logs
SRC=/srv/models/gemma-4-E2B-it-BF16.gguf
QAT=/srv/models/gemma-4-E2B_q4_0-it.gguf
TRAIN=/srv/models/data/wikitext-2-raw/wiki.train.raw
TEST=/srv/models/data/wikitext-2-raw/wiki.test.raw
CHUNKS=${CHUNKS:-40}          # 40 x 512 tokens. KLD base file: about 512 KB per scored token (262k vocab)
TYPES=(Q8_0 Q6_K Q4_K_M Q4_0 IQ4_XS Q3_K_M Q2_K)
log() { echo "[$(date +%T)] $*"; }

# 1. Importance matrix from BF16 on the train text.
[ -s $W/imatrix.gguf ] || { log imatrix; $B/llama-imatrix -m $SRC -f $TRAIN --chunks 100 -c 512 \
  -o $W/imatrix.gguf > $W/logs/imatrix.log 2>&1; }

# 2. Quantize. Q8_0 has no imatrix variant: it is near lossless and ignores most of it.
for t in "${TYPES[@]}"; do
  [ -s $W/$t.gguf ] || { log "quantize $t"; $B/llama-quantize $SRC $W/$t.gguf $t > $W/logs/q-$t.log 2>&1; }
  [ $t = Q8_0 ] && continue
  [ -s $W/$t-imat.gguf ] || { log "quantize $t + imatrix"; $B/llama-quantize --imatrix $W/imatrix.gguf \
    $SRC $W/$t-imat.gguf $t > $W/logs/q-$t-imat.log 2>&1; }
done
ln -sf $QAT $W/QAT-Q4_0.gguf

# 3. Quality. The BF16 run writes the reference logits once, then each quant is compared to them.
[ -s $W/base.kld ] || { log "BF16 reference"; $B/llama-perplexity -m $SRC -f $TEST -c 512 --chunks $CHUNKS \
  --kl-divergence-base $W/base.kld > $W/logs/ppl-BF16.log 2>&1; }
# A log is kept only if its run succeeded, so a crash is retried on the next run.
# All layers on the GPU first. Q8_0 runs out of VRAM there, and also with llama.cpp's own fit
# (its estimate says it fits; the cause is not found yet). It works with 20 layers on the GPU.
# Where a layer runs changes speed only: KLD was identical at -ngl 20 and -ngl 0.
gpu_run() {  # gpu_run LOG cmd...   (cmd must not contain -ngl)
  local out=$1; shift
  "$@" -ngl 99 > $out.tmp 2>&1 || { echo "  all layers did not fit, retrying with -ngl 20"; "$@" -ngl 20 > $out.tmp 2>&1; }
  mv $out.tmp $out
}
for f in $W/*.gguf; do
  n=$(basename $f .gguf); [ $n = imatrix ] && continue
  [ -s $W/logs/kld-$n.log ] || { log "KLD $n"; gpu_run $W/logs/kld-$n.log $B/llama-perplexity -m $f -fa on \
    --chunks $CHUNKS --kl-divergence-base $W/base.kld --kl-divergence; }
done

# 4. Speed, all layers on the GPU if they fit, Flash Attention on.
for f in $W/*.gguf; do
  n=$(basename $f .gguf); [ $n = imatrix ] && continue
  [ -s $W/logs/bench-$n.md ] || { log "bench $n"; B2() { $B/llama-bench -m $f -fa 1 -p 512 -n 128 -r 3 -o md "$@"; }
    { B2 -ngl 99 || B2 -ngl 20; } > $W/logs/bench-$n.md.tmp 2>/dev/null; mv $W/logs/bench-$n.md.tmp $W/logs/bench-$n.md; }
done
log done
