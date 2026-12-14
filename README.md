# llm-lab: a 35B-parameter chat model on a 2014 gaming PC

A home lab that turned an HP desktop with a **GTX 970 (4 GB, Maxwell, 2014)** into a local LLM box.
Every number here was measured on this machine, with the scripts in this repo, and every claim has a
results file behind it.

**Why:** to learn how local AI works end to end, from drivers to agents, and to give a family a private
assistant whose conversations never leave the house. Built in gated phases with Claude (Anthropic) as the
engineering partner, with the owner approving every security step.

| Model | What it is | Decode tok/s | At 16k context |
|---|---|---|---|
| Gemma 4 E2B QAT Q4_0 | Fast daily model, fits in VRAM | **69.5** | 56.0 |
| Qwen3.5-4B Q4_0 | Bigger dense model | **43.1** | 37.2 |
| Qwen3.6-35B-A3B UD-IQ3_XXS | 35B MoE, 13 GB, on a 4 GB card | **19.4** | 17.6 (real server, 15k-token prompt) |

These use the patched CUDA build, with Flash Attention on.
Keeping the GPU memory at its rated clock under CUDA (`nvidia-smi -ac 3505,1392`, the card otherwise drops to
3004 MHz) adds another 9%: Gemma 75.5 tok/s ([`labs/oc/results.md`](labs/oc/results.md)).

## The hardware

- **CPU:** i7-4770K (4 cores, AVX2).
- **RAM:** 16 GB DDR3-1600 (22.7 GB/s measured).
- **GPU:** GTX 970 4 GB. Fast 147 GB/s for the first ~3.3 GB, then **20 GB/s for the last 0.5 GB**,
  which we measured ourselves.
- **Disks:** a SATA SSD for models, Ubuntu Server 26.04 on the HDD.
- **Secure Boot:** stays on.

Full inventory: [`docs/hardware.md`](docs/hardware.md).

## What made it work

1. **The last software that supports the card.** Driver 580 and CUDA 12.9 are the last versions
   that support Maxwell (`sm_52`). NVIDIA has no 12.9 packages for Ubuntu 26.04, so we use the
   24.04 repo behind an apt pin that only lets `*-12-9` packages through. CUDA 12.9's headers also
   clash with glibc 2.43, which takes a 6-line `noexcept` fix (see
   [`scripts/phase2-cuda.sh`](scripts/phase2-cuda.sh)).
2. **Stay out of the slow 0.5 GB.** Every placement decision keeps VRAM under about 3.4 GB.
3. **Simple quants win on Maxwell.** The card lacks the `dp4a` int8 dot-product instruction (added
   in Pascal), so complex formats cost compute to unpack. Q4_0 decodes fastest. An importance matrix
   halves the KL divergence at 4 bits and below, for free ([Phase 6](labs/phase6/results.md)).
4. **Always use Flash Attention.** At 32k context: 45 tok/s with it, vs 12.7 without, or out of
   memory ([Phase 7](labs/phase7/results.md)).
5. **MoE expert offload.** The 35B model only reads about 3B weights per token. Attention, shared
   weights and the KV cache live on the GPU, and the experts of 38 of 40 layers live in RAM
   (`-ncmoe 38`, found by sweep). Running 8 threads helps, because CPU-side expert unpacking is partly
   compute-bound, and `-ub 1024` speeds prompt reading by 36%.
