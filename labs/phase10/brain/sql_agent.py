"""Phase 10: text-to-SQL agent test. The model gets the lab_sql tool (schema in its description), writes SQL,
the real tool runs it (mcp-lab on 127.0.0.1:8103), the model reads the rows and answers. Up to 4 tool rounds.
Score: does the final answer contain the expected number?"""
import json, sys, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip(); MK = open("/etc/llm-lab/mcpo-key").read().strip()
MODEL = sys.argv[1]
spec = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8103/openapi.json", headers={"Authorization": "Bearer " + MK})))
desc = spec["paths"]["/lab_sql"]["post"]["description"]
TOOLS = [{"type": "function", "function": {"name": "lab_sql", "description": desc,
          "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}}]
Q = [("What was the fastest decode speed we ever measured for the 35B model, in tok/s?", "19.1"),
     ("How much faster is the Maxwell patch than stock CUDA for Qwen3.5-4B decode (tg128, no long context), in tok/s?", "9.3"),
     ("What was the peak VRAM in MiB with -ncmoe 36?", "3454"),
     ("How many tool calls out of 20 did Gemma get right on the hard set?", "17"),
     ("What is the Wi-Fi throughput we measured?", "41"),
     ("Which got the most RAG hits: keyword, embedding or hybrid search, and how many?", "12")]
def post(url, body, key):
    r = urllib.request.Request(url, json.dumps(body).encode(), {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=900))
ok = 0
for q, want in Q:
    msgs = [{"role": "user", "content": q}]; sqls = []
    for _ in range(4):
        m = post("http://127.0.0.1:8080/v1/chat/completions", {"model": MODEL, "messages": msgs, "tools": TOOLS, "temperature": 0, "max_tokens": 3000}, KEY)["choices"][0]["message"]
        msgs.append({k: v for k, v in m.items() if k in ("role", "content", "tool_calls")})
        if not m.get("tool_calls"): break
        for tc in m["tool_calls"]:
            sql = json.loads(tc["function"]["arguments"]).get("query", ""); sqls.append(sql)
            res = post("http://127.0.0.1:8103/lab_sql", {"query": sql}, MK)
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": str(res)[:3000]})
    ans = (m.get("content") or "").strip(); good = want in ans.replace(",", ""); ok += good
    print(f"{'ok ' if good else 'BAD'} {q}\n    SQL x{len(sqls)}: {sqls[-1][:150] if sqls else '(none)'}\n    -> {ans[:160]!r}", flush=True)
print(f"## {MODEL}: {ok}/{len(Q)} answered correctly")
