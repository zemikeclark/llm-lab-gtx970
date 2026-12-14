#!/usr/bin/env bash
# Speculative decoding test on the 35B: llama-server (127.0.0.1 only), chat endpoint, thinking off,
# temperature 0. Two prompts: "copy" (rewrite a given paragraph; n-gram drafts should hit often)
# and "free" (write something new). Usage: spec-test.sh NAME [extra llama-server args...]
set -uo pipefail
name=$1; shift
W=/srv/models/phase7x/spec; mkdir -p $W
B=$HOME/src/llama.cpp-maxwell/build-cuda-maxwell/bin
C=/srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf
PORT=8099
$B/llama-server -m $C --host 127.0.0.1 --port $PORT -ngl 99 -ncmoe 39 -fa on -t 8 -ub 1024 -c 8192 \
  --no-webui "$@" > $W/$name.server.log 2>&1 &
srv=$!
trap 'kill $srv 2>/dev/null; wait $srv 2>/dev/null' EXIT
for i in $(seq 120); do curl -sf http://127.0.0.1:$PORT/health >/dev/null && break; sleep 2; done
python3 -I - "$PORT" "$name" <<'EOF' | tee -a $W/summary.txt
import json, sys, urllib.request
port, name = sys.argv[1], sys.argv[2]
para = open('/srv/models/data/wikitext-2-raw/wiki.test.raw', encoding='utf-8').read()[200:2200]
prompts = {
 "copy": "Rewrite the following text exactly, but fix the spacing around punctuation "
         "(for example ' , ' becomes ', ' and ' @-@ ' becomes '-'). Output only the text.\n\n" + para,
 "free": "Write a 300-word short story about a lighthouse keeper who finds a radio in the sand.",
}
for k, p in prompts.items():
    body = {"messages": [{"role": "user", "content": p}], "max_tokens": 400, "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
          data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=1800))
    t = r.get("timings", {})
    acc = f", draft {t.get('draft_n_accepted')}/{t.get('draft_n')} accepted" if t.get('draft_n') else ""
    print(f"{name} {k}: gen {t.get('predicted_n')} tok at {t.get('predicted_per_second', 0):.2f} tok/s{acc}")
    open(f"/srv/models/phase7x/spec/{name}-{k}.txt", "w").write(r["choices"][0]["message"]["content"])
EOF
