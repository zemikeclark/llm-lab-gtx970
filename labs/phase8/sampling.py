#!/usr/bin/env python3
"""Phase 8: sampling experiments against llama-server (127.0.0.1 only).

Starts the patched CUDA llama-server with Gemma 4 E2B, then:
  E1 raw next-token probabilities (softmax of the logits, before any sampler)
  E2 temperature: post-sampling probabilities + diversity over 8 seeds
  E3 top-k / top-p / min-p: how many candidates survive, and diversity
  E4 seed: same seed -> same text, different seed -> different text
  E5 repeat penalty: repetition and word variety in a long answer
Writes raw results as JSON to /srv/models/phase8/ and prints a markdown summary.
Run: python3 -I labs/phase8/sampling.py
"""
import json, math, os, subprocess, sys, time, urllib.request, collections

BIN = os.path.expanduser("~/src/llama.cpp-maxwell/build-cuda-maxwell/bin/llama-server")
MODEL = "/srv/models/gemma-4-E2B_q4_0-it.gguf"
PORT = 8098
OUT = "/srv/models/phase8"
URL = f"http://127.0.0.1:{PORT}"


def post(path, body):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))


def chat_prompt(text):
    # Gemma 4's template starts a hidden "thinking" channel by default; turn it off so the
    # first sampled tokens are the answer itself.
    p = post("/apply-template", {"messages": [{"role": "user", "content": text}],
                                 "chat_template_kwargs": {"enable_thinking": False}})["prompt"]
    return p


def complete(prompt, **kw):
    body = {"prompt": prompt, "cache_prompt": True}
    body.update(kw)
    return post("/completion", body)


def top_list(entry, post_sampling):
    """Return [(token, prob)] for one position of completion_probabilities."""
    if post_sampling:
        return [(t["token"], t["prob"]) for t in entry.get("top_probs", [])]
    return [(t["token"], math.exp(t["logprob"])) for t in entry.get("top_logprobs", [])]


def fmt(tok):
    return repr(tok)[1:-1] or "∅"


