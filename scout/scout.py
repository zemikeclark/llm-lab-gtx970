#!/usr/bin/env python3
"""llm-lab MODEL SCOUT.

  scout.py bench   nightly: time a fixed prompt on Gemma through the chat server; flag a slowdown > 10% vs the 7-day median
  scout.py scout   weekly: new llama.cpp release? new GGUF chat models from trusted publishers that fit the GTX 970?
                   The best new candidate is downloaded (size cap, sha256 checked against Hugging Face), then tested on
                   a temporary loopback server: decode speed + 20 GSM8K problems, next to Gemma on the same problems.
Never runs while someone is chatting. Writes /var/lib/llm-lab/scout/{bench.jsonl,latest.md,reports/}.
Runs sandboxed (llm-scout*.service): no LAN access, writes only its own folders.
"""
import hashlib, json, os, re, statistics, subprocess, sys, time, urllib.request

D = "/var/lib/llm-lab/scout"; DL = "/srv/models/scout"
API = "http://127.0.0.1:8080"; KEY = open("/etc/llm-lab/api-key").read().strip()
OPT = "/opt/llama.cpp-maxwell"; OUR_TAG = "v1.1.1"
TRUSTED = ["ggml-org", "unsloth", "bartowski", "Qwen", "google", "lmstudio-community"]
GPU_MAX = 3.3e9          # a dense model file must fit next to the KV cache in 4 GB (3.5 fast)
RAM = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
MOE_MAX = RAM - 4e9 if RAM > 30e9 else 14e9    # MoE file must sit in RAM next to the OS (16 GB now, 32 GB after the upgrade)
GSM = "/var/lib/llm-lab/scout/gsm8k-test.jsonl"

def get(url, data=None, key=True, timeout=60):
    h = {"User-Agent": "llm-lab-scout", "Content-Type": "application/json"}
    if key and url.startswith(API): h["Authorization"] = "Bearer " + KEY
    r = urllib.request.Request(url, json.dumps(data).encode() if data is not None else None, h)
    return json.load(urllib.request.urlopen(r, timeout=timeout))

def loaded():
    return next((m["id"] for m in get(API + "/models")["data"] if m.get("status", {}).get("value") == "loaded"), None)

def busy():
    m = loaded()
    if not m: return False
    t = urllib.request.urlopen(urllib.request.Request(API + "/metrics?model=" + m, headers={"Authorization": "Bearer " + KEY}), timeout=10).read().decode()
    x = re.search(r"^llamacpp:requests_processing\s+([\d.]+)", t, re.M)
    return bool(x and float(x[1]) > 0)

PROMPT = [{"role": "user", "content": "Write a 300-word story about a lighthouse keeper who adopts a seagull."}]

def bench():
    if busy(): return note("bench skipped: someone is chatting")
    r = get(API + "/v1/chat/completions", {"model": "gemma-4-e2b-fast", "messages": PROMPT, "temperature": 0, "max_tokens": 256}, timeout=600)
    r = get(API + "/v1/chat/completions", {"model": "gemma-4-e2b-fast", "messages": PROMPT, "temperature": 0, "max_tokens": 256}, timeout=600)  # 2nd run: warm
    t = r["timings"]; ev = {"t": time.time(), "model": "gemma-4-e2b-fast", "gen_tps": round(t["predicted_per_second"], 1), "n": t["predicted_n"]}
    hist = [json.loads(l) for l in open(D + "/bench.jsonl")] if os.path.exists(D + "/bench.jsonl") else []
    week = [h["gen_tps"] for h in hist if ev["t"] - h["t"] < 7 * 86400]
    med = statistics.median(week) if week else None
    ev["slow"] = bool(med and ev["gen_tps"] < 0.9 * med)
    with open(D + "/bench.jsonl", "a") as f: f.write(json.dumps(ev) + "\n")
    note(f"nightly speed: Gemma {ev['gen_tps']} tok/s" + (f" (7-day median {med:.1f})" if med else "") + (" SLOWER THAN USUAL" if ev["slow"] else ""))

