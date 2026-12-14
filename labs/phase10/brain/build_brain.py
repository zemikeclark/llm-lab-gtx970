"""Phase 10: the "lab brain", one DuckDB file with three kinds of data:
  1. benchmarks  - every key measurement (plain SQL tables, for text-to-SQL)
  2. notes       - lab notes chunked and embedded (Qwen3-Embedding, 1024-d), HNSW index from the vss extension
  3. things/links - a knowledge graph of parts, software, models, settings; queried with SQL/PGQ (duckpgq)
Numbers are copied from the results files named in the `source` column. Run on the host:
  sg llama -c "~/src/ft-venv/bin/python labs/phase10/brain/build_brain.py /var/lib/llm-lab/brain/lab_brain.duckdb" """
import glob, json, os, sys, urllib.request, duckdb
OUT = sys.argv[1]
if os.path.exists(OUT): os.remove(OUT)
c = duckdb.connect(OUT)
B = [  # phase, model, engine, setting, metric, value, unit, source
 (2, None, "GTX 970", "VRAM below 3.4 GB", "memory bandwidth", 147, "GB/s", "labs/phase2/results.md"),
 (2, None, "GTX 970", "VRAM above 3.4 GB (slow segment)", "memory bandwidth", 20.4, "GB/s", "labs/phase2/results.md"),
 (3, None, "DDR3-1600 dual channel", "system RAM", "memory bandwidth", 22.7, "GB/s", "labs/phase3/results.md"),
 (3, "Llama 3.2 1B Q4_K_M", "llama.cpp CPU", "default", "decode", 26, "tok/s", "labs/phase3/results.md"),
 (5, "Gemma 4 E2B Q4_0", "llama.cpp CUDA stock", "FA on", "decode", 64.6, "tok/s", "labs/phase5/results.md"),
 (5, "Gemma 4 E2B Q4_0", "llama.cpp Vulkan", "FA on", "decode", 62, "tok/s", "labs/phase5/results.md"),
 (7, "Gemma 4 E2B Q4_0", "llama.cpp CUDA", "context 131072, f16 KV", "KV cache size", 780, "MiB", "labs/phase7/results.md"),
]
for model, rows in {"Gemma 4 E2B Q4_0": [("stock", 1752, 64.34, 673, 52.57), ("patched", 1796, 69.49, 676, 56.01), ("Vulkan", 680, 62.92, 142, 44.20)],
                    "Qwen3.5-4B Q4_0": [("stock", 341, 33.77, 59.1, 29.72), ("patched", 340, 43.10, 59.0, 37.22), ("Vulkan", 117, 39.22, 23.7, 24.31)],
                    "Qwen3.6-35B-A3B IQ3_XXS": [("stock", 130.6, 16.78, 99.7, 12.82), ("patched", 130.3, 18.40, 100.8, 13.62), ("Vulkan", 49.0, 15.43, 41.8, 13.30)]}.items():
    for b, pp, tg, pp16, tg16 in rows:
        eng = {"stock": "llama.cpp CUDA stock", "patched": "llama.cpp CUDA + Maxwell patch", "Vulkan": "llama.cpp Vulkan"}[b]
        st = "llama-bench, -ncmoe 38" if "35B" in model else "llama-bench, all layers on GPU"
        B += [(7.5, model, eng, st, "prefill (pp512)", pp, "tok/s", "labs/phase7x/results.md"),
              (7.5, model, eng, st, "decode (tg128)", tg, "tok/s", "labs/phase7x/results.md"),
              (7.5, model, eng, st + ", 16k context", "prefill (pp512)", pp16, "tok/s", "labs/phase7x/results.md"),
              (7.5, model, eng, st + ", 16k context", "decode (tg128)", tg16, "tok/s", "labs/phase7x/results.md")]
