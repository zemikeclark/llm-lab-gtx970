#!/usr/bin/env python3
"""Ask Gemma 4 E2B (running locally on this PC) to write one-liners for the pixel office.
Writes scripts/office-quips.txt (one quip per line, filtered to the office's 3x5 pixel font).
Run: python3 -I scripts/office-quips-gen.py"""
import json, os, re, subprocess, time, urllib.request

BIN = os.path.expanduser("~/src/llama.cpp-maxwell/build-cuda-maxwell/bin/llama-server")
URL = "http://127.0.0.1:8095"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "office-quips.txt")
ALLOWED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,:%/-!?=+'\"()#")
PROMPT = """You are the comedy writer for a tiny pixel-art office that lives inside a 2014 gaming PC.
The PC runs AI language models on an old GTX 970 graphics card with 4 GB of memory.
In the office: 8 little workers are the 8 CPU threads. When the AI is busy they type at their desks;
when idle they play ping pong, nap on the couch or drink coffee. The GTX 970 is a big humming machine
with a spinning fan that glows red when hot. A bookshelf holds the video memory, and its top shelf is
the slow 0.5 GB that everyone avoids. A 35-billion-parameter model squeezes in by keeping most of its
"experts" in normal RAM. Famous office moments: asked to name a fruit, the AI once said "Appleflap";
a benchmark got ruined by its own engineer pushing to GitHub; the chat server set up 4 chairs for 1 visitor.

Write 40 short, funny one-liners the workers might say out loud. Office humor, puns about tokens,
memory, heat, ping pong, old hardware, being a CPU thread. Each line at most 34 characters.
Output only the lines, one per line, no numbering, no emoji."""


def post(path, body):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))


srv = subprocess.Popen([BIN, "-m", "/srv/models/gemma-4-E2B_q4_0-it.gguf", "--host", "127.0.0.1", "--port", "8095",
                        "-ngl", "99", "-fa", "on", "-np", "1", "-c", "4096", "--backend-sampling", "--no-webui"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(120):
        try: urllib.request.urlopen(URL + "/health", timeout=2); break
        except Exception: time.sleep(1)
    lines = []
    for seed in (1, 2, 3):
        p = post("/apply-template", {"messages": [{"role": "user", "content": PROMPT}],
                                     "chat_template_kwargs": {"enable_thinking": False}})["prompt"]
        r = post("/completion", {"prompt": p, "n_predict": 900, "temperature": 1.0, "min_p": 0.1, "seed": seed})
        lines += r["content"].splitlines()
finally:
    srv.terminate(); srv.wait()

seen, keep = set(), []
for l in lines:
    l = re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", l).strip().strip('"').upper()
    l = l.replace("’", "'").replace("“", '"').replace("”", '"').replace("…", "...").replace("—", "-").replace("–", "-")
    if 4 <= len(l) <= 36 and set(l) <= ALLOWED and l not in seen:
        seen.add(l); keep.append(l)
open(OUT, "w").write("# Written by Gemma 4 E2B on this PC (scripts/office-quips-gen.py). One per line.\n" + "\n".join(keep) + "\n")
print(f"{len(keep)} quips kept of {len(lines)} lines -> {OUT}")
print("\n".join(keep[:25]))
