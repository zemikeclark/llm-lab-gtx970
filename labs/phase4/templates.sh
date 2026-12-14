#!/usr/bin/env bash
# Phase 4: the same question with the right chat template, broken ones, and none.
# llama-completion takes the prompt as is (BOS is added by the tool). Greedy, so runs repeat.
set -euo pipefail
B=$HOME/src/llama.cpp/build-cpu/bin
M=/srv/models/Llama-3.2-1B-Instruct-Q4_K_M.gguf
for f in "$(dirname "$0")"/templates/*.txt; do
  echo "===== $(basename "$f" .txt)  ($($B/llama-tokenize -m "$M" -f "$f" --ids --log-disable 2>/dev/null | tr -cd ',' | wc -c) tokens + BOS)"
  $B/llama-completion -m "$M" -f "$f" -e -n 60 --temp 0 -t 4 -no-cnv --no-display-prompt --no-warmup 2>/dev/null | tr '\n' ' ' | cut -c1-400
  echo
done
