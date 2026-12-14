#!/usr/bin/env python3
"""Intern flywheel, step 2 (weekly, after export_liked.py): retrain the intern when there are enough new liked answers,
and promote the new adapter ONLY if it passes the gate against the current one.

  data   = intern v2 data + liked answers (training part, counted twice)
  train  = same LoRA recipe as intern v2 (CPU, ~15-30 min); the 35B is unloaded first so training never thrashes RAM
  gate   = current vs next on a temporary CPU server (127.0.0.1:8091), prompts NEVER trained on:
           A. held-out liked answers: blind Qwen 4B judge, order shuffled     -> next must win at least half
           B. narrator accuracy on 20 held-out office statuses              -> next may lose at most 1
           C. GSM8K test problems 0-19                                      -> next may lose at most 2
  promote = copy over /srv/models/office-intern-v2-lora-f16.gguf (old one kept as .prev); the narrator restarts after
Report: /var/lib/llm-lab/flywheel/latest.md (the morning report includes it).
"""
import hashlib, json, os, random, re, shutil, subprocess, sys, time, urllib.request

D = "/var/lib/llm-lab/flywheel"; LORA = "/home/mike/llm-lab/labs/phase10/lora"; SRC = "/home/mike/src"
BASE_HF = SRC + "/qwen2.5-0.5b-instruct"; BASE_GGUF = "/srv/models/Qwen2.5-0.5B-Instruct-Q8_0.gguf"
LIVE = "/srv/models/office-intern-v2-lora-f16.gguf"; PY = SRC + "/ft-venv/bin/python"
MIN_NEW = 10; KEY = open("/etc/llm-lab/api-key").read().strip()
sys.path.insert(0, LORA)

def post(url, b, t=900):
    r = urllib.request.Request(url, json.dumps(b).encode(), {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=t))

def report(lines):
    out = "\n".join(f"- {time.strftime('%m-%d %H:%M')} {l}" for l in lines)
    open(D + "/latest.md", "w").write(out + "\n"); print(out); sys.stdout.flush()

def held_out(rid): return int(hashlib.sha256(rid.encode()).hexdigest(), 16) % 5 == 0      # stable 20% split

def grounded(line, st):
    ok = {str(v) for v in st.values() if isinstance(v, (int, float))} | {str(int(v)) for v in st.values() if isinstance(v, float)}
    ok |= {"970", "35", "4", "2", "8", "0", "1"} | set(re.findall(r"\d+", st["time"]))
    return all(n in ok for n in re.findall(r"\d+(?:\.\d+)?", line))

