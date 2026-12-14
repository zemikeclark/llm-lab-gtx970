"""Phase 10 RAG retrieval test: can search find the right lab file for a question?
Chunks every results file and doc (~900 characters, 150 overlap), then for 12 questions with a known answer
file compares: keyword search (BM25) vs meaning search (Qwen3-Embedding-0.6B on 127.0.0.1:8081) vs both (hybrid).
Score: is a chunk from the right file in the top 3?"""
import glob, json, math, re, time, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip()
FILES = sorted(glob.glob("labs/*/results.md") + ["docs/hardware.md", "docs/security.md"])
Q = [("How fast does Gemma generate text with the Maxwell patch?", "labs/phase7x/results.md"),
     ("Why does llama-server need one parallel slot?", "labs/phase7x/results.md"),
     ("How much of the TV picture is cut off at the edges?", "labs/taskR/results.md"),
     ("How fast is the wireless connection?", "labs/taskW/results.md"),
     ("Does sampling on the GPU change the output or the speed?", "labs/phase8/results.md"),
     ("What happens to memory speed near the top of the graphics card's VRAM?", "labs/phase2/results.md"),
     ("Which quantization type decodes fastest on this old GPU?", "labs/phase6/results.md"),
     ("How much memory does the attention cache take at the full context length?", "labs/phase7/results.md"),
     ("Which local model was most accurate at choosing tools?", "labs/phase9m/results.md"),
     ("How long does switching to the big model take in the chat site?", "labs/phase9/results.md"),
     ("How much memory bandwidth does the system RAM have?", "labs/phase3/results.md"),
     ("Can the web fetch tool reach the home router?", "labs/phase9m/results.md")]
chunks = []
for f in FILES:
    t = open(f, encoding="utf-8").read()
    for i in range(0, max(1, len(t) - 150), 750): chunks.append((f, t[i:i + 900]))
def embed(texts):
    out = []
    for i in range(0, len(texts), 16):
        r = urllib.request.Request("http://127.0.0.1:8081/v1/embeddings", json.dumps({"input": texts[i:i + 16]}).encode(),
                                   {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
        out += [d["embedding"] for d in json.load(urllib.request.urlopen(r, timeout=600))["data"]]
    return [[x / math.sqrt(sum(y * y for y in v)) for x in v] for v in out]
tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())
docs = [tok(c) for _, c in chunks]; N = len(docs); avg = sum(map(len, docs)) / N
df = {}
for d in docs:
    for w in set(d): df[w] = df.get(w, 0) + 1
def bm25(q):
    qs = tok(q); sc = []
    for d in docs:
        s = 0
        for w in qs:
            if w in df:
                tf = d.count(w); idf = math.log(1 + (N - df[w] + .5) / (df[w] + .5))
                s += idf * tf * 2.2 / (tf + 1.2 * (.25 + .75 * len(d) / avg))
        sc.append(s)
    return sc
t0 = time.time(); E = embed([c for _, c in chunks]); te = time.time() - t0
inst = "Instruct: Given a question about a home AI lab, retrieve the notes passage that answers it\nQuery:"
QE = embed([inst + q for q, _ in Q])
rank = lambda sc: sorted(range(N), key=lambda i: -sc[i])
hit = {"keyword": 0, "meaning": 0, "hybrid": 0}
for (q, want), qe in zip(Q, QE):
    kw = bm25(q); em = [sum(a * b for a, b in zip(qe, e)) for e in E]
    rk, re_ = rank(kw), rank(em)
    rrf = [0.0] * N                                  # reciprocal-rank fusion
    for r in (rk, re_):
        for pos, i in enumerate(r): rrf[i] += 1 / (60 + pos)
    res = {"keyword": rk, "meaning": re_, "hybrid": rank(rrf)}
    line = []
    for k, r in res.items():
        ok = want in [chunks[i][0] for i in r[:3]]; hit[k] += ok; line.append(f"{k}:{'ok' if ok else '--'}")
    print(f"{q[:60]:60} {' '.join(line)}  (top meaning: {chunks[re_[0]][0]})")
print(f"## {N} chunks from {len(FILES)} files, embedded in {te:.1f} s on CPU")
print("## top-3 hits: " + ", ".join(f"{k} {v}/{len(Q)}" for k, v in hit.items()))
