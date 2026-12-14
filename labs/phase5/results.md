# Phase 5 results (2026-12-13)

llama.cpp v1.1.1 (commit 1579b0254). Builds: `build-cpu`, `build-cuda` (sm_52, CUDA 12.9.2, g++-14),
`build-vulkan` (Vulkan 1.4.312 on driver 580.196.07). Scripts: `scripts/phase5-vulkan-deps.sh`,
`scripts/phase5-gpu-build.sh`, `labs/phase5/bench.sh`.
Model: `/srv/models/gemma-4-E2B_q4_0-it.gguf` (google/gemma-4-E2B-it-qat-q4_0-gguf, 3.10 GiB,
sha256 fa401b55...8dec6634). 35 layers, 8 heads, 1 KV head, sliding window 512.

## Gate: 2B to 4B model fully in GPU at 25+ tok/s: PASSED
Gemma 4 E2B, CUDA, all layers, Flash Attention on: **64.6 tok/s** generation, 1805 tok/s prompt.
The plan expected 42 to 48 tok/s. Output checked: coherent text (it reasons first, as Gemma 4 does).

## Summary

| Backend | Prompt pp512 tok/s | Generation tg128 tok/s |
|---|---|---|
| CPU, 4 threads | 217 | 13.9 |
| CUDA, FA off | 1889 | 58.5 |
| CUDA, FA on | 1805 | **64.6** |
| Vulkan, FA off | 660 | 62.4 |
| Vulkan, FA on | 672 | 62.3 |

- CUDA reads prompts 2.7 to 2.9x faster than Vulkan (the plan said 3.4x). Generation is almost
  the same (62 vs 65), because both are limited by VRAM bandwidth.
- Flash Attention on CUDA: +10% generation, -4% prompt. Use `-fa on` for chat.
- GPU vs CPU: 4.7x faster generation (65 vs 13.9). Measured bandwidth is 147 GB/s VRAM
  (Phase 2, read+write) vs 22.7 GB/s RAM (Phase 3), about 6.5x. Per-token overheads (kernel
  launches, small matrices, sampling on the CPU) take the rest.

## GPU memory (-c 4096, FA on)
| Part | MiB | Where |
|---|---|---|
| Model weights (layers) | 1342 | GPU |
| Per-layer embeddings (PLE) + token embeddings | 1838 + 315 | CPU RAM (mmap) |
| KV cache (3 full layers 24, 12 sliding-window layers 12) | 36 | GPU |
| Compute buffer | 552 | GPU |
| Total on GPU | about 1930 | all in the fast 3.5 GB |

llama.cpp keeps the big per-layer embedding tables in RAM by itself: each token reads only one row
of them, so they cost almost nothing there. The plan assumed 3.2 GB in VRAM; the real figure is
about 1.9 GB, so there is about 1.5 GB spare for a longer context (Phase 7).

## -ngl sweep (CUDA build, FA on, 4 CPU threads)
| -ngl | Prompt tok/s | Generation tok/s |
|---|---|---|
| 0 | 1206.26 ± 1.08 | 13.83 ± 0.04 |
| 5 | 1279.25 ± 1.22 | 19.55 ± 0.01 |
| 10 | 1327.41 ± 0.29 | 22.19 ± 0.04 |
| 15 | 1379.36 ± 1.07 | 25.94 ± 0.17 |
| 20 | 1435.49 ± 0.11 | 32.38 ± 0.01 |
| 25 | 1525.59 ± 0.85 | 39.44 ± 0.02 |
| 30 | 1624.42 ± 0.58 | 46.57 ± 0.01 |
| 35 | 1738.52 ± 6.26 | 57.21 ± 0.00 |
| 99 (all + output layer) | 1804.57 ± 2.20 | 64.56 ± 0.01 |

- Generation grows smoothly with each layer moved to the GPU: 13.8 tok/s at 0 to 57.2 at 35.
  Each token reads the CPU layers from slow RAM, so the slowest part sets the pace.
- `-ngl 35` (all 35 layers) is still 11% slower than `-ngl 99`: 99 also moves the output layer.
- Even at `-ngl 0` the CUDA build reads prompts at 1206 tok/s (CPU build: 217). For a big batch,
  llama.cpp copies the weights to the GPU over PCIe and multiplies there. Generation (batch 1)
  does not do this, so it stays at CPU speed.

## Not done yet in Phase 5
- The 4B dense sweep (Qwen3.5-4B), the 35B MoE -ncmoe sweep, and the patched-CUDA build are part of
  the Phase 5 experiment. The MoE and patch work fits Phase 7X, where the plan covers them in depth.

## Full llama-bench output

### CPU, 4 threads
| model                          |       size |     params | backend    | threads |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | ------: | --------------: | -------------------: |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CPU        |       4 |           pp512 |        216.73 ± 0.17 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CPU        |       4 |           tg128 |         13.87 ± 0.03 |

### CUDA, all layers, FA off/on
| model                          |       size |     params | backend    | ngl |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | --: | --------------: | -------------------: |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  99 |   0 |           pp512 |       1889.15 ± 6.57 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  99 |   0 |           tg128 |         58.54 ± 0.01 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  99 |   1 |           pp512 |       1804.57 ± 2.20 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  99 |   1 |           tg128 |         64.56 ± 0.01 |

### Vulkan, all layers, FA off/on
| model                          |       size |     params | backend    | ngl |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | --: | --------------: | -------------------: |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | Vulkan     |  99 |   0 |           pp512 |        659.78 ± 4.57 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | Vulkan     |  99 |   0 |           tg128 |         62.38 ± 0.92 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | Vulkan     |  99 |   1 |           pp512 |        672.31 ± 6.01 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | Vulkan     |  99 |   1 |           tg128 |         62.29 ± 0.21 |

### CUDA, -ngl sweep (FA on, 4 CPU threads)
| model                          |       size |     params | backend    | ngl |  fa |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | --: | --------------: | -------------------: |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |   0 |   1 |           pp512 |       1206.26 ± 1.08 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |   0 |   1 |           tg128 |         13.83 ± 0.04 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |   5 |   1 |           pp512 |       1279.25 ± 1.22 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |   5 |   1 |           tg128 |         19.55 ± 0.01 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  10 |   1 |           pp512 |       1327.41 ± 0.29 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  10 |   1 |           tg128 |         22.19 ± 0.04 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  15 |   1 |           pp512 |       1379.36 ± 1.07 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  15 |   1 |           tg128 |         25.94 ± 0.17 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  20 |   1 |           pp512 |       1435.49 ± 0.11 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  20 |   1 |           tg128 |         32.38 ± 0.01 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  25 |   1 |           pp512 |       1525.59 ± 0.85 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  25 |   1 |           tg128 |         39.44 ± 0.02 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  30 |   1 |           pp512 |       1624.42 ± 0.58 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  30 |   1 |           tg128 |         46.57 ± 0.01 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  35 |   1 |           pp512 |       1738.52 ± 6.26 |
| gemma4 E2B Q4_0                |   3.10 GiB |     4.63 B | CUDA       |  35 |   1 |           tg128 |         57.21 ± 0.00 |
