# Phase 8 results: sampling (2026-12-13)

Gemma 4 E2B QAT Q4_0 on the patched CUDA build, llama-server on 127.0.0.1, `-np 1 -fa on`.
Scripts: `sampling.py` (experiments) and `speed.py` (cost in tok/s). Raw data: `/srv/models/phase8/`.

## The lesson in one paragraph

At each step, the model outputs one **logit** (a raw score) per vocabulary token: 262,144 numbers
for Gemma. **Softmax** turns them into probabilities: p_i = exp(z_i / T) / Σ exp(z_j / T).
**Temperature T** divides the logits before softmax. T < 1 sharpens the distribution toward the top
token, T > 1 flattens it, and T = 0 means greedy (always the top token). **Truncation samplers**
remove the long tail of unlikely tokens before the random draw:
- **top-k** keeps the k most likely tokens.
- **top-p** (nucleus) keeps the smallest set whose probabilities add up to p.
- **min-p** keeps tokens with at least min_p × the top token's probability.

The **repeat penalty** divides the logits of recently used tokens. The **seed** fixes the random
draws, so the same seed gives the same text. llama.cpp's default chain is
`penalties; dry; top_n_sigma; top_k; typ_p; top_p; min_p; xtc; temperature`, with defaults
top_k 40, top_p 0.95, min_p 0.05, temp 0.8.

**Gemma 4 thinks first.** Its chat template opens a hidden `<|channel>thought` block by default
(98.3% probability on the first token). The experiments pass
`chat_template_kwargs: {"enable_thinking": false}` to `/apply-template`, so the first sampled tokens
are the answer itself.

## E1. What the model "wants" (raw probabilities, story prompt)

| Position | Chosen | Top alternatives |
|---|---|---|
| 1 | `The` 95.5% | `Against` 0.6%, `As` 0.5% |
| 2 | ` old` 56.4% | ` lighthouse` 30.5%, ` ancient` 2.4%, ` granite` 1.7% |
| 3 | ` lighthouse` 93.1% | ` stone` 4.4% |
| 4 | ` stood` 96.0% | `,` 2.8% |

Most positions are near-certain. Creativity lives in a few "fork" positions, like position 2.
Sampling only matters there.

## E2. Temperature (fruit prompt, no truncation)

| T | `Apple` after sampling | Distinct answers in 8 seeds | Answers |
|---|---|---|---|
| 0 / 0.3 / 0.7 | 100 / 100 / 99.8% | 1 | Apple |
| 1.0 | 98.2% | 2 | Apple, Banana |
| 1.5 | 80.1% | 7 | Apple, Banana, Pear, "Data", "Very listyack็" |
| 2.0 | 29.6% | 8 | Mango, Ember, "Goживhipioninewrong", … |

Without truncation, high temperature gives the long tail of junk tokens real probability. Mixed
scripts and invented words show up from T = 1.5.

## E3. Truncation at T = 1 (story prompt, first token)

| Setting | Candidates left | Distinct 6-token openings, 8 seeds |
|---|---|---|
| none | 50+ | 6 |
| top_k 40 | 40 | 7 |
| top_k 5 | 5 | 7 |
| top_p 0.9 | 1 | 5 |
| top_p 0.5 | 1 | 2 |
| min_p 0.05 / 0.2 | 1 | 5 |
| llama.cpp default | 1 | 5 |

At this confident position (95.5%), top-p and min-p leave only one candidate. They adapt to the
model's confidence, and top-k doesn't: top_k 40 still allows 40 tokens, even when 39 of them are
noise. That's why min-p (relative to the top token) is the modern favorite. It cuts hard when the
model is sure, and stays open at real forks.

## E4. Seed

At T = 1, seed 42 twice gave identical text. Seed 43 differed: "…stood **like a stoic sentinel**
against the churning **black**…" vs "…stood **sentinel** against the churning **gray**…". A fixed
seed makes sampling reproducible, which helps with debugging and fair comparisons.

## E5. Repeat penalty (ocean essay, greedy, 350 tokens)

| repeat_penalty | Distinct words / words | Repeated 3-grams | tok/s |
|---|---|---|---|
| 1.0 | 0.64 | 1 | **67.1** |
| 1.1 | 0.75 | 0 | 55.5 |
| 1.3 | 0.82 | 0 | 55.3 |
| 1.5 | 0.92 | 0 | 55.3 |

The penalty raises word variety. At 1.5 it starts avoiding needed words like "the" and "ocean".
**It costs 17% decode speed on this machine** (see the speed section).

## Speed: what sampling costs, and a free fix (`speed.py`, `bs-check.py`)

300 tokens, `ignore_eos`, mean ± sd of 3 runs, tok/s:

| Sampling | Gemma, CPU sampling | Gemma, `--backend-sampling` | 35B, CPU | 35B, `-bs` |
|---|---|---|---|---|
| greedy (T=0) | 67.01 | 68.25 | 19.15 | 19.17 |
| default chat (T=0.8) | 67.03 | 68.18 | 19.23 | 19.22 |
| T=0.8 + repeat_penalty 1.1 | **54.58** | **68.01** | 18.11 | 19.14 |

- **CPU repeat penalty costs 19% on Gemma** (at 67 tok/s, each token takes only 15 ms, so
  ~3 ms of CPU penalty work over a 262k vocab shows up) and 6% on the 35B.
- **`--backend-sampling`** (experimental) runs the sampler chain on the GPU. It removes that cost,
  and is +1.8% even for greedy on Gemma.
- **Correctness check (control):** greedy with and without the penalty, and T=0.8 with seed 7, with
  and without the penalty. CPU and GPU text was **identical in all 4 cases**, and the penalty changes
  the output on both. So it isn't skipping samplers.
- **Recommendation: always run llama-server with `--backend-sampling`.**

## Recommended chat settings

- **Factual, coding:** T 0.2-0.4 with min_p 0.05, or greedy.
- **General chat:** T 0.7-0.8, min_p 0.05, top_k 40 (llama.cpp defaults).
- **Creative:** T 1.0-1.2 with min_p 0.1, which keeps high T coherent by cutting the junk tail
  from E2.
- **repeat_penalty:** leave it at 1.0, unless a small model loops. 1.05-1.1 is enough, and with
  `-bs` it's free.
