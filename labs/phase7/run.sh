#!/usr/bin/env bash
# Phase 7: KV cache and context. Two models with very different KV designs:
#   Gemma 4 E2B QAT Q4_0: 15 of 35 layers keep KV (20 share), 3 full + 12 sliding-window, 1 KV head.
#   Llama 3.2 1B Q4_K_M: 16 layers, 8 KV heads of 64, all full attention.
# Logs go to /srv/models/phase7/. Each step is skipped if its log exists (written only on success).
set -uo pipefail
B=$HOME/src/llama.cpp/build-cuda/bin
W=/srv/models/phase7; mkdir -p $W
G=/srv/models/gemma-4-E2B_q4_0-it.gguf
L=/srv/models/Llama-3.2-1B-Instruct-Q4_K_M.gguf
TEST=/srv/models/data/wikitext-2-raw/wiki.test.raw
log() { echo "[$(date +%T)] $*"; }
keep() { mv "$1.tmp" "$1"; }

# 1. Context limit: load with -fit off (no automatic shrinking), all layers on the GPU, one token.
#    Records whether it fits, and the KV and compute buffer sizes from the log.
for m in G L; do M=${!m}
  for kv in f16 q8_0; do
    for c in 4096 16384 32768 49152 65536 98304 131072; do
      o=$W/ctx-$m-$kv-$c.log; [ -s $o ] && continue
      log "context $m $kv $c"
      $B/llama-completion -m $M -ngl 99 -fa on -fit off -c $c -ctk $kv -ctv $kv -n 1 -p "Hi" -no-cnv \
        --no-warmup -lv 4 > $o.tmp 2>&1; echo "exit=$?" >> $o.tmp; keep $o
    done
  done
done

# 2. Speed against context depth, Flash Attention off and on. -d fills the cache first.
#    One llama-bench call per setting, so an out-of-memory case is recorded as a row, not lost.
for m in G L; do M=${!m}; o=$W/depth-$m.md; [ -s $o ] && continue
  log "depth $m"
  for fa in 0 1; do for d in 0 4096 16384 32768; do
    r=$($B/llama-bench -m $M -ngl 99 -fa $fa -d $d -p 512 -n 128 -r 2 -o md 2>&1)
    if grep -q 'tg128' <<<"$r"; then grep -E 'pp512|tg128' <<<"$r"
    else echo "| fa $fa | depth $d | FAILED: $(grep -o -m1 'allocating [0-9.]* MiB[^:]*: cudaMalloc failed: out of memory' <<<"$r" || echo error) |"; fi
  done; done > $o.tmp; keep $o
done

# 3. Speed by KV cache type at depth 16384 (quantized V needs Flash Attention, so FA on).
for m in G L; do M=${!m}
  for kv in f16 q8_0 f8_e4m3 q4_0; do o=$W/kvtype-$m-$kv.md; [ -s $o ] && continue
    log "kv type $m $kv"
    $B/llama-bench -m $M -ngl 99 -fa 1 -ctk $kv -ctv $kv -d 16384 -p 512 -n 128 -r 2 -o md > $o.tmp 2>/dev/null && keep $o
  done
done

# 4. Quality by KV cache type: KLD of Gemma QAT against the Phase 6 BF16 reference (ctx 512).
#    f16 KV is the Phase 6 result; the change from it is the cost of the quantized cache.
for kv in f16 q8_0 f8_e4m3 q4_0; do o=$W/kld-kv-$kv.log; [ -s $o ] && continue
  log "kld kv $kv"
  $B/llama-perplexity -m $G -ngl 99 -fa on -ctk $kv -ctv $kv --chunks 40 \
    --kl-divergence-base /srv/models/phase6/base.kld --kl-divergence > $o.tmp 2>&1 && keep $o
done
log done