def note(s):
    print(s)
    lines = open(D + "/latest.md").read().splitlines() if os.path.exists(D + "/latest.md") else []
    lines = [l for l in lines if not l.startswith("- " + s.split(":")[0] + ":")] + [f"- {s.split(':')[0]}: {time.strftime('%m-%d %H:%M')} {s.split(':', 1)[1].strip() if ':' in s else s}"]
    open(D + "/latest.md", "w").write("\n".join(lines[-12:]) + "\n")

def candidates():
    seen = json.load(open(D + "/seen.json")) if os.path.exists(D + "/seen.json") else []
    out = []
    for a in TRUSTED:
        try: ms = get(f"https://huggingface.co/api/models?author={a}&filter=gguf&pipeline_tag=text-generation&sort=createdAt&direction=-1&limit=15")
        except Exception as e: print("HF error", a, e); continue
        for m in ms:
            age = time.time() - time.mktime(time.strptime(m["createdAt"][:19], "%Y-%m-%dT%H:%M:%S"))
            if age > 21 * 86400 or m["id"] in seen: continue
            try: files = get(f"https://huggingface.co/api/models/{m['id']}/tree/main")
            except Exception: continue
            ggufs = {f["path"]: f for f in files if f["path"].endswith(".gguf") and "lfs" in f and "mmproj" not in f["path"].lower()}
            moe = bool(re.search(r"A\d+(\.\d+)?B|MoE", m["id"], re.I))
            # dense: Q4_0 decodes fastest on Maxwell; MoE: the smallest sensible quant, since most of it lives in RAM
            prefs = ("UD-IQ3_XXS", "IQ3_XXS", "UD-Q2_K_XL", "IQ2_M", "Q3_K_S", "Q4_0") if moe else ("Q4_0", "Q4_K_M", "IQ4_NL", "Q4_K_S")
            pick = next((f for q in prefs for p, f in ggufs.items() if q in p and "-of-" not in p), None)
            if not pick: continue
            out.append({"id": m["id"], "file": pick["path"], "size": pick["lfs"]["size"], "sha256": pick["lfs"]["oid"], "moe": moe,
                        "fit": "GPU" if not moe and pick["lfs"]["size"] <= GPU_MAX else "MoE offload" if moe and pick["lfs"]["size"] < MOE_MAX else "too big",
                        "created": m["createdAt"][:10], "downloads": m.get("downloads", 0)})
    return out, seen

def solve(url, model, p):
    body = {"model": model, "messages": [{"role": "user", "content": p["question"] + "\nSolve it step by step. End with 'Answer: <number>'."}],
            "temperature": 0, "max_tokens": 1024, "chat_template_kwargs": {"enable_thinking": False}}
    try: txt = get(url + "/v1/chat/completions", body, timeout=600)["choices"][0]["message"]["content"] or ""
    except Exception: return False
    nums = re.findall(r"-?\d[\d,]*\.?\d*", txt.split("Answer:")[-1]) or re.findall(r"-?\d[\d,]*\.?\d*", txt)
    want = p["answer"].split("####")[-1].strip().replace(",", "")
    return bool(nums) and nums[-1].replace(",", "").rstrip(".") == want

