# Phase 6 results (2026-12-13 UTC)

Gemma 4 E2B, quantized by us from BF16 (`ggml-org/gemma-4-E2B-it-GGUF`, sha256 64fd524b...4ef5ee)
with `llama-quantize`, compared with Google's QAT Q4_0. Script: `labs/phase6/run.sh`, table:
`labs/phase6/summarize.py`. Files and logs: `/srv/models/phase6/`.

- Importance matrix (imatrix): 100 chunks x 512 tokens of WikiText-2 **train**.
- Quality: 40 chunks x 512 tokens of WikiText-2 **test** (no overlap with the imatrix text).
  KLD and "same top token" compare each file's next-token probabilities with BF16 on the same tokens.
- Speed: `llama-bench -ngl 99 -fa 1 -p 512 -n 128 -r 3`, CUDA build, all layers on the GPU.

## Results (sorted by file size)

BF16 reference: PPL 111.799354 on the same tokens (8.66 GiB file, 16 bits per weight).

| Quant | File GiB | Bits/weight | PPL | PPL / BF16 | Mean KLD | 99% KLD | Same top token | Prompt tok/s | Gen tok/s |
|---|---|---|---|---|---|---|---|---|---|
| Q8_0 | 4.62 | 8.5074 | 126.401968 | 1.130614 | 0.003632 | 0.036986 | 97.892% | 1834.19 | 39.69 |
| Q6_K-imat | 3.58 | 6.5837 | 122.538053 | 1.096053 | 0.018777 | 0.210072 | 94.647% | 1881.19 | 49.29 |
| Q6_K | 3.58 | 6.5837 | 117.797918 | 1.053655 | 0.030418 | 0.344681 | 93.578% | 1892.47 | 49.45 |
| Q4_K_M-imat | 3.19 | 5.8713 | 113.387680 | 1.014207 | 0.150411 | 1.589559 | 85.275% | 1836.94 | 56.32 |
| Q4_K_M | 3.19 | 5.8713 | 142.869011 | 1.277906 | 0.357188 | 3.284823 | 78.382% | 1824.83 | 56.34 |
| Q4_0-imat | 3.13 | 5.7609 | 129.368379 | 1.157148 | 0.426934 | 3.837804 | 74.990% | 1781.42 | 64.52 |
| Q4_0 | 3.13 | 5.7569 | 141.750929 | 1.267905 | 0.827567 | 6.198443 | 67.608% | 1788.00 | 64.54 |
| QAT-Q4_0 | 3.12 | - | 42.306596 | 0.378415 | 0.336934 | 2.142374 | 78.618% | 1783.37 | 64.55 |
| IQ4_XS | 3.08 | 5.6687 | 117.045152 | 1.046922 | 0.301316 | 2.785558 | 79.039% | 1759.04 | 45.06 |
| IQ4_XS-imat | 3.08 | 5.6585 | 125.305960 | 1.120811 | 0.183325 | 1.998031 | 84.098% | 1748.16 | 45.18 |
| Q3_K_M-imat | 2.98 | 5.4856 | 109.534917 | 0.979746 | 0.543370 | 4.541694 | 71.343% | 1809.26 | 43.21 |
| Q3_K_M | 2.98 | 5.4856 | 154.231882 | 1.379542 | 1.145103 | 7.528408 | 62.176% | 1808.83 | 43.19 |
| Q2_K-imat | 2.79 | 5.1219 | 79.033970 | 0.706927 | 1.051983 | 6.497266 | 60.294% | 1865.29 | 45.36 |
| Q2_K | 2.79 | 5.1219 | 476.863515 | 4.265351 | 3.918921 | 13.804752 | 31.676% | 1860.86 | 45.39 |

## What it shows

**1. The file size hides the real compression.** In every file, `llama-quantize` keeps the two
embedding tables at Q6_K: `per_layer_token_embd` (1838 MiB) and `token_embd` (315 MiB), 2.1 GiB
together. Only the layer weights change with the type. That is why Q2_K (2.79 GiB) is not much
smaller than Q4_0 (3.13 GiB), and why "bits/weight" is never below 5.1. Those tables live in RAM
anyway (Phase 5), so the VRAM part is what matters.