6. **A community Maxwell patch.** [Escher2112/llama.cpp-maxwell](https://github.com/Escher2112/llama.cpp-maxwell)
   changes the launch geometry of the single-token matrix-vector kernel on sm_5x. On this card it is
   **+8% to +28% decode, with bit-identical outputs** (identical `test-backend-ops` counts and KL
   divergence). Details: [Phase 7X](labs/phase7x/results.md).

## Reproduce it

The phases follow [`docs/plan.md`](docs/plan.md). Each one has a gate that must pass before the next
starts.

| Phase | Script | Results |
|---|---|---|
| 1: base system, SSH, firewall | `scripts/phase1-base.sh` | |
| 2: driver + CUDA 12.9 | `scripts/phase2-driver.sh`, `scripts/phase2-cuda.sh` | [VRAM bandwidth](labs/phase2/results.md) |
| 3: CPU llama.cpp | `scripts/phase3-cpu-build.sh` | [RAM bandwidth, threads](labs/phase3/results.md) |
| 4: tokenizers, templates | `labs/phase4/*.sh` | [results](labs/phase4/results.md) |
| 5: CUDA + Vulkan builds | `scripts/phase5-vulkan-deps.sh`, `scripts/phase5-gpu-build.sh` | [backends](labs/phase5/results.md) |
| 6: quantization | `labs/phase6/run.sh` | [quality vs speed](labs/phase6/results.md) |
| 7: KV cache, context | `labs/phase7/run.sh` | [results](labs/phase7/results.md) |
| 8: sampling | `labs/phase8/sampling.py`, `speed.py` | [results](labs/phase8/results.md) |
| 7X: Maxwell patch, 35B MoE | `scripts/phase7x-maxwell-build.sh`, `labs/phase7x/run.sh` | [results](labs/phase7x/results.md) |

| 9: chat site for the family | `scripts/phase9-serve.sh`, `scripts/remote-tailscale.sh` | [results](labs/phase9/results.md), [security](docs/security.md) |
| 9M: tools (MCP) | `scripts/phase9m-tools.sh`, `mcp/` | [tool-call accuracy, escape tests](labs/phase9m/results.md) |
| 10: RAG, DuckDB brain, LoRA, voice, images | `scripts/phase10-*.sh`, `labs/phase10/` | [results](labs/phase10/results.md) |
| Agents: watch, scout, gardener, morning card, flywheel | `scripts/install-*.sh` | [docs/agents.md](docs/agents.md) |

Models go in `/srv/models`, never in this repo. llama.cpp is pinned to **v1.1.1** (1579b0254).

Run the 35B model:

```
~/src/llama.cpp-maxwell/build-cuda-maxwell/bin/llama-server \
  -m /srv/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf -ngl 99 -ncmoe 38 -fa on -np 1 -t 8 -ub 1024 --backend-sampling -c 16384 --host 127.0.0.1
```

## What it does day to day

- **A family chat site** (Open WebUI) on the home network and through Tailscale, backed by a llama.cpp
  router that swaps models on demand. An `auto` model picks Gemma, Qwen 4B (tools) or the 35B by how hard the
  question looks (embedding kNN, about 0.2 s).
- **Tools in sandboxed containers:** calculator, notes search, weather, read-only SQL over a DuckDB "lab brain"
  (benchmarks + embedded notes + a small knowledge graph). Containers cannot reach the home network.
  Qwen3.5-4B calls tools best (20/20 on our hard set).
- **RAG** with Qwen3-Embedding-0.6B on the CPU: 12/12 on our retrieval test vs 10/12 for BM25.
- **Voice** (whisper.cpp + Piper) and **pictures** (SD-Turbo via stable-diffusion.cpp, 9-16 s each on the 970).
- **A pixel-art office on the TV**: 8 workers are the 8 CPU threads, the bookshelf is VRAM, the tower is the GPU.
  It moves to a random place every 20-40 minutes (a park, a diner, a beach, a cafe, ...), and each night
  the 35B designs one new place from a menu of hand-drawn props. The live numbers follow: at the diner the GPU
  is a pizza oven whose fire grows with load, VRAM is a spice rack, busy threads cook.
- **An "office intern"**: Qwen2.5-0.5B fine-tuned with LoRA on the CPU (r16, 1.75% of weights, ~15 min).
- **Small always-on agents** ([docs/agents.md](docs/agents.md)): a night watch (health + security, sudo audit),
  a model scout (nightly speed check, weekly new-model test), a knowledge gardener (docs vs reality), a morning
  card for the TV, and a flywheel that retrains the intern from thumbs-up answers behind an evaluation gate.

GSM8K (50 test problems): 35B 48, Gemma E2B 46, Qwen 4B 39 (9 ran out of thinking budget), Qwen 0.5B 20.

## Lessons worth stealing

- **Measure the hardware limits first.** Bandwidth ÷ bytes per token predicted almost every
  decode result.
- **Use KL divergence, not perplexity,** to judge quants. Perplexity ranked a 2-bit file above BF16.
- **Validate third-party patches with a control:** run the same tests on stock and patched builds,
  then compare real-model KLD, before believing a speedup.
- **Sample on the GPU.** `--backend-sampling` gave identical text and removed a 19% CPU cost of
  the repeat penalty ([Phase 8](labs/phase8/results.md)).
- **Read the server log.** With its default 4 slots, llama-server silently turned Flash Attention
  off for the 35B. `-np 1` fixed it, and freed enough VRAM for one more layer of experts.
- **Run nothing else during a benchmark.** One `git push` was enough to disturb a 35B run.
- **Guard the page cache.** A second 12 GB copy of the 35B (Ollama's) evicted ours from RAM and halved its speed.
- **A 2B model chooses well but draws badly.** Let the small model decide and pick, and let code or a
  bigger model do the precise work.

## Learning journal

[`docs/journal/`](docs/journal/) and [`docs/learn/`](docs/learn/) explain each topic from ELI5 up to ELI18:
inference and RAG, training and fine-tuning.

## Credits

Built by Mike, with [Claude](https://claude.com/claude-code) (Anthropic) as an engineering partner.
Thanks to the [llama.cpp](https://github.com/ggml-org/llama.cpp) project, and to Escher2112 for the
Maxwell patch.

## License

MIT ([`LICENSE`](LICENSE)). The files in `patches/` are based on llama.cpp (MIT, the ggml authors) and on
[Escher2112/llama.cpp-maxwell](https://github.com/Escher2112/llama.cpp-maxwell); their authorship lines are kept as written.
