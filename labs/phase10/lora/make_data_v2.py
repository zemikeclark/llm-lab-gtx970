"""Intern v2 data: three verified parts. Output data_v2.jsonl (+ narrator_eval.jsonl, 20 held-out statuses).
 1. narrator: fake-but-realistic office_status snapshots -> one TV line by Qwen 4B; a code check drops any line whose
    numbers are not in the status, that is too long, or that has characters the TV font can't draw
 2. math: 150 GSM8K TRAIN problems with their human-written solutions (calculator notes removed) + a short sign-off
 3. persona: v1 rows that the 35B finds free of false real-world claims"""
import json, random, re, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip(); R = random.Random(2)
def chat(model, msgs, temp, n, think=False):
    b = {"model": model, "messages": msgs, "temperature": temp, "max_tokens": n, "chat_template_kwargs": {"enable_thinking": think}}
    r = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(b).encode(), {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=900))["choices"][0]["message"]["content"].strip()
def status(r):
    live = r.random() < 0.4; model = r.choice(["GEMMA E2B", "QWEN 4B", "QWEN 35B", "server off"])
    if model == "server off": live = False
    desks = r.randint(5, 8) if live and model == "QWEN 35B" else r.randint(0, 3) if not live else r.randint(1, 4)
    util = r.randint(85, 100) if live else r.randint(0, 12)
    vram = {"GEMMA E2B": 1900, "QWEN 4B": 3050, "QWEN 35B": 3150, "server off": 300}[model] + r.randint(-150, 150)
    brk = 8 - desks
    return {"time": f"2026-12-{r.randint(14, 20)} {r.randint(0, 23):02d}:{r.choice(['05', '17', '32', '48'])} EST",
            "cpu_temp_c": r.randint(55, 78) if desks > 4 else r.randint(38, 52), "gpu_temp_c": r.randint(62, 80) if live else r.randint(33, 45),
            "gpu_util_pct": util, "gpu_power_w": round(40 + util * 1.3 + r.randint(-5, 5)), "vram_used_mib": vram, "vram_total_mib": 4096,
            "ram_used_gib": round(r.uniform(3, 14), 1), "workers_at_desks": desks, "workers_on_break": brk,
            "ping_pong": [0, 1] if brk >= 2 else [], "chat_model": model, "chat_live": live}
FONT_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,!?'-:%/()+=\"")
def grounded(line, st):
    ok = {str(v) for v in st.values() if isinstance(v, (int, float))} | {str(int(v)) for v in st.values() if isinstance(v, float)}
    ok |= {"970", "35", "4", "2", "8", "0", "1"} | set(re.findall(r"\d+", st["time"]))
    return all(n in ok for n in re.findall(r"\d+(?:\.\d+)?", line))
SYS = ("You are the intern in a pixel-art office shown on a TV. The office IS the llm-lab PC: 8 workers are the 8 CPU threads "
       "(at desks = busy, on break = idle, ping pong players listed by number), the big GTX 970 machine in the corner is the GPU. "
       "Write ONE funny line, max 55 characters, about one or two facts from the status. Any number you mention must be copied "
       "exactly from the status. Never invent facts. No emojis, no hashtags.")
PROMPT = "Office status: {}\nSay one short line for the office TV."
rows = []
# 1. narrator
# checkpoints: every model answer is saved as it arrives, so a stopped run resumes where it was (same random statuses)
import os, time
def ckpt(name): return [json.loads(l) for l in open(name)] if os.path.exists(name) else []
done_n = ckpt("ckpt_narrator.jsonl"); t0 = time.time()
cand = 0; kept = []
while len(kept) < 150 and cand < 400:
    st = status(R); cand += 1
    if cand <= len(done_n): line = done_n[cand - 1]["line"]
    else:
        line = chat("qwen3.5-4b", [{"role": "system", "content": SYS}, {"role": "user", "content": PROMPT.format(json.dumps(st))}], 0.9, 60)
        line = line.strip().strip('"').split("\n")[0]
        with open("ckpt_narrator.jsonl", "a") as f: f.write(json.dumps({"line": line}) + "\n")
        if cand % 20 == 0: print(f"  narrator candidate {cand}, kept {len(kept)}, {(time.time() - t0) / (cand - len(done_n)):.1f} s each", flush=True)
    if len(line) <= 60 and set(line) <= FONT_OK and grounded(line, st): kept.append((st, line))
print(f"narrator: kept {len(kept)} of {cand} candidates ({cand - len(kept)} failed the code check)", flush=True)
rows += [{"messages": [{"role": "user", "content": PROMPT.format(json.dumps(s))}, {"role": "assistant", "content": l}]} for s, l in kept]
ev = random.Random(99)
with open("narrator_eval.jsonl", "w") as f:
    for _ in range(20): f.write(json.dumps(status(ev)) + "\n")
# 2. math
SIGN = ["Numbers crunched, fans spinning!", "Calculated faster than a ping pong rally.", "Filed under: solved.", "The GPU would be proud.", "Back to my desk!"]
probs = [json.loads(l) for l in open("/home/mike/src/gsm8k-train.jsonl")]; R.shuffle(probs)
for p in probs[:150]:
    steps, ans = p["answer"].split("####"); steps = re.sub(r"<<[^>]*>>", "", steps).strip()
    rows.append({"messages": [{"role": "user", "content": p["question"] + "\nSolve it step by step, then give the final answer as a number on the last line."},
                              {"role": "assistant", "content": f"{steps}\n{R.choice(SIGN)}\nAnswer: {ans.strip()}"}]})
print("math: 150", flush=True)
# 3. persona, fact-checked by the 35B
v1 = [json.loads(l) for l in open("data.jsonl")]; good = 0; bad = []
done_p = ckpt("ckpt_persona.jsonl"); t0 = time.time()
for k, r in enumerate(v1):
    q, a = r["messages"][0]["content"], r["messages"][1]["content"]
    if k < len(done_p): v = done_p[k]["v"]
    else:
      v = chat("qwen3.6-35b-a3b-smart", [{"role": "user", "content": f"Reply: {a}\n\nDoes this reply state anything factually FALSE about the real world "
             "(math, science, history, hardware specs such as how many threads an i7-4770K has)? Playful jokes about an imaginary office are fine. Answer only YES or NO."}], 0, 5)
      with open("ckpt_persona.jsonl", "a") as f: f.write(json.dumps({"v": v}) + "\n")
      if k % 20 == 0: print(f"  persona {k}/{len(v1)}, {(time.time() - t0) / (k + 1 - len(done_p)):.1f} s each", flush=True)
    if "NO" in v.upper() and "YES" not in v.upper(): rows.append(r); good += 1
    else: bad.append(a[:100])
print(f"persona: kept {good} of {len(v1)}; dropped examples:", *bad[:6], sep="\n  ", flush=True)
random.Random(5).shuffle(rows)
with open("data_v2.jsonl", "w") as f:
    for r in rows: f.write(json.dumps(r) + "\n")
print("total rows", len(rows))