def main():
    liked = [json.loads(l) for l in open(D + "/liked.jsonl")] if os.path.exists(D + "/liked.jsonl") else []
    used = set(json.load(open(D + "/trained_ids.json"))) if os.path.exists(D + "/trained_ids.json") else set()
    new = [r for r in liked if r["id"] not in used]
    if len(new) < MIN_NEW:
        return report([f"waiting: {len(new)} new liked answers since the last training, need {MIN_NEW} (thumbs-up in Open WebUI)"])
    train_rows = [r for r in liked if not held_out(r["id"])]; test_rows = [r for r in liked if held_out(r["id"])][-20:]
    with open(D + "/data_next.jsonl", "w") as f:
        for l in open(LORA + "/data_v2.jsonl"): f.write(l)
        for r in train_rows * 2: f.write(json.dumps({"messages": r["messages"]}) + "\n")
    # never train next to a loaded 35B (RAM thrash, see Phase 10)
    try:
        ms = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/models", headers={"Authorization": "Bearer " + KEY}), timeout=30))["data"]
        for m in ms:
            if m.get("status", {}).get("value") == "loaded" and "35b" in m["id"]: post("http://127.0.0.1:8080/models/unload", {"model": m["id"]})
    except Exception: pass
    out = D + "/next-lora"; shutil.rmtree(out, ignore_errors=True)
    env = dict(os.environ, EPOCHS="2", LR="1e-4", MAXLEN="384", HF_HOME=D + "/hf")
    t0 = time.time()
    r = subprocess.run([PY, "-u", LORA + "/train.py", BASE_HF, D + "/data_next.jsonl", out], env=env, capture_output=True, text=True)
    open(D + "/train.log", "w").write(r.stdout + r.stderr)
    if r.returncode: return report([f"TRAINING FAILED (see {D}/train.log)"])
    nxt = D + "/next-lora-f16.gguf"
    r = subprocess.run([PY, SRC + "/llama.cpp/convert_lora_to_gguf.py", "--base", BASE_HF, "--outtype", "f16", "--outfile", nxt, out], capture_output=True, text=True)
    if r.returncode: return report(["CONVERT FAILED: " + r.stderr.strip().splitlines()[-1][:200]])
    tmin = (time.time() - t0) / 60
    # the gate: both adapters on one temporary CPU server, picked per request
    srv = subprocess.Popen(["/opt/llama.cpp-maxwell/llama-server", "-m", BASE_GGUF, "--lora-scaled", f"{LIVE}:0,{nxt}:0", "-c", "4096", "-np", "1", "-t", "4",
                            "--host", "127.0.0.1", "--port", "8091", "--no-webui"], env=dict(os.environ, LD_LIBRARY_PATH="/opt/llama.cpp-maxwell", CUDA_VISIBLE_DEVICES=""),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try: urllib.request.urlopen("http://127.0.0.1:8091/health", timeout=2); break
            except Exception: time.sleep(2)
        def ask(v, msgs, n):
            b = {"messages": msgs, "temperature": 0, "seed": 1, "max_tokens": n, "lora": [{"id": 0, "scale": float(v == 0)}, {"id": 1, "scale": float(v == 1)}]}
            return post("http://127.0.0.1:8091/v1/chat/completions", b)["choices"][0]["message"]["content"].strip()
        wins = {0: 0, 1: 0}; rnd = random.Random(7)
        for t in test_rows:
            q = t["messages"][0]["content"]; pair = [(v, ask(v, [t["messages"][0]], 300)) for v in (0, 1)]; rnd.shuffle(pair)
            j = post("http://127.0.0.1:8080/v1/chat/completions", {"model": "qwen3.5-4b", "temperature": 0, "max_tokens": 1500, "chat_template_kwargs": {"enable_thinking": True},
                     "messages": [{"role": "user", "content": f"Question: {q}\n\nAnswer 1: {pair[0][1]}\n\nAnswer 2: {pair[1][1]}\n\n"
                                  "Which answer is more correct and more helpful? Answer with just 1 or 2."}]})["choices"][0]["message"]["content"]
            p = re.findall(r"[12]", j)
            if p: wins[pair[int(p[-1]) - 1][0]] += 1
        PROMPT = "Office status: {}\nSay one short line for the office TV."
        sts = [json.loads(l) for l in open(LORA + "/narrator_eval.jsonl")]
        acc = {v: sum(len(l) <= 60 and grounded(l, s) for s in sts for l in [ask(v, [{"role": "user", "content": PROMPT.format(json.dumps(s))}], 60).split("\n")[0]]) for v in (0, 1)}
        probs = [json.loads(l) for l in open(SRC + "/gsm8k-test.jsonl")][:20]
        num = lambda s: (re.findall(r"-?\d[\d,]*\.?\d*", s.replace("$", "")) or ["nan"])[-1].replace(",", "").rstrip(".")
        gsm = {}
        for v in (0, 1):
            ok = 0
            for p in probs:
                got = num(ask(v, [{"role": "user", "content": p["question"] + "\nSolve it step by step, then give the final answer as a number on the last line."}], 400))
                ok += got != "nan" and abs(float(got) - float(p["answer"].split("####")[-1].strip().replace(",", ""))) < 1e-6
            gsm[v] = ok
    finally:
        srv.terminate(); srv.wait(30)
    passed = (not test_rows or wins[1] >= wins[0]) and acc[1] >= acc[0] - 1 and gsm[1] >= gsm[0] - 2
    lines = [f"trained on {len(train_rows)} liked answers (+ intern v2 data) in {tmin:.0f} min; {len(test_rows)} held out",
             f"gate: judge current {wins[0]} vs next {wins[1]}; narrator {acc[0]}/20 vs {acc[1]}/20; GSM8K {gsm[0]}/20 vs {gsm[1]}/20"]
    if passed:
        shutil.copy2(LIVE, LIVE + ".prev"); shutil.copy2(nxt, LIVE + ".tmp"); os.replace(LIVE + ".tmp", LIVE)
        json.dump(sorted(used | {r["id"] for r in liked}), open(D + "/trained_ids.json", "w"))
        open(D + "/promoted", "w").write(time.strftime("%Y-%m-%d %H:%M"))
        lines.append("PROMOTED: the new intern is live (old one kept as .prev)")
    else:
        lines.append("not promoted: the current intern stays (the new one is kept for inspection)")
    report(lines)

if __name__ == "__main__":
    os.environ["TZ"] = "America/New_York"; time.tzset(); main()
