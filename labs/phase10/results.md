# Phase 10: extensions (2026-12-13)

The teaching write-up with the ELI5→ELI18 ladder is `docs/learn/inference-and-rag.md`. This file is the lab record.

## 1. Ollama vs our llama.cpp
Script `labs/phase10/ollama-vs.sh`, raw `ollama-vs.txt`. Ollama v0.40.22 from the GitHub release (SHA256 checked),
run as user mike on 127.0.0.1 only, then stopped and its model copies deleted. Same GGUF files, same prompt, 256 tokens.

| Decode tok/s | Ollama default | Ollama + FA | Ours |
|---|---|---|---|
| Gemma 4 E2B Q4_0 | 56.6 | 63.1 | **68.4** |
| Qwen3.6-35B-A3B | 16.6 | 16.8 | **17.8** (warm) |

- Ollama runs llama.cpp's own `llama-server` inside. It skipped its CUDA 13 build for sm_52 and used CUDA 12.
- Its defaults are FA off and `-b 256 -ub 256`; it uses llama.cpp's automatic "fit" placement.
- **Page-cache trap:** Ollama's import keeps its own 12 GB copy of the model. On 16 GB of RAM that evicted the
  cache mid-run (Ollama 6.1 tok/s), then hit our server right after (13.3 tok/s) until the copy was deleted (17.6–18.0).

## 2. RAG
- `llama-embed.service`: Qwen3-Embedding-0.6B Q8_0 (SHA256 checked), CPU only, 127.0.0.1:8081, same key and sandbox as the chat server.
- Open WebUI's document search is switched to it (engine openai, top-k 5, query instruction prefix).
- Retrieval test `rag_eval.py` (12 questions, right file in the top 3): BM25 10/12, **embeddings 12/12**, hybrid RRF 11/12.

## 3. More tools (mcp-lab)
| Tool | What it does |
|---|---|
| say_on_tv | Puts a message (max 60 characters, one per 10 s) in a pixel-office speech bubble for 20 s. The container can write only `/var/lib/llm-lab/office/inbox` |
| office_status | Live JSON the pixel office publishes each second: temperatures, GPU, VRAM, RAM, loaded model, workers |
| roll_dice | Fair dice (SystemRandom) |
| weather | Open-Meteo, no key, public internet only |
| lab_sql | Read-only DuckDB SQL over the lab brain |
| graph_path, graph_neighbors | Knowledge graph: shortest chain of links, direct neighbours |
| related_notes | Vector search: passages closest in meaning to the one containing a phrase |

## 4. The lab brain (DuckDB 2.0.1)
`labs/phase10/brain/build_brain.py` builds `/var/lib/llm-lab/brain/lab_brain.duckdb` (mounted read-only into mcp-lab):
- `benchmarks`: 87 rows, each with its source file
- `notes`: 172 chunks of lab notes, embedded (1024-d), HNSW index (vss extension)
- `things` + `links`: knowledge graph, 34 nodes and 45 relations (stored both ways)

Query safety: the file is opened read-only, `enable_external_access=false`, then `lock_configuration=true`.
Tested: `read_text('/etc/passwd')`, `read_csv('https://…')`, re-enabling access and `COPY … TO` all fail.

**DuckPGQ (SQL/PGQ graph syntax):** installs and loads, but DuckDB 2.0.1's Python client checks each statement with
its own parser first, so `CREATE PROPERTY GRAPH` is rejected before the extension sees it. Graph search uses a recursive
CTE instead (breadth-first, depth ≤ 6). Example: `Mike's phone --chats via--> Open WebUI --talks to--> llama-server.service
--serves--> Qwen3.5-4B --runs on--> GTX 970`.

**Text-to-SQL agent** (`sql_agent.py`: model writes SQL, the real tool runs it, the model answers, up to 4 rounds).
Qwen3.5-4B got **4/6** correct. Its failures are the classic kinds:
- `COUNT(*)` where it needed the stored value: right syntax, wrong meaning.
- It never found that the answer sits in the `engine` column, wandered into other tables and gave up.

Lesson: the schema description *is* the prompt. Listing column meanings and example values helps more than a bigger model.

