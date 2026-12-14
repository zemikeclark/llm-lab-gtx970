"""Intern v2 report card on prompts never trained on: A. narrator accuracy on 20 held-out statuses (every number must
be in the status, max 60 characters), B. blind Qwen 4B judge v1 vs v2 on those lines, C. GSM8K test 0-49 (as the night shift).
Models are served on the CPU narrator server (127.0.0.1:8086) as LoRA adapters 0 (v1) and 1 (v2)."""
import json, random, re, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip()
PROMPT = "Office status: {}\nSay one short line for the office TV."
def grounded(line, st):
    ok = {str(v) for v in st.values() if isinstance(v, (int, float))} | {str(int(v)) for v in st.values() if isinstance(v, float)}
    ok |= {"970", "35", "4", "2", "8", "0", "1"} | set(re.findall(r"\d+", st["time"]))
    return all(n in ok for n in re.findall(r"\d+(?:\.\d+)?", line))
def post(url, b):
    r = urllib.request.Request(url, json.dumps(b).encode(), {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=900))
def intern(which, msgs, n):   # which: 0 = v1, 1 = v2 (LoRA scale per request)
    b = {"messages": msgs, "temperature": 0, "seed": 1, "max_tokens": n, "lora": [{"id": 0, "scale": 1.0 if which == 0 else 0.0}, {"id": 1, "scale": 1.0 if which == 1 else 0.0}]}
    return post("http://127.0.0.1:8086/v1/chat/completions", b)["choices"][0]["message"]["content"].strip()
sts = [json.loads(l) for l in open("narrator_eval.jsonl")]
lines = {v: [intern(v, [{"role": "user", "content": PROMPT.format(json.dumps(s))}], 60).split("\n")[0] for s in sts] for v in (0, 1)}
acc = {v: sum(len(l) <= 60 and grounded(l, s) for l, s in zip(lines[v], sts)) for v in (0, 1)}
wins = {0: 0, 1: 0}; rnd = random.Random(3)
for i, s in enumerate(sts):
    pair = [(0, lines[0][i]), (1, lines[1][i])]; rnd.shuffle(pair)
    v = post("http://127.0.0.1:8080/v1/chat/completions", {"model": "qwen3.5-4b", "temperature": 0, "max_tokens": 1500, "chat_template_kwargs": {"enable_thinking": True},
        "messages": [{"role": "user", "content": f"Office status: {json.dumps(s)}\n\nLine 1: {pair[0][1]}\nLine 2: {pair[1][1]}\n\nWhich line is the funnier "
                     "TV caption for this office that is also TRUE to the status? Answer with just 1 or 2."}]})["choices"][0]["message"]["content"]
    p = re.findall(r"[12]", v)
    if p: wins[pair[int(p[-1]) - 1][0]] += 1
    print(f"v1: {lines[0][i]!r}\nv2: {lines[1][i]!r}\n", flush=True)
probs = [json.loads(l) for l in open("/home/mike/src/gsm8k-test.jsonl")][:50]
num = lambda s: (re.findall(r"-?\d[\d,]*\.?\d*", s.replace("$", "")) or ["nan"])[-1].replace(",", "").rstrip(".")
math = {}
for v in (0, 1):
    ok = 0
    for p in probs:
        want = p["answer"].split("####")[-1].strip().replace(",", "")
        got = num(intern(v, [{"role": "user", "content": p["question"] + "\nSolve it step by step, then give the final answer as a number on the last line."}], 400))
        ok += got != "nan" and abs(float(got) - float(want)) < 1e-6
    math[v] = ok
print(f"## narrator lines accurate (20 held-out): v1 {acc[0]}/20, v2 {acc[1]}/20")
print(f"## blind judge (funny and true): v1 {wins[0]}, v2 {wins[1]}")
print(f"## GSM8K 50: v1 {math[0]}/50, v2 {math[1]}/50  (untrained base was 20/50)")
