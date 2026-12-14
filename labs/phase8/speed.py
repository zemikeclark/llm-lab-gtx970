#!/usr/bin/env python3
"""Phase 8: what does sampling cost in tok/s? Greedy vs default chat sampling vs repeat penalty,
with and without --backend-sampling (experimental GPU sampling). 300 tokens, ignore_eos, 3 runs.
Run: python3 -I labs/phase8/speed.py [gemma|35b]"""
import json, os, subprocess, sys, time, urllib.request, statistics

BIN = os.path.expanduser("~/src/llama.cpp-maxwell/build-cuda-maxwell/bin/llama-server")
MODELS = {
    "gemma": ["-m", "/srv/models/gemma-4-E2B_q4_0-it.gguf", "-ngl", "99"],
    "35b": ["-m", "/srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf", "-ngl", "99", "-ncmoe", "38",
            "-t", "8", "-ub", "1024"],
}
PORT = 8097
URL = f"http://127.0.0.1:{PORT}"
SAMPLING = {
    "greedy (T=0)": dict(temperature=0),
    "default chat (T=0.8)": dict(temperature=0.8),
    "T=0.8 + repeat_penalty 1.1": dict(temperature=0.8, repeat_penalty=1.1),
}


def post(path, body):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=900))


def run(model, extra):
    log = open(f"/srv/models/phase8/speed-{model}{'-bs' if extra else ''}.log", "w")
    srv = subprocess.Popen([BIN, *MODELS[model], "--host", "127.0.0.1", "--port", str(PORT), "-fa", "on",
                            "-np", "1", "-c", "4096", "--no-webui", *extra], stdout=log, stderr=log)
    res = {}
    try:
        for _ in range(180):
            try:
                urllib.request.urlopen(URL + "/health", timeout=2); break
            except Exception:
                time.sleep(1)
        prompt = post("/apply-template", {"messages": [{"role": "user", "content": "Write a long essay about rivers."}],
                                          "chat_template_kwargs": {"enable_thinking": False}})["prompt"]
        post("/completion", {"prompt": prompt, "n_predict": 16})  # warm-up
        for name, s in SAMPLING.items():
            v = [post("/completion", {"prompt": prompt, "n_predict": 300, "ignore_eos": True, "seed": i, **s})
                 ["timings"]["predicted_per_second"] for i in range(3)]
            res[name] = (statistics.mean(v), statistics.pstdev(v))
    finally:
        srv.terminate(); srv.wait()
    return res


if __name__ == "__main__":
    model = sys.argv[1] if len(sys.argv) > 1 else "gemma"
    os.makedirs("/srv/models/phase8", exist_ok=True)
    cpu, gpu = run(model, []), run(model, ["--backend-sampling"])
    print(f"### {model}\n\n| sampling | CPU sampling tok/s | --backend-sampling tok/s |\n|---|---|---|")
    for k in SAMPLING:
        print(f"| {k} | {cpu[k][0]:.2f} ± {cpu[k][1]:.2f} | {gpu[k][0]:.2f} ± {gpu[k][1]:.2f} |")
