"""Night shift (2026-12-14): 1) Gemma dreams up 24 paintings and SD-Turbo paints them for the pixel office gallery,
2) a GSM8K "smarts" test: the same 50 grade-school math problems for every chat model, scored by the final number.
Uses only the running services (chat 8080, image gateway 8084). Results: labs/phase10/night/."""
import base64, json, os, random, re, subprocess, time, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip()
HERE = os.path.dirname(os.path.abspath(__file__)); GAL = os.path.expanduser("~/llm-lab-gallery"); THUMBS = "/var/lib/llm-lab/office/art/gallery"
os.makedirs(GAL, exist_ok=True)
def post(url, body, timeout=1800):
    r = urllib.request.Request(url, json.dumps(body).encode(), {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=timeout))
def chat(model, msgs, n=200, temp=0.0, think=None):
    b = {"model": model, "messages": msgs, "max_tokens": n, "temperature": temp, "seed": 1}
    if think is not None: b["chat_template_kwargs"] = {"enable_thinking": think}
    m = post("http://127.0.0.1:8080/v1/chat/completions", b)
    return m["choices"][0]["message"].get("content") or "", m.get("timings", {})
def log(f, s):
    with open(os.path.join(HERE, f), "a") as fh: fh.write(s + "\n")
    print(s, flush=True)

# ---- 1. the gallery
moments = re.findall(r"\*\*\d+\. (.+?)\*\*", open(os.path.expanduser("~/llm-lab/docs/drafts/funny-moments.md")).read())
themes = moments + ["a pixel-art office at night with eight tiny workers", "a GTX 970 graphics card as a glowing temple",
    "a robot and a lighthouse keeper playing ping pong", "a bookshelf where the top shelf is cursed", "a TV showing a tiny office",
    "a cozy server room with a cat", "the 35B model as a friendly giant", "a coffee machine that runs on tokens"]
random.seed(14); random.shuffle(themes)
for i, t in enumerate(themes[:24]):
    try:
        p, _ = chat("gemma-4-e2b-fast", [{"role": "user", "content":
            f"Write one vivid image-generation prompt (max 30 words, no quotes) for a painting about: {t}. Pick an art style."}], n=80, temp=0.9)
        p = p.strip().strip('"').replace("\n", " ")[:300]
        s = time.time(); r = post("http://127.0.0.1:8084/v1/images/generations", {"prompt": p})
        png = base64.b64decode(r["data"][0]["b64_json"]); name = f"{i:02d}"
        open(f"{GAL}/{name}.png", "wb").write(png)
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-vf", "scale=32:20", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             input=png, capture_output=True, check=True).stdout
        open(f"{THUMBS}/.{name}.rgb", "wb").write(raw); os.replace(f"{THUMBS}/.{name}.rgb", f"{THUMBS}/{name}.rgb")
        log("gallery.md", f"- **{name}.png** ({time.time()-s:.0f} s) theme: {t} | prompt: {p}")
    except Exception as e: log("gallery.md", f"- {i:02d} failed: {e}")

# ---- 2. GSM8K smarts test
probs = [json.loads(l) for l in open(os.path.expanduser("~/src/gsm8k-test.jsonl"))][:50]
num = lambda s: (re.findall(r"-?\d[\d,]*\.?\d*", s.replace("$", "")) or ["nan"])[-1].replace(",", "").rstrip(".")
for model, think, n in [("office-intern", None, 400), ("qwen0.5b-base", None, 600), ("gemma-4-e2b-fast", None, 1200),
                        ("qwen3.5-4b", True, 6000), ("qwen3.6-35b-a3b-smart", True, 6000)]:
    ok = 0; t0 = time.time(); toks = 0
    for k, pr in enumerate(probs):
        want = pr["answer"].split("####")[-1].strip().replace(",", "")
        try:
            a, tm = chat(model, [{"role": "user", "content": pr["question"] + "\nSolve it step by step, then give the final answer as a number on the last line."}], n=n, think=think)
            toks += tm.get("predicted_n", 0); got = num(a)
            good = got != "nan" and abs(float(got) - float(want)) < 1e-6
        except Exception as e: got, good = f"error {e}"[:40], False
        ok += good
        log(f"gsm8k-{model}.txt", f"{'ok ' if good else 'BAD'} #{k} want {want} got {got}")
    log("gsm8k-summary.md", f"| {model} | {ok}/50 | {(time.time()-t0)/50:.1f} s | {toks/50:.0f} |")
chat("gemma-4-e2b-fast", [{"role": "user", "content": "hi"}], n=2)   # leave the fast model loaded for the morning
log("gsm8k-summary.md", "done " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()))
