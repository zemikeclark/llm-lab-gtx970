# Phase 7 results: KV cache and context (2026-12-13 UTC)

Models: Gemma 4 E2B QAT Q4_0 (`G`) and Llama 3.2 1B Q4_K_M (`L`), CUDA build, all layers on the GPU.
Script: `labs/phase7/run.sh`, attention settings: `labs/phase7/gguf_attn.py`. Logs: `/srv/models/phase7/`.

## In plain words
The KV cache is the model's notes about every word so far, so it can look back without rereading.
Longer chat, more notes, more GPU memory. Gemma writes very thin notes, Llama fat ones. Flash
Attention reads the notes in small pieces instead of laying them all out at once, which saves a lot
of memory and keeps long chats fast. Writing the notes in shorthand (quantized KV) saves memory
but, on this old card, makes writing slower.

## 1. KV cache size: by hand vs. the log

Formula: bytes per token = 2 (K and V) x layers with own KV x KV heads x head size x bytes per value.

| Model | Design (from the GGUF) | Per token, by hand | Log at 4096 | Log at 131072 |
|---|---|---|---|---|
| Gemma 4 E2B | 35 layers, 20 share KV, so 15 own: 3 full (1 head x 512) + 12 sliding window 512 (1 x 256) | full: 2x3x1x512x2 = 6 KiB, window: fixed 12 MiB | 24 + 12 = 36 MiB | 768 + 12 = 780 MiB |
| Llama 3.2 1B | 16 layers, 8 KV heads x 64 | 2x16x8x64x2 = 32 KiB | 128 MiB | (4 GiB, does not fit) |

Every log value matches the formula exactly. q8_0 KV is 8.5 bits per value, so 53% of f16
(Gemma 131072: 414 MiB, Llama 131072: 2176 MiB).

## 2. Largest context (`-fit off`, all layers on the GPU, Flash Attention on)

| Model | KV type | Largest that loads | KV at that size |
|---|---|---|---|
| Gemma 4 E2B | f16 | 131072 (the model maximum) | 780 MiB |
| Llama 3.2 1B | f16 | 65536 (98304 fails: out of memory) | 2048 MiB |
| Llama 3.2 1B | q8_0 | 131072 | 2176 MiB |

Gemma's full 128k context costs less KV than Llama's 32k. Grouped-query attention (1 KV head for 8
query heads), shared KV layers and the sliding window are why.

## 3. Generation speed vs. how full the cache is (tok/s)

| Depth | Gemma FA off | Gemma FA on | Llama FA off | Llama FA on |
|---|---|---|---|---|
| 0 | 58.1 | 64.5 | 87.0 | 92.6 |
| 4096 | 37.6 | 60.2 | 51.3 | 84.8 |
| 16384 | 20.5 | 52.7 | 21.9 | 69.2 |
| 32768 | 12.7 | 45.0 | **out of memory** | 55.3 |

- Without Flash Attention, generation falls fast with depth: the full table of attention scores is
  written to VRAM and read back for every token. At 32k Gemma is 3.5x slower without FA.
- Llama without FA at depth 32768 needs a 2167 MiB scratch buffer for that table (32 heads x 512
  x 33280 x 4 bytes = 2.18 GB) and runs out of memory. With FA it runs at 55 tok/s.
- Prompt speed at depth: FA helps Llama (431 vs 274 at 16k) but is slower for Gemma (676 vs 1058
  at 16k). Likely the head size of 512 in Gemma's full layers, which suits the FA kernels on this
  card badly. Not checked further.

## 4. KV cache type at depth 16384 (FA on)

| KV type | Gemma gen tok/s | Llama gen tok/s | Gemma KLD vs BF16 (ctx 512) | Same top token |
|---|---|---|---|---|
| f16 | **52.7** | **69.2** | 0.3369 | 78.6% |
| q8_0 | 39.3 | 55.4 | 0.3372 | 78.7% |
| f8_e4m3 | 44.9 | 49.0 | 0.3419 | 78.4% |
| q4_0 | 41.4 | 54.7 | 0.3695 | 77.1% |

- Quality: q8_0 KV costs nothing measurable, f8 almost nothing, q4_0 a little (1.5 points of top
  token). Measured at context 512 only, where the cache is small; long-context loss is not measured.
- Speed: every quantized type is **slower** on this card (Gemma 52.7 -> 39 to 45). Maxwell has to
  unpack each value; f16 it reads directly. Prompt speed is the same for all types.
- So: keep f16. Use q8_0 only to fit a longer context (Llama: 65k -> 131k).

## Choices for chat
- Gemma 4 E2B: f16 KV, `-fa on`, and context up to the full 131072 fits in about 1.6 GB of VRAM.
  Speed falls with depth (64 -> 45 tok/s at 32k), so a 16k to 32k default is a fair balance.
- Always `-fa on` on this card. Without it, long chats are slow or do not fit at all.

## Problems and fixes
- The first depth run had one llama-bench call for all settings. The Llama FA-off case at 32k
  failed and took the FA-on rows with it, and the script kept the partial table. Now each setting
  is its own call, a failure is written as a row, and logs are kept only when complete.
- A run of the rerun was stopped by Mike midway. Nothing was running afterwards; the partial
  `depth-L.md.tmp` was removed and the step run again. Results matched the first run.
