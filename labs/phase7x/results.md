# Phase 7X results: Maxwell patch, 35B MoE, three backends

Date: 2026-12-13 (UTC 05:00 to 06:45). llama.cpp v1.1.1 (1579b0254). All runs `-fa 1 -t 4`.
CPU governor `performance`, GPU persistence on (`scripts/phase7x-tuning.sh`). Nothing else ran
during the benchmarks, except where noted.

Models:
- A: Gemma 4 E2B QAT Q4_0 (`gemma-4-E2B_q4_0-it.gguf`).
- B: Qwen3.5-4B Q4_0 (unsloth, sha256 298fcb5f…).
- C: Qwen3.6-35B-A3B UD-IQ3_XXS (unsloth, 13.21 GB, sha256 9c964e65…). qwen35moe: 40 blocks,
  256 experts with 8 used, full attention in 10 of 40 layers.

Builds:
- stock: `~/src/llama.cpp/build-cuda`.
- maxwell: `~/src/llama.cpp-maxwell/build-cuda-maxwell`, which is v1.1.1 plus
  `patches/maxwell-mmvq-llama.cpp-v1.1.1.patch` (Escher2112/llama.cpp-maxwell, commit 4290b79),
  built by `scripts/phase7x-maxwell-build.sh`.
- vulkan: `~/src/llama.cpp/build-vulkan`.

Scripts: `run.sh` (sweep and grid) and `correctness.sh`. Raw logs are in `/srv/models/phase7x/`.

## Gate: 35B at 12+ tok/s with 16k context. PASSED

| Build | tg128 at d16384 |
|---|---|
| stock CUDA | 12.82 ± 0.01 |
| patched CUDA | **13.62 ± 0.02** |
| Vulkan | 13.30 ± 0.09 |

## 1. Is the patch correct?

**`test-backend-ops`, MUL_MAT and MUL_MAT_ID.** We ran 17 weight types (f16, q4_0, q4_1, q5_0, q8_0,
q2_K to q6_K, iq2_xxs, iq2_xs, iq2_s, iq3_xxs, iq3_s, iq4_nl, iq4_xs), one run per type, on both
builds.
- Pass counts are identical on both builds for every type and op, with **0 failures**. For example
  f16 MUL_MAT passed 403/403 and q4_0 125/125.
- q4_K, q5_K and q6_K MUL_MAT abort with `GGML_ASSERT(convert_func != nullptr)`
  (ggml-cuda.cu:1970) after their passing cases. The abort happens on **both builds at the same
  point**, so it's in stock v1.1.1, not the patch. Summary: `/srv/models/phase7x/correctness/summary.txt`.

**KLD on a real model.** Gemma QAT, 40 chunks of WikiText-2, against the Phase 6 BF16 base:

| Build | Mean KLD | Same top token |
|---|---|---|
| stock | 0.336934 ± 0.004926 | 78.618 ± 0.406 % |
| patched | 0.336934 ± 0.004926 | 78.618 ± 0.406 % |

The results are identical. The patch changes launch geometry only (nwarps=1, rows_per_block=4 for
single-token MMVQ on `__CUDA_ARCH__ < 600`), and the outputs agree to every printed digit.

## 2. `-ncmoe` sweep for C (stock CUDA, depth 0)

| -ncmoe | Peak VRAM MiB | pp512 | tg128 |
|---|---|---|---|
| 40 | 2326 | 112.8 ± 6.4 | 15.75 |
| 39 | 2626 | 129.4 | 16.56 |
| 38 | 2930 | 130.7 | 16.85 |
| 37 | 3192 | 131.2 | 16.90 |
| 36 | 3454 | 132.2 | 16.85 |

- **Chosen: 38.** It ties 37 within noise, and leaves room under the 3.4 GB fast-VRAM limit (Phase 2)
  for the 16k KV cache (about 320 MiB) and the compute buffers.
- At 36, peak VRAM reaches the slow region and the gain stops.
- **Why the gains are small:** the active experts are about 10.35 GiB × 8/256 ≈ 330 MB per token, and
  each layer moved to the GPU removes 1/40 of that. Going from 40 to 37 moved 7.5% of it, and decode
  rose 7%.
- **The CPU side isn't at the RAM limit:** 330 MB × 16.9 tok/s ≈ 5.6 GB/s, against 22.7 GB/s
  measured in Phase 3. The rest is likely IQ3_XXS unpacking on 4 cores, plus scattered access to the
  experts. **More RAM (16 → 32 GB, ordered) adds room, not speed.**
- PCIe under load: Gen3 x16 (`nvidia-smi`).

## 3. The grid (tok/s; d = context depth)

