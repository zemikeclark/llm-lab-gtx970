# Training, taught with our own fine-tune

Same ladder as `inference-and-rag.md`: **Why → ELI5 → ELI10 → ELI18 → What we found.** The example throughout is
the "office intern": Qwen2.5-0.5B-Instruct, fine-tuned with LoRA **on this PC's CPU** to talk like a worker in the
pixel office. Scripts: `labs/phase10/lora/`.

---

### 1. The three stages of a model's life
**Why:** "training" means very different things at different scales. Knowing which one we did keeps expectations honest.

- **ELI5:** First the model reads a huge library and learns how language works (school). Then it practises being a helpful assistant (job training). Then someone teaches it one special skill (a hobby class).
- **ELI10:**
  - **Pretraining:** trillions of tokens of text; the model learns to predict the next token. Costs millions of dollars on thousands of GPUs.
  - **Post-training:** instruction tuning and preference tuning (RLHF/DPO) turn a text predictor into a chat assistant.
  - **Fine-tuning:** a small, cheap extra step on top, for a style, a format or a narrow task.
- **ELI18:** Qwen2.5-0.5B saw about 18 trillion tokens in pretraining, then supervised fine-tuning (SFT) plus RL to become "Instruct". We did a tiny SFT on 215 examples (about 20,000 tokens), roughly a billionth of its pretraining data. That's why fine-tuning teaches **style and format** well and **new facts** poorly. Facts → RAG, voice → fine-tune.

### 2. What "learning" is: loss and gradients
**Why:** every training log is a column of loss numbers. You need to read them.

- **ELI5:** Show the model an example answer, ask it to guess each word, and count how surprised it was. Nudge it so it's a little less surprised next time. Repeat.
- **ELI10:**
  - The surprise score is the **loss**. Lower is better.
  - The nudge is computed by **backpropagation**: for each weight, which direction would lower the loss? That direction is the **gradient**.
  - The optimizer moves each weight a small step that way.
- **ELI18:**
  - Loss is **cross-entropy**: −log(probability the model gave to the right next token), averaged over the answer's tokens.
  - Loss 3.67 means the right token got probability e^−3.67 ≈ 2.5% on average. Loss 1.5 means ≈ 22%.
  - We **mask the question tokens** (label −100), so the model is graded only on writing the answer, not on predicting your question.
  - The optimizer is **AdamW**, which keeps a running average of each gradient and its size, so every weight gets its own effective step size.
  - The **learning rate** (2e-4, decaying linearly to 0) sets how big the steps are. Too big and loss explodes; too small and nothing happens.

### 3. LoRA: training 1.75% of a model
**Why:** full fine-tuning updates all 500M weights. That means a gradient and two Adam numbers for each, roughly 4× the model's memory. LoRA makes it fit on a CPU.

- **ELI5:** Instead of rewriting the whole textbook, stick a few small sticky notes on certain pages. The notes change what the reader takes away.
- **ELI10:** The original weights are **frozen**. Next to chosen weight matrices we add two thin matrices whose product is a small correction. Only those train. Afterwards the "adapter" is a separate small file you can switch on or off.
- **ELI18:**
  - A weight matrix W (d × d) gets an update ΔW = B·A, with A (r × d) and B (d × r). With rank r = 16 and d = 896, that's 2·896·16 ≈ 29k numbers instead of 803k.
  - The output becomes W·x + (α/r)·B·A·x, with α = 32.
  - B starts at zero, so training starts exactly at the base model.
  - The bet (it holds well in practice) is that the *change* needed for a new skill is low-rank, even though W itself isn't.
  - We put adapters on all 7 projection types in all 24 layers (q, k, v, o in attention; gate, up, down in the MLP): **8,798,208 trainable of 502,830,976 (1.75%)**.

### 4. Epochs, batches and gradient accumulation
**Why:** our first run swapped to disk and crawled. The fix is a core training trick.

- **ELI5:** You can't carry all the groceries at once, so you make several trips, but you only put things away once everything is in.
- **ELI10:**
  - An **epoch** is one pass over all examples. We did 3.
  - A **batch** is how many examples the model sees before one weight update. Bigger batches give a steadier direction but need more memory.
- **ELI18:**
  - The memory hog in a small model is the **output layer**: for every token it scores the whole 151,936-token vocabulary. A batch of 8 × 256 tokens is ~1.2 GB of float32 scores, times about 3 for the softmax and gradients.
  - Our first run (batch 8) pushed the PC into swap: 9 MB/s of swap reads, the CPU waiting 83% of the time, no step done in 9 minutes.
  - **Gradient accumulation:** run micro-batches of 2, add up their gradients (each scaled by ¼) over 4 micro-batches, then do one optimizer step. The math matches a batch of 8 (apart from padding effects) at about ¼ of the activation memory.
  - Result: **~10 s per step, 81 steps.**

### 5. Synthetic data (a model teaching a model)
**Why:** we had no dataset of "office worker replies". Making one by hand would take hours.

