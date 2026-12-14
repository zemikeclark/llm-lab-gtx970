#!/usr/bin/env bash
# Phase 4: count tokens for each sample with several tokenizers. No BOS token, so counts are text only.
set -euo pipefail
B=$HOME/src/llama.cpp/build-cpu/bin/llama-tokenize
V=$HOME/src/llama.cpp/models
D=$(dirname "$0")
VOCABS=(gpt-2 llama-spm llama-bpe qwen35 gemma-4)
printf '%-9s %6s' sample bytes; for v in "${VOCABS[@]}"; do printf ' %9s' "$v"; done; echo
for f in "$D"/samples/*.txt; do
  n=$(basename "$f" .txt); printf '%-9s %6s' "$n" "$(wc -c < "$f")"
  for v in "${VOCABS[@]}"; do
    c=$($B -m "$V/ggml-vocab-$v.gguf" -f "$f" --no-bos --ids --log-disable 2>/dev/null | tr -cd ',' | wc -c)
    printf ' %9s' $((c + 1))
  done; echo
done
# Vocab sizes: python3 gguf_vocab.py ~/src/llama.cpp/models/ggml-vocab-*.gguf
