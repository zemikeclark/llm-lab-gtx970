#!/usr/bin/env python3
"""Does --backend-sampling give the same results as CPU sampling, or does it silently skip samplers?
Greedy (T=0) so the only randomness-free difference can come from the samplers themselves.
Run: python3 -I labs/phase8/bs-check.py"""
import json, os, subprocess, time, urllib.request

BIN = os.path.expanduser("~/src/llama.cpp-maxwell/build-cuda-maxwell/bin/llama-server")
URL = "http://127.0.0.1:8096"
CASES = {"rp1.0": dict(temperature=0, repeat_penalty=1.0),
         "rp1.5": dict(temperature=0, repeat_penalty=1.5, repeat_last_n=256),
         "T0.8 seed7": dict(temperature=0.8, seed=7),
         "T0.8 seed7 rp1.3": dict(temperature=0.8, seed=7, repeat_penalty=1.3)}


def post(path, body):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))


def run(extra):
    srv = subprocess.Popen([BIN, "-m", "/srv/models/gemma-4-E2B_q4_0-it.gguf", "--host", "127.0.0.1", "--port", "8096",
                            "-ngl", "99", "-fa", "on", "-np", "1", "-c", "4096", "--no-webui", *extra],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            try: urllib.request.urlopen(URL + "/health", timeout=2); break
            except Exception: time.sleep(1)
        p = post("/apply-template", {"messages": [{"role": "user", "content": "Write about the ocean for 250 words."}],
                                     "chat_template_kwargs": {"enable_thinking": False}})["prompt"]
        return {k: post("/completion", {"prompt": p, "n_predict": 200, **v})["content"] for k, v in CASES.items()}
    finally:
        srv.terminate(); srv.wait()


cpu, gpu = run([]), run(["--backend-sampling"])
for k in CASES:
    same = cpu[k] == gpu[k]
    n = next((i for i, (a, b) in enumerate(zip(cpu[k], gpu[k])) if a != b), min(len(cpu[k]), len(gpu[k])))
    print(f"{k:18} CPU==GPU: {same}" + ("" if same else f" (first difference at char {n})"))
print("penalty has an effect on CPU:", cpu["rp1.0"] != cpu["rp1.5"], "| on GPU:", gpu["rp1.0"] != gpu["rp1.5"])
json.dump({"cpu": cpu, "gpu": gpu}, open("/srv/models/phase8/bs-check.json", "w"), indent=1)