def main():
    os.makedirs(OUT, exist_ok=True)
    log = open(f"{OUT}/server.log", "w")
    srv = subprocess.Popen([BIN, "-m", MODEL, "--host", "127.0.0.1", "--port", str(PORT), "-ngl", "99",
                            "-fa", "on", "-np", "1", "-c", "4096", "--no-webui"], stdout=log, stderr=log)
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(URL + "/health", timeout=2); break
            except Exception:
                time.sleep(1)
        raw = {}
        P_FRUIT = chat_prompt("Name one fruit. Answer with one word.")
        P_STORY = chat_prompt("Start a story with one sentence about a lighthouse.")
        P_LONG = chat_prompt("Write about the ocean for 250 words.")
        print("Prompt tail (thinking off):", repr(P_FRUIT[-60:]), "\n")

        # E1: raw probabilities, first 4 tokens, greedy
        r = complete(P_STORY, n_predict=4, temperature=0, n_probs=8, post_sampling_probs=False)
        raw["E1"] = r["completion_probabilities"]
        print("## E1. Raw next-token probabilities (story prompt, greedy)\n")
        for i, e in enumerate(r["completion_probabilities"]):
            tops = top_list(e, False)
            print(f"- position {i+1}, chosen `{fmt(e['token'])}`: " +
                  ", ".join(f"`{fmt(t)}` {p:.1%}" for t, p in tops[:6]))
        print()

        # E2: temperature
        print("## E2. Temperature (fruit prompt)\n")
        print("| T | top-1 prob after sampling | tokens with p>1% | distinct answers in 8 seeds | answers |")
        print("|---|---|---|---|---|")
        raw["E2"] = {}
        for T in [0.0, 0.3, 0.7, 1.0, 1.5, 2.0]:
            r = complete(P_FRUIT, n_predict=1, temperature=T, n_probs=20, post_sampling_probs=True,
                         top_k=0, top_p=1.0, min_p=0.0, seed=1)
            tops = top_list(r["completion_probabilities"][0], True)
            outs = [complete(P_FRUIT, n_predict=6, temperature=T, top_k=0, top_p=1.0, min_p=0.0,
                             seed=s)["content"].strip().split("\n")[0][:20] for s in range(1, 9)]
            raw["E2"][T] = {"tops": tops, "outs": outs}
            n1 = sum(1 for _, p in tops if p > 0.01)
            print(f"| {T} | `{fmt(tops[0][0])}` {tops[0][1]:.1%} | {n1} | {len(set(outs))} | "
                  f"{', '.join(sorted(set(outs)))[:90]} |")
        print()

        # E3: truncation samplers at T=1
        print("## E3. top-k, top-p, min-p at T=1 (story prompt, first token)\n")
        print("| setting | candidates left (p>0) | top-1 prob | distinct first 6 tokens, 8 seeds |")
        print("|---|---|---|---|")
        raw["E3"] = {}
        cfgs = [("none", dict(top_k=0, top_p=1.0, min_p=0.0)),
                ("top_k=40", dict(top_k=40, top_p=1.0, min_p=0.0)),
                ("top_k=5", dict(top_k=5, top_p=1.0, min_p=0.0)),
                ("top_p=0.9", dict(top_k=0, top_p=0.9, min_p=0.0)),
                ("top_p=0.5", dict(top_k=0, top_p=0.5, min_p=0.0)),
                ("min_p=0.05", dict(top_k=0, top_p=1.0, min_p=0.05)),
                ("min_p=0.2", dict(top_k=0, top_p=1.0, min_p=0.2)),
                ("llama.cpp default", dict())]
        for name, c in cfgs:
            r = complete(P_STORY, n_predict=1, temperature=1.0, n_probs=50, post_sampling_probs=True, seed=1, **c)
            tops = top_list(r["completion_probabilities"][0], True)
            left = sum(1 for _, p in tops if p > 0)
            outs = [complete(P_STORY, n_predict=6, temperature=1.0, seed=s, **c)["content"] for s in range(1, 9)]
            raw["E3"][name] = {"tops": tops, "outs": outs}
            print(f"| {name} | {left}{'+' if left >= 50 else ''} | {tops[0][1]:.1%} | {len(set(outs))} |")
        print()

        # E4: seed
        a = complete(P_STORY, n_predict=40, temperature=1.0, seed=42)["content"]
        b = complete(P_STORY, n_predict=40, temperature=1.0, seed=42)["content"]
        c = complete(P_STORY, n_predict=40, temperature=1.0, seed=43)["content"]
        raw["E4"] = [a, b, c]
        print("## E4. Seed (T=1, 40 tokens)\n")
        print(f"- seed 42 twice identical: **{a == b}**")
        print(f"- seed 42 vs 43 identical: **{a == c}**")
        print(f"- 42: {a[:110]!r}\n- 43: {c[:110]!r}\n")

        # E5: repeat penalty
        print("## E5. Repeat penalty (ocean, 350 tokens, T=0)\n")
        print("| repeat_penalty | distinct words / words | repeated 3-grams | tok/s |")
        print("|---|---|---|---|")
        raw["E5"] = {}
        for rp in [1.0, 1.1, 1.3, 1.5]:
            r = complete(P_LONG, n_predict=350, temperature=0, repeat_penalty=rp, repeat_last_n=256)
            words = r["content"].lower().split()
            tri = collections.Counter(zip(words, words[1:], words[2:]))
            rep = sum(v - 1 for v in tri.values() if v > 1)
            raw["E5"][rp] = r["content"]
            print(f"| {rp} | {len(set(words))}/{len(words)} = {len(set(words))/max(len(words),1):.2f} | {rep} | "
                  f"{r['timings']['predicted_per_second']:.1f} |")
        print()
        json.dump(raw, open(f"{OUT}/raw.json", "w"), indent=1, default=str)
    finally:
        srv.terminate(); srv.wait()


if __name__ == "__main__":
    main()