for n, mib, pp, tg in [(40, 2326, 112.8, 15.75), (39, 2626, 129.4, 16.56), (38, 2930, 130.7, 16.85), (37, 3192, 131.2, 16.90), (36, 3454, 132.2, 16.85)]:
    s = f"llama-bench, -ncmoe {n}"
    B += [(7.5, "Qwen3.6-35B-A3B IQ3_XXS", "llama.cpp CUDA", s, "peak VRAM", mib, "MiB", "labs/phase7x/results.md"),
          (7.5, "Qwen3.6-35B-A3B IQ3_XXS", "llama.cpp CUDA", s, "decode (tg128)", tg, "tok/s", "labs/phase7x/results.md")]
for s, pp, tg, mib in [("server, 15k prompt, -t 4 -ub 512 -ncmoe 38", 102.9, 16.84, 3281), ("server, 15k prompt, -t 8 -ub 512 -ncmoe 38", 102.8, 17.64, 3281),
                       ("server, 15k prompt, -t 8 -ub 1024 -ncmoe 39", 139.7, 17.38, 3047), ("server, 15k prompt, -t 8 -ub 1024 -ncmoe 38 -np 1 (final)", 140, 17.6, 3159)]:
    B += [(7.5, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server + Maxwell patch", s, "prefill", pp, "tok/s", "labs/phase7x/results.md"),
          (7.5, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server + Maxwell patch", s, "decode", tg, "tok/s", "labs/phase7x/results.md"),
          (7.5, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server + Maxwell patch", s, "peak VRAM", mib, "MiB", "labs/phase7x/results.md")]
B += [(8, "Gemma 4 E2B Q4_0", "llama-server", "CPU sampling + repeat penalty", "decode", 54.6, "tok/s", "labs/phase8/results.md"),
      (8, "Gemma 4 E2B Q4_0", "llama-server", "--backend-sampling + repeat penalty", "decode", 68.0, "tok/s", "labs/phase8/results.md"),
      (8, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server", "CPU sampling + repeat penalty", "decode", 18.1, "tok/s", "labs/phase8/results.md"),
      (8, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server", "--backend-sampling + repeat penalty", "decode", 19.1, "tok/s", "labs/phase8/results.md"),
      (9, "Gemma 4 E2B Q4_0", "llama-server service", "streaming", "time to first token", 85, "ms", "labs/phase9/results.md"),
      (9, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server service", "streaming", "time to first token", 2500, "ms", "labs/phase9/results.md"),
      (9, "Gemma 4 E2B Q4_0", "llama-server service", "2 users at once, -np 1", "second user total time", 5.2, "s", "labs/phase9/results.md"),
      (9, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server router", "swap from Gemma", "model swap time", 60, "s", "labs/phase9/results.md"),
      (9.5, "Gemma 4 E2B Q4_0", "llama-server", "10 tools, 20 hard prompts", "tool calls correct", 17, "of 20", "labs/phase9m/results.md"),
      (9.5, "Qwen3.5-4B Q4_0", "llama-server", "10 tools, 20 hard prompts", "tool calls correct", 20, "of 20", "labs/phase9m/results.md"),
      (9.5, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server", "10 tools, 20 hard prompts", "tool calls correct", 19, "of 20", "labs/phase9m/results.md"),
      (10, "Gemma 4 E2B Q4_0", "Ollama 0.40.22", "defaults (FA off)", "decode", 56.6, "tok/s", "labs/phase10/ollama-vs.txt"),
      (10, "Gemma 4 E2B Q4_0", "Ollama 0.40.22", "OLLAMA_FLASH_ATTENTION=1", "decode", 63.1, "tok/s", "labs/phase10/ollama-vs.txt"),
      (10, "Gemma 4 E2B Q4_0", "llama-server + Maxwell patch", "service presets", "decode", 68.4, "tok/s", "labs/phase10/ollama-vs.txt"),
      (10, "Qwen3.6-35B-A3B IQ3_XXS", "Ollama 0.40.22", "OLLAMA_FLASH_ATTENTION=1", "decode", 16.8, "tok/s", "labs/phase10/ollama-vs.txt"),
      (10, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server + Maxwell patch", "service presets, warm cache", "decode", 17.8, "tok/s", "labs/phase10/ollama-vs.txt"),
      (10, "Qwen3.6-35B-A3B IQ3_XXS", "llama-server + Maxwell patch", "right after Ollama, cold page cache", "decode", 13.3, "tok/s", "labs/phase10/ollama-vs.txt"),
      (10, "Qwen3-Embedding-0.6B", "BM25 keyword search", "12 questions, top 3", "right file found", 10, "of 12", "labs/phase10/rag-eval.txt"),
      (10, "Qwen3-Embedding-0.6B", "embedding search", "12 questions, top 3", "right file found", 12, "of 12", "labs/phase10/rag-eval.txt"),
      (10, "Qwen3-Embedding-0.6B", "hybrid (RRF)", "12 questions, top 3", "right file found", 11, "of 12", "labs/phase10/rag-eval.txt"),
      (0, None, "Wi-Fi", "-35 dBm", "throughput", 41, "Mbit/s", "labs/taskW/results.md"),
      (0, None, "Ethernet", "gigabit", "throughput", 660, "Mbit/s", "labs/taskW/results.md")]
c.sql("CREATE TABLE benchmarks (phase DOUBLE, model TEXT, engine TEXT, setting TEXT, metric TEXT, value DOUBLE, unit TEXT, source TEXT)")
c.executemany("INSERT INTO benchmarks VALUES (?,?,?,?,?,?,?,?)", B)
# ---- notes with embeddings + HNSW
KEY = open("/etc/llm-lab/api-key").read().strip()
def embed(texts):
    out = []
    for i in range(0, len(texts), 16):
        r = urllib.request.Request("http://127.0.0.1:8081/v1/embeddings", json.dumps({"input": texts[i:i+16]}).encode(),
                                   {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
        out += [d["embedding"] for d in json.load(urllib.request.urlopen(r, timeout=900))["data"]]
    return out
files = sorted(glob.glob("labs/*/results.md") + glob.glob("docs/*.md") + glob.glob("docs/learn/*.md") + glob.glob("docs/journal/*.md"))
chunks = [(f, i // 750, open(f).read()[i:i+900]) for f in files for i in range(0, max(1, len(open(f).read()) - 150), 750)]
E = embed([t for _, _, t in chunks])
c.sql("CREATE TABLE notes (file TEXT, chunk INT, text TEXT, embedding FLOAT[1024])")
c.executemany("INSERT INTO notes VALUES (?,?,?,?)", [(f, k, t, e) for (f, k, t), e in zip(chunks, E)])
c.sql("INSTALL vss; LOAD vss; SET hnsw_enable_experimental_persistence = true;"
      "CREATE INDEX notes_hnsw ON notes USING HNSW (embedding) WITH (metric = 'cosine')")
# ---- knowledge graph
T = {"GTX 970": "hardware", "i7-4770K": "hardware", "16 GB DDR3 RAM": "hardware", "SSD /srv/models": "hardware", "Panasonic TV": "hardware",
     "NVIDIA driver 580": "software", "CUDA 12.9": "software", "llama.cpp v1.1.1": "software", "Maxwell patch": "software",
     "Open WebUI": "software", "Docker": "software", "Tailscale": "software", "ufw firewall": "software", "Ollama": "software", "DuckDB": "software",
     "Gemma 4 E2B": "model", "Qwen3.5-4B": "model", "Qwen3.6-35B-A3B": "model", "Qwen3-Embedding-0.6B": "model", "Qwen2.5-0.5B office intern": "model",
     "llama-server.service": "service", "llama-embed.service": "service", "llm-dashboard (pixel office)": "service", "MCP tool containers": "service",
     "Flash Attention": "setting", "-np 1": "setting", "--backend-sampling": "setting", "-ncmoe 38": "setting", "Q4_0": "setting", "-ub 1024": "setting",
     "Mike's phone": "client", "Mike": "person", "Claude": "person", "Escher2112": "person"}
L = [("NVIDIA driver 580", "drives", "GTX 970"), ("CUDA 12.9", "needs", "NVIDIA driver 580"), ("llama.cpp v1.1.1", "built with", "CUDA 12.9"),
     ("Maxwell patch", "patches", "llama.cpp v1.1.1"), ("Escher2112", "wrote", "Maxwell patch"), ("Maxwell patch", "speeds up", "GTX 970"),
     ("llama-server.service", "runs", "llama.cpp v1.1.1"), ("llama-server.service", "uses", "Maxwell patch"), ("llama-server.service", "serves", "Gemma 4 E2B"),
     ("llama-server.service", "serves", "Qwen3.5-4B"), ("llama-server.service", "serves", "Qwen3.6-35B-A3B"), ("llama-embed.service", "serves", "Qwen3-Embedding-0.6B"),
     ("llama-embed.service", "runs on", "i7-4770K"), ("Gemma 4 E2B", "runs on", "GTX 970"), ("Qwen3.5-4B", "runs on", "GTX 970"),
     ("Qwen3.6-35B-A3B", "attention on", "GTX 970"), ("Qwen3.6-35B-A3B", "experts in", "16 GB DDR3 RAM"), ("Qwen3.6-35B-A3B", "computed by", "i7-4770K"),
     ("Qwen3.6-35B-A3B", "needs", "-ncmoe 38"), ("Qwen3.6-35B-A3B", "needs", "-ub 1024"), ("llama-server.service", "needs", "-np 1"),
     ("-np 1", "keeps on", "Flash Attention"), ("llama-server.service", "uses", "--backend-sampling"), ("Gemma 4 E2B", "quantized as", "Q4_0"),
     ("Qwen3.5-4B", "quantized as", "Q4_0"), ("Q4_0", "fastest on", "GTX 970"), ("Gemma 4 E2B", "stored on", "SSD /srv/models"),
     ("Qwen3.6-35B-A3B", "stored on", "SSD /srv/models"), ("Open WebUI", "runs in", "Docker"), ("Open WebUI", "talks to", "llama-server.service"),
     ("Open WebUI", "embeds documents with", "llama-embed.service"), ("Open WebUI", "calls", "MCP tool containers"), ("MCP tool containers", "run in", "Docker"),
     ("MCP tool containers", "read", "DuckDB"), ("ufw firewall", "protects", "Open WebUI"), ("Tailscale", "connects", "Mike's phone"),
     ("Mike's phone", "chats via", "Open WebUI"), ("Mike", "owns", "Mike's phone"), ("llm-dashboard (pixel office)", "shows on", "Panasonic TV"),
     ("llm-dashboard (pixel office)", "watches", "llama-server.service"), ("Ollama", "wraps", "llama.cpp v1.1.1"), ("Claude", "built", "llm-dashboard (pixel office)"),
     ("Claude", "tuned", "llama-server.service"), ("Mike", "approved", "Tailscale"), ("Qwen2.5-0.5B office intern", "trained on", "i7-4770K")]
c.sql("CREATE TABLE things (id INT PRIMARY KEY, name TEXT, kind TEXT)")
ids = {n: i for i, n in enumerate(T)}
c.executemany("INSERT INTO things VALUES (?,?,?)", [(i, n, T[n]) for n, i in ids.items()])
c.sql("CREATE TABLE links (src INT, dst INT, rel TEXT)")
c.executemany("INSERT INTO links VALUES (?,?,?)", [(ids[a], ids[b], r) for a, r, b in L] + [(ids[b], ids[a], "(reverse) " + r) for a, r, b in L])
try:   # DuckPGQ loads, but this DuckDB's Python parser rejects CREATE PROPERTY GRAPH; graph tools use a recursive CTE instead
    c.sql("INSTALL duckpgq FROM community; LOAD duckpgq;")
    c.sql("CREATE PROPERTY GRAPH lab VERTEX TABLES (things) EDGE TABLES (links SOURCE KEY (src) REFERENCES things (id) "
          "DESTINATION KEY (dst) REFERENCES things (id) LABEL link)")
except duckdb.Error as e:
    print("note: property graph skipped:", str(e).splitlines()[0])
for t in ("benchmarks", "notes", "things", "links"): print(t, c.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
c.close()
