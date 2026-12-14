#!/usr/bin/env bash
# Phase 9 experiments against the live service (127.0.0.1:8080, key from /etc/llm-lab/api-key).
#  1 raw request  2 streaming: time to first token  3 two users at once (with -np 1 they take turns)
set -euo pipefail
K=$(cat /etc/llm-lab/api-key); U=http://127.0.0.1:8080/v1/chat/completions
M=${1:-gemma-4-e2b-fast}
body() { printf '{"model":"%s","stream":%s,"max_tokens":200,"temperature":0,"chat_template_kwargs":{"enable_thinking":false},"messages":[{"role":"user","content":"%s"}]}' "$M" "$1" "$2"; }
echo "## 1 raw request"
curl -s $U -H "Authorization: Bearer $K" -H 'Content-Type: application/json' -d "$(body false 'Name one fruit. One word.')" \
 | python3 -c 'import json,sys; r=json.load(sys.stdin); print(repr(r["choices"][0]["message"]["content"]), r["timings"]["predicted_per_second"], "tok/s")'
echo "## 2 streaming"
curl -sN $U -H "Authorization: Bearer $K" -H 'Content-Type: application/json' -d "$(body true 'Write a 100-word story about a lighthouse.')" \
 | python3 -c '
import sys,time,json
t0=time.time(); first=None; n=0
for l in sys.stdin:
    if l.startswith("data: {"):
        d=json.loads(l[6:]); c=d["choices"][0]["delta"].get("content") if d["choices"] else None
        if c: n+=1; first=first or time.time()-t0
print(f"first token after {first*1000:.0f} ms, {n} chunks in {time.time()-t0:.1f} s")'
echo "## 3 two users at once"
one() { s=$(date +%s.%N); curl -s $U -H "Authorization: Bearer $K" -H 'Content-Type: application/json' -d "$(body false 'Write a 150-word story about a robot.')" \
 | python3 -c "import json,sys,time; r=json.load(sys.stdin)['timings']; print(f'user $1: {time.time()-$s:.1f} s total, {r[\"predicted_per_second\"]:.1f} tok/s while generating')"; }
s=$(date +%s.%N); one A & sleep 0.2; one B & wait; python3 -c "import time; print(f'both done after {time.time()-$s:.1f} s')"
