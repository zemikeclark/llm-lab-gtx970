"""'auto' model for Open WebUI: picks the best local model per message and forwards the request (streaming kept).
 1. tools in the request              -> qwen3.5-4b   (best tool caller, Phase 9M)
 2. message is "hard" (see below)     -> qwen3.6-35b-a3b-smart
 3. otherwise                         -> gemma-4-e2b-fast
 Sticky: in an ongoing chat it keeps the model that is already loaded, unless the new message clearly needs another.
 "Hard" is judged by meaning, not keywords: the message is embedded (Qwen3-Embedding on the CPU, port 8081) and compared
 with labelled examples (k nearest neighbours). It never needs the GPU, so it never forces a model swap.
 127.0.0.1:8087, same API key as llama-server."""
import json, math, os, re, sys, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
KEY = open("/etc/llm-lab/api-key").read().strip(); LLM = "http://127.0.0.1:8080"; EMB = "http://127.0.0.1:8081"
FAST, TOOLS, SMART = "gemma-4-e2b-fast", "qwen3.5-4b", "qwen3.6-35b-a3b-smart"
NAMES = {FAST: "Gemma (fast)", TOOLS: "Qwen 4B (tools)", SMART: "Qwen 35B (smart)"}
EASY = ["hi, how are you?", "what's a good name for a cat?", "give me a quick dinner idea", "what is the capital of Australia?",
 "write a short thank-you note to my neighbor", "translate 'good morning' into Spanish", "tell me a joke about computers",
 "summarize this paragraph in one sentence", "what's 15% of 80?", "how do I boil an egg?", "suggest three names for a fantasy football team",
 "what does GPU stand for?", "rewrite this sentence to sound friendlier", "who wrote Pride and Prejudice?", "what's a fun fact about octopuses?",
 "how many ounces are in a cup?", "give me a packing list for a weekend trip", "what rhymes with orange?", "make this email shorter",
 "what's the difference between a latte and a cappuccino?"]
HARD = ["a bat and a ball cost $1.10 in total and the bat costs $1 more than the ball; how much is the ball? explain carefully",
 "prove that the square root of 2 is irrational", "write a Python function that finds the longest palindromic substring and explain its complexity",
 "this code throws a KeyError sometimes, find the bug and explain why", "plan a 5-day trip to Japan for 4 people with a budget of $6000, two kids, and one person who can't walk far",
 "compare buying vs leasing a car over 6 years with these numbers and recommend one", "think hard: three boxes are all labeled wrong, one has apples, one oranges, one both; how few picks to fix the labels?",
 "explain how public-key cryptography works and why it is secure", "solve this system of equations step by step: 3x + 2y = 16, x - y = 2",
 "design a database schema for a library with loans, holds and late fees", "what are the tradeoffs between microservices and a monolith for a 5-person startup?",
 "a train leaves at 3pm at 60 mph, another at 4pm at 80 mph from the same station; when does the second catch up?",
 "analyze the pros and cons of these three job offers given my priorities", "write a bash script that backs up a folder daily and keeps the last 7 copies",
 "why does the Monty Hall problem favor switching? walk me through it", "debug this SQL query that returns duplicate rows",
 "estimate how many piano tuners there are in Chicago, showing your reasoning", "I have 10 jobs with deadlines and durations; find the best order",
 "explain the difference between correlation and causation with a tricky example", "refactor this 200-line function into smaller pieces"]
