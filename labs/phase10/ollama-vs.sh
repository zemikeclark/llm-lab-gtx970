#!/usr/bin/env bash
# Phase 10: Ollama vs our patched llama.cpp, same GGUF files, same prompt, same GPU.
# Ollama runs from ~/src/ollama on 127.0.0.1:11434 only, as user mike, and is stopped afterwards.
# llama-server.service is stopped during the test so each gets the whole GPU.
set -uo pipefail
O=/home/mike/src/ollama; export OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MODELS=$O/models OLLAMA_NOPRUNE=1
P="Write a 300-word story about a lighthouse keeper who befriends a robot."
run_case() {  # name env...
  local name=$1; shift
  env "$@" $O/bin/ollama serve >$O/serve-$name.log 2>&1 & local pid=$!
  until curl -s 127.0.0.1:11434/api/version >/dev/null; do sleep 1; done
  for m in "${MODELS[@]}"; do
    $O/bin/ollama list | grep -q "^$m" || { printf 'FROM %s\n' "${SRC[$m]}" > $O/Modelfile.$m; $O/bin/ollama create $m -f $O/Modelfile.$m >/dev/null 2>&1 || echo "import failed: $m"; }
    curl -s 127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"hi\",\"stream\":false,\"options\":{\"num_predict\":4}}" >/dev/null  # load + warm
    for r in 1 2; do
      curl -s 127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"$P\",\"stream\":false,\"think\":false,\"options\":{\"num_predict\":256,\"temperature\":0,\"seed\":1,\"num_ctx\":16384}}" \
       | python3 -c "import json,sys; r=json.load(sys.stdin); print(f'$name $m run $r: gen {r[\"eval_count\"]/r[\"eval_duration\"]*1e9:.1f} tok/s, prompt {r[\"prompt_eval_count\"]/max(r[\"prompt_eval_duration\"],1)*1e9:.0f} tok/s')" 2>&1 || echo "$name $m run $r: error"
    done
    $O/bin/ollama ps | tail -n +2 | awk -v n=$name '{print n, "loaded:", $0}'
    nvidia-smi --query-gpu=memory.used --format=csv,noheader | sed "s/^/$name $m vram: /"
    curl -s 127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; sleep 3
  done
  grep -iE "compute capability|library=|offloaded|flash" $O/serve-$name.log | head -6 | cut -c1-220
  kill $pid; wait $pid 2>/dev/null
}
declare -A SRC=([gemma-e2b]=/srv/models/gemma-4-E2B_q4_0-it.gguf [qwen35b]=/srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf)
MODELS=(gemma-e2b qwen35b)
run_case default
run_case fa OLLAMA_FLASH_ATTENTION=1