## 5. LoRA fine-tune on the CPU ("office intern")
Scripts in `labs/phase10/lora/`: `make_data.py` (215 synthetic chats by Qwen 4B), `train.py` (PEFT LoRA r16, CPU),
`evaluate.py` (blind judge). Base Qwen2.5-0.5B-Instruct (SHA256 checked) converted to Q8_0. The adapter is converted
with `convert_lora_to_gguf.py` (17.6 MB) and served with the `lora =` preset key (presets `qwen0.5b-base`, `office-intern`).
- First run: batch 8 swapped (9 MB/s swap-in, 83% I/O wait, no step in 9 min). Micro-batch 2 × accumulate 4: 10 s/step.
- 81 steps in 845 s. Loss 3.67 → about 1.6.
- Blind judge (Qwen 4B): intern 10/10. Facts graded by hand: 3/4 each (intern said 9 × 6 is "two"; base refused the Mona Lisa).
- Full lesson: `docs/learn/training.md`.

## 6. Voice (talk to it, hear it answer)
`scripts/phase10-voice.sh`. All local, CPU only, user llama, sandboxed, 127.0.0.1:
- **Speech to text:** whisper.cpp v1.9.6 `whisper-server`, model small.en q5_1 (SHA256 checked), port 8082, ffmpeg conversion (`--tmp-dir /tmp`; without it the converter wrote to a read-only working directory and failed).
- **Text to speech:** Piper 1.9.1, voice en_US-lessac-medium (SHA256 checked), behind our own tiny OpenAI-style server `voice/tts_server.py` (key required, MP3 output), port 8083.
- **Round trip:** the PC spoke a 6 s sentence in **0.32 s**, then transcribed its own voice in **4.05 s** word for word ("9 x 6 is 2").
- Open WebUI uses both (engine openai). Phone microphones need HTTPS: `tailscale serve` on 443, tunnel only (ufw `443/tcp on tailscale0`). Waiting on Mike enabling HTTPS in the Tailscale admin console.

## 7. Image generation
`scripts/phase10-images.sh`. stable-diffusion.cpp (CUDA sm_52, gcc-14 host compiler as in Phase 5) serving
SD-Turbo (stabilityai, SHA256 checked; non-commercial community licence, fine for home use), converted to q8_0, 512×512, 4 steps, euler_a, CFG 1.0.
- Weights stay in RAM and visit the GPU only while drawing (`--offload-to-cpu`), dropped after 2 idle minutes.
- `voice/image_gateway.py` (127.0.0.1:8084, the endpoint Open WebUI calls) unloads Qwen 4B or the 35B first if loaded.
  Gemma and the 0.5B models can stay: VRAM peaked at 2.3 GB with Gemma loaded.
- **9–16 s per picture** on the GTX 970.
- The gateway saves a 32×20 thumbnail of the newest picture. The pixel office hangs it on the wall under the window
  as a framed painting (125-colour palette, 5 levels per channel).

## 8. Night shift (2026-12-14, `labs/phase10/night/`)
**Gallery:** Gemma wrote 12 prompts from lab themes and funny moments; SD-Turbo painted each in ~17 s (`gallery.md`,
contact sheet `docs/night-gallery.jpg`, full images in `~/llm-lab-gallery/`, not in the repo). The pixel office rotates them every 5 minutes.
(Only 12 of the planned 24: the theme regex matched only the numbered funny-moment titles.)

**GSM8K smarts test:** first 50 test problems, same prompt for all, scored on the last number in the answer.

| Model | Correct | Time per problem | Tokens per answer |
|---|---|---|---|
| Qwen3.6-35B-A3B (thinking) | **48/50** | 116 s | 1670 |
| Gemma 4 E2B (thinking off) | **46/50** | 6 s | 400 |
| Qwen3.5-4B (thinking) | 39/50 | 93 s | 2800 |
| Qwen2.5-0.5B base | 20/50 | 2 s | 317 |
| Office intern (0.5B + LoRA) | 15/50 | 2 s | 199 |

- **Qwen 4B overthinks:** 9 of its 11 misses have no answer at all. Rerun of #2: `finish_reason: length`, 6000 tokens, 17,724
  characters of thinking, empty answer. Of the problems it finished, it got 39/41. A bigger token budget (or thinking off) would fix it.
- **#12 is a wording trap** ("how many years before he *starts earning* money": breaks even after 12, profit from year 13).
  Gemma and the 35B both answered 12.
- **Gemma is the value champion:** 92% at 6 s, 19x faster than the 35B for 4 points less.
- **The fine-tune cost real ability:** the intern scored 15 vs the base model's 20 (-25%), with shorter answers (199 vs 317 tokens).
  A joke-heavy LoRA taught it to answer quickly and in character instead of working the problem. This is catastrophic
  forgetting measured on a standard test, not just one "9 × 6" anecdote.