def embed(texts, query=False):
    if query: texts = ["Instruct: Classify how much careful reasoning this request needs\nQuery:" + t for t in texts]
    r = urllib.request.Request(EMB + "/v1/embeddings", json.dumps({"input": texts}).encode(), {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    out = [d["embedding"] for d in json.load(urllib.request.urlopen(r, timeout=120))["data"]]
    return [[x / math.sqrt(sum(y * y for y in v)) for x in v] for v in out]
BANK = None
def bank():
    global BANK
    if BANK is None: BANK = list(zip(embed(EASY + HARD, True), [0] * len(EASY) + [1] * len(HARD)))
    return BANK
def hardness(text, k=7):
    """Share of the k most similar labelled examples that are 'hard' (0..1)."""
    q = embed([text[:2000]], True)[0]
    near = sorted(bank(), key=lambda b: -sum(a * c for a, c in zip(q, b[0])))[:k]
    return sum(l for _, l in near) / k
def loaded():
    try:
        r = urllib.request.Request(LLM + "/models", headers={"Authorization": "Bearer " + KEY})
        return next((m["id"] for m in json.load(urllib.request.urlopen(r, timeout=5))["data"] if m.get("status", {}).get("value") == "loaded"), None)
    except Exception: return None
def text_of(c): return c if isinstance(c, str) else " ".join(p.get("text", "") for p in c if isinstance(p, dict))
def choose(body):
    msgs = body.get("messages", []); users = [text_of(m.get("content", "")) for m in msgs if m.get("role") == "user"]
    last = users[-1] if users else ""
    if body.get("tools"): return TOOLS, "tools are on"
    if re.search(r"\b(think hard|think carefully|use the (big|smart) model)\b", last, re.I): return SMART, "you asked it to think hard"
    h = hardness(last); cur = loaded()
    if len(users) > 1 and cur in (FAST, SMART, TOOLS) and 0.3 <= h <= 0.7: return cur, f"follow-up, staying on the loaded model (hardness {h:.2f})"
    return (SMART, f"hard request (hardness {h:.2f})") if h > 0.5 else (FAST, f"everyday request (hardness {h:.2f})")
class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def _ok(self):
        if self.headers.get("Authorization", "") == "Bearer " + KEY: return True
        self._send(401, b'{"error":"bad key"}'); return False
    def do_GET(self):
        if self._ok(): self._send(200, json.dumps({"object": "list", "data": [{"id": "auto", "object": "model", "owned_by": "llm-lab"}]}).encode())
    def do_POST(self):
        if not self._ok(): return
        if not self.path.rstrip("/").endswith("/chat/completions"): return self._send(404, b"{}")
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        model, why = choose(body); body["model"] = model
        note = f"🧭 *auto → {NAMES[model]}: {why}*\n\n"
        print(time.strftime("%H:%M:%S"), model, why, flush=True)
        req = urllib.request.Request(LLM + "/v1/chat/completions", json.dumps(body).encode(), {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
        try: up = urllib.request.urlopen(req, timeout=1800)
        except urllib.error.HTTPError as e: return self._send(e.code, e.read())
        if not body.get("stream"):
            r = json.load(up)
            try: r["choices"][0]["message"]["content"] = note + (r["choices"][0]["message"].get("content") or "")
            except Exception: pass
            return self._send(200, json.dumps(r).encode())
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Cache-Control", "no-cache"); self.end_headers()
        first = {"id": "auto-note", "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"role": "assistant", "content": note}}]}
        self.wfile.write(b"data: " + json.dumps(first).encode() + b"\n\n"); self.wfile.flush()
        for line in up:
            self.wfile.write(line); self.wfile.flush()
    def log_message(self, *a): pass
if __name__ == "__main__":
    if sys.argv[1:2] == ["--test"]:
        tests = [json.loads(l) for l in open(sys.argv[2])]; ok = 0; t0 = time.time()
        for t in tests:
            h = hardness(t["prompt"]); got = "hard" if h > 0.5 else "easy"; ok += got == t["want"]
            print(f"{'ok ' if got == t['want'] else 'BAD'} {h:.2f} {t['want']:4} {t['prompt'][:70]}")
        print(f"## router: {ok}/{len(tests)} correct, {(time.time() - t0) / len(tests) * 1000:.0f} ms per message (CPU embeddings)")
    else:
        bank(); ThreadingHTTPServer(("127.0.0.1", 8087), H).serve_forever()