| Model | Build | pp512 | tg128 | pp512 @ d16384 | tg128 @ d16384 |
|---|---|---|---|---|---|
| A Gemma E2B | stock | 1752 | 64.34 | 673 | 52.57 |
| A Gemma E2B | patched | 1796 | **69.49** | 676 | **56.01** |
| A Gemma E2B | Vulkan | 680 | 62.92 | 142 | 44.20 |
| B Qwen3.5-4B | stock | 341 | 33.77 | 59.1 | 29.72 |
| B Qwen3.5-4B | patched | 340 | **43.10** | 59.0 | **37.22** |
| B Qwen3.5-4B | Vulkan | 117 | 39.22 | 23.7 | 24.31 |
| C 35B MoE, ncmoe 38 | stock | 130.6* | 16.78* | 99.7 | 12.82 |
| C 35B MoE, ncmoe 38 | patched | 130.3* | **18.40*** | 100.8 | **13.62** |
| C 35B MoE, ncmoe 38 | Vulkan | 49.0 | 15.43 | 41.8 | 13.30 |

\* C at depth 0, stock and patched: rerun with `-r 3` on a quiet machine (`C-*-d0-rerun.md`). The
first grid run overlapped with a `git push` and other activity, and gave pp 43 ± 22 and 93 ± 14,
tg 14.92 and 17.12. All other cells are `-r 2`.

**Findings**
1. **The patch is a pure decode win:** +8% on Gemma, +28% on Qwen3.5-4B, +10% on the 35B, and +6%
   for the 35B at 16k. Prefill doesn't change, as expected, because the patch only touches the
   single-token (ncols_dst == 1) path. Qwen gains most, likely because its matrix shapes leave more
   warps idle under the stock geometry.
2. **CUDA beats Vulkan everywhere,** and Vulkan prefill collapses with depth (Gemma 142 vs 676 at 16k,
   Qwen 24 vs 59). Vulkan decode beats *stock* CUDA on Qwen (39.2 vs 33.8), but not the patched build.
3. **Qwen3.5-4B prefill at depth is slow on every build** (341 → 59 on CUDA). Gemma only drops
   1752 → 673. Unexplained. A guess to check later: the Gated DeltaNet and full-attention kernels on
   sm_52 at long sequence lengths.
4. **Daily recommendation:** the patched CUDA build. Gemma E2B for speed (69.5 tok/s). The 35B with
   `-ncmoe 38` for knowledge (18.4 tok/s short, 13.6 at 16k). Its prefill is about 130 tok/s, so a
   16k-token document takes about 2 minutes to read in.

## What broke
- **Running all MUL_MAT types at once** aborted at the first K-quant assert and hid later types.
  Fixed by running one type per invocation. Counting 'OK' needs `grep -c 'OK'`, because the color
  codes break `' OK'`.
- **`correctness.sh` exit code 1:** the `tee` target directory didn't exist when the pipe started,
  so the summary was copied afterwards. The results themselves were complete.
- **The grid was stopped by the agent tool's 30-minute background limit,** during B-vulkan. `run.sh`
  skips finished cells, and the resume reran only B-vulkan and C-vulkan.
- **The first C d0 cells were noisy** because of other activity (see the footnote). Lesson: nothing
  else should run during a benchmark, including the agent's own git work.

## Open
- The q4_K/q5_K/q6_K test-backend-ops assert in stock v1.1.1. It could be reported upstream after a
  check against a newer llama.cpp.
- Qwen3.5-4B long-context prefill.
- A draft report for the patch author, for Mike's approval before anything is posted.

## 4. Tuning the 35B for real use (added later, 2026-12-13 UTC 06:20 to 07:45)

Patched build only. Scripts: `tune.sh` (llama-bench, with VRAM polling) and `server-test.sh`. The
server test runs a real `llama-server` bound to 127.0.0.1, sends one 15,386-token WikiText-2 prompt,
and generates 256 tokens, so the timings come from the server itself. Raw data:
`/srv/models/phase7x/{tune,server}/`.

**Threads (llama-bench, depth 0, -ncmoe 38):** -t 3: 15.55, 4: 18.06, 6: 17.06, 8: **19.43**.
Unlike Phase 3's pure RAM-bound decode, the CPU expert work here is partly compute-bound (IQ3_XXS
unpacking), so hyper-threads help. At depth 16384, three separate runs gave -t 7: 17.24/17.28/17.22
and -t 8: 18.07/18.05/18.10. The CPU peaked at 77 °C, at 3.9-4.1 GHz, so there was no throttling.

**ubatch (llama-bench, pp2048, depth 0):** 512: 127, 1024: 173 (+36%), 2048: OOM (2 GB compute
buffer). Prefill streams the expert weights over PCIe once per ubatch, so a bigger ubatch means
more reuse per transfer. At 16k depth with -ncmoe 38, ub 1024 peaks at 3807 MiB, inside the slow
VRAM region, and the gain disappears. ub 1536 OOMs.

**llama-bench vs the real server.** With `-p 2048 -n 128` in one invocation, llama-bench sometimes
gave tg ≈ 14.5 instead of ≈ 17.8 for the same config. Its 4-thread tg at 16k (13.62, section 3)
also understates real use. The server numbers below are the ones to trust.

