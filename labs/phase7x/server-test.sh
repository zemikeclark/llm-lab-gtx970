#!/usr/bin/env bash
# Real-use speed test: llama-server (bound to 127.0.0.1 only), one long prompt (~15k tokens of
# WikiText-2 test) and 256 generated tokens. Reads the server's own timings, so prompt reading and
# decode happen in one process, the way chat will use it.
# Usage: server-test.sh NAME [extra llama-server args...]
set -uo pipefail
name=$1; shift
W=/srv/models/phase7x/server; mkdir -p $W
B=$HOME/src/llama.cpp-maxwell/build-cuda-maxwell/bin
C=/srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf
PORT=8099
$B/llama-server -m $C --host 127.0.0.1 --port $PORT -ngl 99 -fa on -c 20480 --no-webui "$@" \
  > $W/$name.server.log 2>&1 &
srv=$!
trap 'kill $srv 2>/dev/null; wait $srv 2>/dev/null' EXIT
for i in $(seq 120); do curl -sf http://127.0.0.1:$PORT/health >/dev/null && break; sleep 2; done
peak=0
( while kill -0 $srv 2>/dev/null; do nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits; sleep 1; done ) > $W/$name.vram &
python3 -I - "$PORT" > $W/$name.json <<'EOF'
import json, sys, urllib.request
text = open('/srv/models/data/wikitext-2-raw/wiki.test.raw', encoding='utf-8').read()[:62000]
body = {"prompt": text + "\n\nA one-paragraph summary of the articles above:\n",
        "n_predict": 256, "temperature": 0, "cache_prompt": False, "ignore_eos": True}
req = urllib.request.Request(f"http://127.0.0.1:{sys.argv[1]}/completion",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
r = json.load(urllib.request.urlopen(req, timeout=1800))
print(json.dumps({"timings": r["timings"], "text": r["content"][:400]}, indent=1))
EOF
t=$(python3 -I -c "import json,sys; t=json.load(open(sys.argv[1]))['timings']; print(f\"prompt {t['prompt_n']} tok at {t['prompt_per_second']:.1f} tok/s, gen {t['predicted_n']} at {t['predicted_per_second']:.2f} tok/s\")" $W/$name.json)
echo "$name: $t, peak VRAM $(sort -n $W/$name.vram | tail -1) MiB" | tee -a $W/summary.txt
