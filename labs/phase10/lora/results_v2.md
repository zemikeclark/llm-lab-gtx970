# Intern v2 (2026-12-14)

Data: `make_data_v2.py` -> `data_v2.jsonl`, 511 rows: 150 narrator lines (Qwen 4B wrote, kept 150 of 217 that passed
the number check), 150 GSM8K solutions, 213 persona answers (35B judge kept 213 of 215: too lenient), minus 2 false
rows dropped by code ("56 is a prime", "56 = total threads"). Training: LoRA r16 on Qwen2.5-0.5B-Instruct, CPU,
2 epochs, LR 1e-4, max 384 tokens, 2777 s (`train_v2.log`). Adapter: `/srv/models/office-intern-v2-lora-f16.gguf`
(17.6 MB, sha256 1fea6e47...d90940).

Eval (`eval_v2.py`, log `eval_v2.log`; v1 and v2 served as LoRA adapters 0 and 1 on a temporary CPU llama-server,
the same command line as llm-narrator, stopped after the run):

| Test | v1 | v2 |
|---|---|---|
| Narrator lines accurate on 20 held-out statuses (every number in the status, max 60 chars) | 0/20 | 18/20 |
| Blind judge (Qwen 4B, "funnier AND true") | 0 | 0 |
| GSM8K test 0-49 | 16/50 | 14/50 (untrained base: 20/50) |

- Narrator: the goal is met. v1 rambled and made things up ("4K resolution", "2-bit model"); v2 states the status
  in one true line. But v2 is dull ("Only three workers are at desks while five are on break"), and the accuracy
  check only looks at digits, so a line with a wrong number written as a word would still pass.
- Judge: 0 + 0 = no verdict was parsed for any pair. The judge runs with thinking on and 1500 tokens, so it most
  likely ran out of tokens before answering. The judge result is INVALID, not a tie. Fix: thinking off, or more tokens.
- Math: 150 GSM8K rows did not help; both adapters score below the untrained model. Fine-tuning a 0.5B model on
  chat lines costs some math; this intern should not do math.
- Verdict: use v2 as the narrator (true beats funny on a TV that shows real numbers), not for anything else.