| llama-server, 15,386-token prompt | Prompt tok/s | Gen tok/s | Peak VRAM MiB |
|---|---|---|---|
| -t 4, ub 512, ncmoe 38 (the section 3 setting) | 102.9 | 16.84 | 3281 |
| -t 8, ub 512, ncmoe 38 | 102.8 | 17.64 | 3281 |
| -t 8, ub 1024, ncmoe 40 | 139.7 | 17.21 | 2747 |
| **-t 8, ub 1024, ncmoe 39** | **139.7** | **17.38** | **3047** |

**Recommended 35B setting:** `-ngl 99 -ncmoe 39 -fa on -t 8 -ub 1024`. A 16k-token document reads
in about 110 s, down from 150 s. Generation runs at about 17.4 tok/s at 16k depth, and VRAM stays
350 MiB under the slow region. In real use, the gate result is 17.4 tok/s at 16k, against the
12 required.

The generated text was garbage (repeated "= = ="), because the prompt was raw WikiText through
`/completion` with no chat template, at temperature 0 with `ignore_eos`. This was a speed test
only. Quality checks for chat come in Phase 8.

## 5. Tuning the patch's knobs for the GTX 970 (2026-12-13 UTC 07:37 to 08:50)

`patch-sweep.sh` builds the patched source with different `GGML_CUDA_MMVQ_MAXWELL_NWARPS` ×
`_RPB` values (the patch was tuned on a Quadro M4000), and benchmarks tg128 at depth 0 with `-r 3`.

| NWARPS × RPB | Gemma E2B | Qwen3.5-4B | 35B (warm cache, -t 8, ncmoe 38) |
|---|---|---|---|
| **1 × 4 (patch default)** | **69.69** | 43.08 | **19.53 / 19.45** (two runs) |
| 1 × 2 | 68.94 | **43.33** | 19.42 |
| 1 × 8 | 68.52 | 41.75 | |
| 2 × 2 | 63.52 | 42.59 | |
| 2 × 4 | 66.83 | 43.32 | 19.33 |
| 1 × 16 | 60.63 | 35.43 | |

**The patch defaults are already the best on this card,** or within 0.6% of the best, for every
model. The first 35B pass was invalid (±3-4 tok/s), because the builds had pushed the 13 GB model
out of the page cache, so the first repeat read it from the SSD. It was rerun after
`cat model > /dev/null` to warm the cache. Lesson: warm the cache before benchmarking a model
larger than half of RAM.

## 6. Flash Attention was silently off in the server; speculative decoding (UTC 08:50 to 09:30)

**FA off without an error.** With the default 4 slots (`n_slots = 4, kv_unified = true`), the server
logged `Flash Attention over K/V rows not supported, set to disabled` for the 35B, even with `-fa on`.
llama-bench doesn't print this, and section 4's server runs all had it. Probe (`fa-probe/`): the
warning shows with the default slots, with `-ncmoe 40`, and on the stock build. It is gone with
**`-np 1`**. CUDA's `test-backend-ops support` lists all 185 hsk=256 FLASH_ATTN_EXT cases as
supported, so the shared multi-slot KV layout is the trigger, not head size 256.

| llama-server, 15,386-token prompt, -t 8 -ub 1024 | Prompt tok/s | Gen tok/s | Peak VRAM MiB |
|---|---|---|---|
| default slots (FA off), ncmoe 39 | 139.7 | 17.38 | 3047 |
| -np 1 (FA on), ncmoe 39 | 139.6 | 17.34 | 2859 |
| -np 1 (FA on), ncmoe 39, -t 4 | 139.7 | 16.80 | 2859 |
| **-np 1 (FA on), ncmoe 38** | **140.4** | **17.62** | **3159** |

FA barely changes speed here, because only 10 of 40 layers use attention. It does save about
190 MiB, which pays for one more layer of experts on the GPU.

**Final 35B setting:** `-ngl 99 -ncmoe 38 -fa on -np 1 -t 8 -ub 1024`.
**Rule for Phase 9:** run `-np 1` (one chat at a time), or check the log for the K/V-rows warning.

**Speculative decoding (`spec-test.sh`, chat endpoint, temperature 0, 400 tokens).**
- No speculation: 18.96 tok/s on the copy prompt, 19.00 on the free prompt.
- `--spec-type ngram-mod`: 18.92 and 18.95. The outputs were byte-identical, and the timings had no
  draft counts, so it most likely never drafted. A likely cause, not verified: the model's Gated
  DeltaNet layers keep a recurrent state that can't be rolled back after a rejected draft.
- `--spec-type ngram-simple`: the server ran out of CUDA memory at load (with 4 default slots).
- The 35B GGUF has no MTP (`nextn`) tensors, so `draft-mtp` isn't possible with this file.
- **No speculative gains on this model.** Worth retrying with a dense model in Phase 8/9.

**Unverified guess about section 4:** llama-bench's large `-t 8` gain at 16k (13.6 → 18.1) may mean
the FA op ran on the CPU there. llama-bench doesn't log the fallback, so this hasn't been checked.