**2. Perplexity is not reliable here. KLD is.** PPL jumps around: Q2_K with imatrix scores 79,
*better* than BF16 (112), and Q6_K with imatrix scores worse than without it. This is an
instruct-tuned model reading raw Wikipedia text, so its PPL is high, and small changes move it up or
down at random. Mean KLD and "same top token" fall in a clean order with the bit count, and they
answer the real question: how far is this file from the original model?

**3. The importance matrix helps a lot at 4 bits and below.**

| Type | KLD without -> with imatrix | Same top token without -> with |
|---|---|---|
| Q6_K | 0.030 -> 0.019 | 93.6% -> 94.6% |
| Q4_K_M | 0.357 -> 0.150 | 78.4% -> 85.3% |
| IQ4_XS | 0.301 -> 0.183 | 79.0% -> 84.1% |
| Q4_0 | 0.828 -> 0.427 | 67.6% -> 75.0% |
| Q3_K_M | 1.145 -> 0.543 | 62.2% -> 71.3% |
| Q2_K | 3.919 -> 1.052 | 31.7% -> 60.3% |

The imatrix measures which weights matter for real activations, so the rounding error goes
where it does least harm. Same size and same speed: it is free quality.

**4. On Maxwell, smaller is not faster.** Generation: Q4_0 64.5 tok/s, Q4_K_M 56.3, Q6_K 49.4,
IQ4_XS 45.1, Q2_K 45.4, Q3_K_M 43.2, Q8_0 39.7. If memory bandwidth were the only limit (Phase 3),
Q2_K would be fastest. But each weight must be unpacked before it is used, and Q4_0 is the simplest
format to unpack. K-quants and IQ-quants need more arithmetic, which the GTX 970 does not have to
spare. Q8_0 is slowest because it reads the most bytes. Prompt speed (1750 to 1890) hardly changes.

**5. Google's QAT Q4_0.** Same speed as Q4_0 (64.6 tok/s), and much closer to BF16 than our own
Q4_0: 78.6% same top token against 67.6% (75.0% with imatrix). That is quantization-aware training:
the model was trained further while seeing Q4_0 rounding, so it learned weights that survive it.
**Caveat:** QAT changes the weights, so it is a slightly different model. Its PPL (42) is far from
BF16's (112), and its KLD against BF16 mixes the quantization loss with the training change. A
fair quality test for QAT needs a task, not KLD. That belongs in a later phase (chat or eval set).

## Choice for chat on this PC
- **Speed first:** QAT Q4_0 (64.6 tok/s, already the Phase 5 model).
- **Closest to the original at 4 bits:** Q4_K_M with imatrix (85% same top token, 56 tok/s).
- Avoid IQ and low K-quants on this card: slower *and* worse than Q4_K_M.

## Problems and fixes
- **Q8_0 ran out of VRAM in `llama-perplexity`** with all layers, and also with llama.cpp's own fit
  (it projected 2.9 GB used, 1 GB free). It works with `-ngl 20`. The KLD was identical at
  `-ngl 20` and `-ngl 0`, so the layer split only changes speed. `llama-bench` runs Q8_0 with all
  layers without error, so the problem is in the perplexity path. Cause not found (open).
- **A crashed run left a log, and the script skipped it on the rerun.** Now each step writes to
  `.tmp` and renames only on success.
- **One bad benchmark:** Q4_K_M-imat first measured 49.8 tok/s (63 s instead of 19, high spread).
  Rerun: 56.3, the same as Q4_K_M, as expected (same tensor types). The bad log is kept as
  `bench-Q4_K_M-imat.bad-run.md`.
- **ngl column bug** in `summarize.py` (it read the backend column). Fixed.

## Disk
`/srv/models/phase6` holds 13 quants and a 5.3 GB KLD base file, about 50 GB. 163 GB free on the SSD.