- **ELI5:** The big kid writes example answers so the little kid can practise.
- **ELI10:** Qwen 4B, running on our GPU, was given the persona and lab facts as a *system prompt* and wrote 215 replies (topics × question styles, plus some general-knowledge questions answered "correctly, then a joke").
- **ELI18:** This is **distillation of a prompt into weights**. The teacher needed a long system prompt to act like Pixel. The student is trained on the *outputs* with *no* system prompt, so after training it acts like Pixel unprompted.
  - This is how much of modern post-training data is made.
  - Risks: the student copies the teacher's mistakes and tics (the teacher loved emojis), and diversity is limited by the topic list.
  - The general-knowledge rows are there to slow **catastrophic forgetting**, where the model loses abilities it had before.

### 6. Overfitting and how to check a fine-tune
**Why:** a low training loss can mean "learned the style" or "memorized 215 answers". Only held-out tests tell them apart.

- **ELI5:** A student who memorized the practice test aces it, then fails the real one.
- **ELI10:** We test on 10 **new** prompts it never saw, and compare it with the untrained model.
- **ELI18:**
  - **LLM-as-judge:** Qwen 4B reads both replies in shuffled order, so it can't tell which is the intern, and picks the more "pixel-office worker" one. Judges have biases (length, position, their own style), so shuffling and a narrow, concrete question matter.
  - **Fact check:** 4 general questions with known answers, to catch forgetting.

### 7. From PyTorch to llama.cpp
- Training used PyTorch + Hugging Face PEFT (float32 on CPU).
- `convert_hf_to_gguf.py` turned the base model into a Q8_0 GGUF. `convert_lora_to_gguf.py` turned the adapter into its own small GGUF.
- llama-server loads the base and applies the adapter at run time (`lora =` in the preset), so one base file can serve many personalities.

### What we found
| | |
|---|---|
| Data | 215 synthetic chats by Qwen 4B (`labs/phase10/lora/data.jsonl`), about 20k tokens |
| Trainable | 8,798,208 of 502,830,976 weights (1.75%), rank 16, alpha 32, all 7 projections |
| Run | 3 epochs, 81 steps, effective batch 8 (2 × 4 accumulated), lr 2e-4 linear decay, **845 s on the i7-4770K**, no GPU |
| Loss | 3.67 (start) → 2.70 (step 10) → 1.98 (step 35) → 1.44 (step 60) → 1.66 (last step; single batches are noisy) |
| Adapter | 35 MB safetensors → **17.6 MB** GGUF (f16), served on top of the 531 MB Q8_0 base |
| Blind judge (Qwen 4B, 10 held-out prompts) | **intern 10, base 0** |
| General facts (4, graded by hand) | base 3/4, intern 3/4 |

What the numbers hide is in the replies (`labs/phase10/lora/eval.txt`):
- **Style moved completely.** "Any advice for a rainy day?" Base: a numbered list ("1. **Stay Hydrated**"). Intern: "Get a cup of coffee and hit Enter to see the GTX 970's fan spin while you type!"
- **The persona never appears in the prompt.** There was no system prompt at test time; the 17.6 MB adapter *is* the persona.
- **Forgetting, a little:** the intern answered "What is 9 times 6?" with "That's just two!" The base said 54. A small rank-16 adapter after 3 epochs on joke-heavy data was enough to bend arithmetic. Fixes: more general-knowledge rows, fewer epochs, or a lower rank.
- **The base model had its own failure:** it refused "Who painted the Mona Lisa?" as a "political or sensitive topic". Over-cautious post-training is a known failure of small instruct models. The intern said da Vinci.
- **It learned the teacher's facts and its habits.** It talks about the GTX 970, the fans, VRAM and the 2-bit model, and uses the teacher's emojis.
- **It's a 0.5B model:** fun, fast (runs anywhere) and confidently wrong at times. Don't ask it for advice.

The intern now writes some of the pixel office's lines (`scripts/office-quips.txt`). Most are joke setups with no punchline, because the filter kept only the first sentence.

### Quiz
1. Why does fine-tuning teach style better than facts?
2. What does loss 1.5 mean in probability terms?
3. Why do we mask the question tokens?
4. How many numbers does a rank-16 LoRA add to one 896 × 896 matrix?
5. Why did batch 8 swap on a 0.5B model?
6. What does gradient accumulation trade away?
7. Why train with no system prompt?
8. Why shuffle the order for the judge?

<details><summary>Answers</summary>

1. Pretraining saw ~18T tokens of facts; our ~20k tokens can reshape *how* it talks far more easily than add knowledge that sticks.
2. On average the right token got about e^−1.5 ≈ 22% probability.
3. We want to grade it on writing answers, not on predicting the user's question.
4. 2 × 896 × 16 = 28,672 (vs 802,816 in the matrix).
5. The output layer scores 151,936 tokens for every position: ~1.2 GB of float32 per 8 × 256 batch, times about 3 with softmax and gradients.
6. Speed: more, smaller passes. The math stays the same.
7. So the persona has to live in the adapter, which is the whole point (prompt distillation).
8. LLM judges prefer whichever reply comes first (or second) more often than chance; shuffling cancels that out.
</details>