def test(c):
    """Download (checked), then decode speed + GSM8K-20 on a temporary loopback server; Gemma on the same 20 as reference."""
    os.makedirs(DL, exist_ok=True)
    for f in os.listdir(DL): os.remove(os.path.join(DL, f))          # keep only one scouted model on disk
    path = os.path.join(DL, os.path.basename(c["file"]))
    url = f"https://huggingface.co/{c['id']}/resolve/main/{c['file']}"
    h = hashlib.sha256(); n = 0
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "llm-lab-scout"}), timeout=60) as r, open(path, "wb") as f:
        while b := r.read(1 << 20):
            n += len(b); h.update(b); f.write(b)
            if n > GPU_MAX * 1.05: raise RuntimeError("download larger than announced")
    if h.hexdigest() != c["sha256"]: os.remove(path); raise RuntimeError("sha256 mismatch: file deleted")
    probs = [json.loads(l) for l in open(GSM)][:20]
    ref = os.path.join(D, "gemma-gsm20.json")
    if not os.path.exists(ref):
        json.dump(sum(solve(API, "gemma-4-e2b-fast", p) for p in probs), open(ref, "w"))
    gemma = json.load(open(ref))
    m = loaded()
    if m: get(API + "/models/unload", {"model": m})                   # free the GPU for the test
    env = dict(os.environ, LD_LIBRARY_PATH=OPT)
    srv = subprocess.Popen([OPT + "/llama-server", "-m", path, "-ngl", "99", "-fa", "on", "-c", "4096", "-np", "1", "--backend-sampling",
                            "--host", "127.0.0.1", "--port", "8090"], env=env, stdout=subprocess.DEVNULL, stderr=open(D + "/test-server.log", "w"))
    try:
        for _ in range(120):
            try: get("http://127.0.0.1:8090/health"); break
            except Exception: time.sleep(2)
        r = get("http://127.0.0.1:8090/v1/chat/completions", {"messages": PROMPT, "temperature": 0, "max_tokens": 256}, timeout=600)
        r = get("http://127.0.0.1:8090/v1/chat/completions", {"messages": PROMPT, "temperature": 0, "max_tokens": 256}, timeout=600)
        tps = r["timings"]["predicted_per_second"]
        score = sum(solve("http://127.0.0.1:8090", "x", p) for p in probs)
    finally:
        srv.terminate(); srv.wait(30)
    get(API + "/v1/chat/completions", {"model": "gemma-4-e2b-fast", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1})  # Gemma back
    return {"tps": round(tps, 1), "gsm20": score, "gemma_gsm20": gemma}

def scout():
    lines = [f"# Model scout {time.strftime('%Y-%m-%d')}", ""]
    try:
        tag = get("https://api.github.com/repos/ggml-org/llama.cpp/releases/latest")["tag_name"]
        lines.append(f"- llama.cpp: latest release {tag}, ours {OUR_TAG}" + ("" if tag == OUR_TAG else " -> NEW RELEASE: rebuild + re-run the Maxwell patch check (Phase 7X) before switching"))
    except Exception as e: lines.append(f"- llama.cpp release check failed: {e}")
    cands, seen = candidates()
    lines += ["", "## New GGUF chat models (last 3 weeks, trusted publishers)"]
    lines += [f"- {c['id']} `{c['file']}` {c['size'] / 1e9:.1f} GB, fit: {c['fit']}, {c['downloads']} downloads" for c in cands] or ["- none"]
    gpu = sorted([c for c in cands if c["fit"] == "GPU"], key=lambda c: -c["downloads"])
    if gpu:
        c = gpu[0]
        if busy(): lines.append(f"\nTest of {c['id']} skipped: someone is chatting.")
        else:
            try:
                r = test(c); seen.append(c["id"])
                verdict = ("WORTH A LOOK: as good or better at math than Gemma" if r["gsm20"] >= r["gemma_gsm20"] else "not better than Gemma at math")
                lines += ["", f"## Tested: {c['id']}", f"- decode {r['tps']} tok/s (Gemma ~68)", f"- GSM8K 20: {r['gsm20']}/20 (Gemma {r['gemma_gsm20']}/20)", f"- verdict: {verdict}",
                          "- the file stays in /srv/models/scout until the next scout run; nothing was added to the chat menu"]
            except Exception as e:
                lines.append(f"\nTest of {c['id']} failed: {e}"); seen.append(c["id"])
    json.dump(seen[-500:], open(D + "/seen.json", "w"))
    os.makedirs(D + "/reports", exist_ok=True)
    open(f"{D}/reports/{time.strftime('%Y-%m-%d')}.md", "w").write("\n".join(lines) + "\n")
    note("weekly scout: " + (f"{len(cands)} new models, see reports/{time.strftime('%Y-%m-%d')}.md"))
    print("\n".join(lines))

if __name__ == "__main__":
    os.environ["TZ"] = "America/New_York"; time.tzset()
    if sys.argv[1] == "list":                     # dry run: candidates only, no download, no GPU
        for c in candidates()[0]: print(c["fit"], c["id"], c["file"], f"{c['size'] / 1e9:.1f} GB", c["created"])
    else: {"bench": bench, "scout": scout}[sys.argv[1]]()
