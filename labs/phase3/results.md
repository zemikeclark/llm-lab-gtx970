# Phase 3 results (2026-12-13)

llama.cpp v1.1.1 (build 12977, commit 1579b0254), CPU only, GGML_NATIVE (AVX2 + FMA), gcc 15.2.
Model: /srv/models/Llama-3.2-1B-Instruct-Q4_K_M.gguf (bartowski), 762.81 MiB, sha256 6f85a640...11df83.
CPU: i7-4770K, 4 cores / 8 threads. RAM: 2 x 8 GB DDR3-1600, dual channel.

## RAM read bandwidth (labs/phase3/ram_bw.c, 1 GiB buffer, best of 5)

| Threads | GB/s |
|---|---|
| 1 | 17.9 |
| 2 | 22.6 |
| 4 | 22.7 |
| 8 | 21.8 |

Theoretical dual-channel DDR3-1600 is 25.6 GB/s. 22.7 GB/s is 89% of that, and is above
the single-channel limit (12.8 GB/s), so both DIMMs run in dual channel.

## llama-bench, threads sweep (-p 512 -n 128 -r 3)

| model                          |       size |     params | backend    | threads |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | ------: | --------------: | -------------------: |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       1 |           pp512 |         44.79 ± 0.04 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       1 |           tg128 |         16.68 ± 0.00 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       2 |           pp512 |         89.03 ± 0.12 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       2 |           tg128 |         24.25 ± 0.05 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       3 |           pp512 |        129.54 ± 0.07 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       3 |           tg128 |         25.95 ± 0.03 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       4 |           pp512 |        173.54 ± 0.04 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       4 |           tg128 |         26.08 ± 0.01 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       6 |           pp512 |        165.88 ± 5.94 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       6 |           tg128 |         25.67 ± 0.09 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       8 |           pp512 |        166.24 ± 6.40 |
| llama 1B Q4_K - Medium         | 762.81 MiB |     1.24 B | CPU        |       8 |           tg128 |         25.69 ± 0.05 |

build: 1579b0254 (12977)

## What it shows
- Generation (tg128) stops at about 26 tok/s from 3 threads up. Each token reads all the
  weights once: 0.80 GB x 26 tok/s = 20.8 GB/s, which is 92% of the measured 22.7 GB/s.
  Generation is memory-bandwidth bound: more threads do not help once RAM is saturated.
- Prompt processing (pp512) grows almost linearly to 4 threads (45 -> 174 tok/s): it is
  compute bound, because a batch of tokens reuses each weight many times.
- Hyper-threads (6, 8) do not help and add noise. Use -t 4 on this CPU.
- Quick llama-cli test (-t 4): 152.8 tok/s prompt, 25.7 tok/s generation.
