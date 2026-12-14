# Inference and RAG, taught with our own lab

Every number here was measured on this PC (i7-4770K, 16 GB DDR3, GTX 970). Each topic climbs the same ladder:
**Why we tested it → ELI5 → ELI10 → ELI18 → What we found.** Skip a rung if you already know it.

---

## Part 1: Inference (how a model turns your message into an answer)

### 1.1 Tokens and the next-token loop
**Why:** every speed number in this lab is "tokens per second". You need to know what a token is to read them.

- **ELI5:** The model is a guessing machine. It reads your words and guesses the next word, then the next, one at a time, like finishing a sentence.
- **ELI10:** It doesn't use whole words but **tokens**: word pieces ("light" + "house"). About 1 token ≈ ¾ of an English word. It guesses one token, sticks it on the end, and guesses again. A 300-word story is about 400 tokens, so 400 guesses.
- **ELI18:** For each step the model outputs a **logit** (a raw score) for every token in its vocabulary (about 150,000 for Qwen). Softmax turns the scores into probabilities. The **sampler** picks one (Phase 8: temperature, top-p, min-p). That token is appended, and the loop repeats until an end token or `max_tokens`. This is **autoregressive decoding**: each token depends on all the ones before it, so tokens can't be generated in parallel within one answer.
- **What we found:** with the same seed and settings, output is identical every time (Phase 8, E4). GPU sampling (`--backend-sampling`) gave identical text and was faster (Gemma 54.6 → 68.0 tok/s).

### 1.2 Two phases: prefill and decode
**Why:** "Speed" means two different things, and they hit different hardware limits.

- **ELI5:** First the model reads your whole question (fast, like skimming). Then it writes the answer one word at a time (slower, like handwriting).
- **ELI10:** Reading is called **prefill**: all your tokens go through the model at once. Writing is called **decode**: one token at a time. The time until the first word appears is mostly prefill. The writing speed you watch is decode.
- **ELI18:** Prefill is one big matrix-times-matrix job (many tokens × weights): **compute-bound**, and the GPU's math units stay busy. Decode is a matrix-times-*vector* job per token. To make one token, the GPU must read **every active weight from memory once**, and does very little math per byte. So decode is **memory-bandwidth-bound**. Rule of thumb: max decode tok/s ≈ memory bandwidth ÷ bytes of active weights.
- **What we found:**
  - Gemma E2B prefill ~1000 tok/s vs decode ~69 tok/s on the same card.
  - Llama 1B on the CPU: 26 tok/s, close to what 22.7 GB/s of RAM bandwidth predicts (Phase 3).
  - Time to first token over the API (Phase 9): **85 ms** for Gemma, 2.5 s for the 35B. That is why streaming makes chat feel fast.

### 1.3 Why bandwidth is king (and the GTX 970's cursed shelf)
**Why:** it explains every model choice we made.

- **ELI5:** The GPU is a chef. The model's "recipe book" is huge. Each word of the answer means flipping through the whole book. A faster book-flipper means faster answers.
- **ELI10:** The GTX 970's video memory is fast (3.5 GB at 147 GB/s), but its last 0.5 GB is slow (20 GB/s). System RAM is slower still (22.7 GB/s). Whatever sits in slow memory drags every token down.
- **ELI18:** Rough ceilings:
  - Gemma E2B at Q4_0 has about 1.5 GB of weights in VRAM. 147 / 1.5 ≈ 100 tok/s in theory, 69 measured (kernel overheads, attention, sampling).
  - On the CPU side, everything over 3.4 GB pays the 20 GB/s penalty.
  - The pixel office's red "cursed shelf" is that slow 0.5 GB.
- **What we found:** the VRAM speed test (Phase 2) showed the cliff near 3.4 GB. Every config we keep stays below about 3.4 GB peak.

### 1.4 Quantization (making the recipe book smaller)
**Why:** smaller weights = fewer bytes per token = faster, and more fits.

- **ELI5:** Write the recipe in shorthand. It takes up less space and you flip faster, but tiny details can get lost.
- **ELI10:** Each weight is normally a 16-bit number. **Q4_0** stores it in about 4.5 bits: roughly ¼ the size. **Q8_0** is about half. Below 4 bits, quality drops faster.
- **ELI18:** Weights are stored in small blocks (32 values) that share a scale factor. K-quants and IQ-quants use smarter block layouts and lookup tables. On new GPUs those are nearly free, but on Maxwell (no `dp4a` instruction) the unpacking math costs real time. We judge quality with **KLD**: how far the quantized model's probabilities drift from the original. PPL (perplexity) fooled us on an instruct model.
- **What we found:**
  - Q4_0 is the fastest on this card (64.5 tok/s).
  - An "importance matrix" halves KLD at 4 bits and below (Phase 6).
  - The 2-bit model "beat" the original on PPL, which was the moment we stopped trusting PPL.

### 1.5 The KV cache (the model's short-term memory)
**Why:** it decides how long a conversation fits and how much VRAM is left.

- **ELI5:** While writing, the chef keeps sticky notes about everything already said, so it doesn't re-read the whole chat for every word.
- **ELI10:** For every token in the chat, the model saves two small vectors per layer: a **key** and a **value**. Longer chat = more sticky notes = more memory.
- **ELI18:**
  - KV bytes = 2 (K and V) × layers × KV heads × head size × context length × bytes per value.
  - Attention reads the whole cache for each new token, so long contexts also slow decode a little.
  - **Flash Attention** computes attention in tiles without writing the big score matrix to memory, which saves memory and time.
- **What we found:**
  - The formula matched the logs exactly (Phase 7).
  - Gemma's full 131k context needs only 780 MiB: it uses sliding-window and shared-KV tricks.
  - FA on saved 190 MiB for the 35B.
  - Without `-np 1`, the server *silently turned FA off* (Phase 7X).

### 1.6 Mixture of Experts (how a 35B model runs on a 4 GB card)
**Why:** this is the lab's headline result.

- **ELI5:** Instead of one giant chef, there are 256 specialist chefs, and for each word only 8 of them cook. You need a big kitchen to house them all, but each word only needs a few.
- **ELI10:** Qwen 35B-A3B has 35 billion weights, but only about 3 billion are **active** per token. The 12 GB file doesn't fit in 4 GB of VRAM, but the parts used for every token do.
- **ELI18:** A **router** layer picks the top-k experts per token. We keep attention, shared weights and the KV cache on the GPU, and put most expert layers in system RAM (`-ncmoe 38`). The CPU computes those experts with 8 threads. Decode is then limited by reading ~3B active params, mostly from RAM: 18 tok/s.
- **What we found:**
  - 17.6 tok/s in the real server at 16k context, 140 tok/s prefill.
  - The 32 GB RAM upgrade won't make decode much faster (same bandwidth), but it lets a higher-quality 4-bit version and the page cache fit.

### 1.7 Serving: one slot, queues and batching
**Why:** a family of users shares one GPU.

- **ELI5:** One chef, one order at a time. A second order waits in line.
- **ELI10:** The server has **slots**. With one slot, a second person waits a few seconds. With more slots, the chef cooks several orders at once, each a bit slower.
- **ELI18:**
  - **Continuous batching** runs several users' decode steps together. Decode is memory-bound, so reading the weights once for 2 users is almost free: total throughput rises.
  - The cost is a KV cache split across slots. On this build, more slots also meant FA silently off.
  - For a home with rare overlap, one slot at full speed is the better trade.
- **What we found:** two users on Gemma: A done in 2.7 s, B in 5.2 s. Each got 68.7 tok/s on its turn (Phase 9).

### 1.8 Ollama vs our llama.cpp (Phase 10)
**Why:** Ollama is the popular "easy button". Was our hand-tuning worth it?

- **ELI5:** Ollama is a meal kit. We cooked from scratch. Same ingredients; is ours tastier?
- **ELI10:** Ollama wraps llama.cpp (this version literally runs llama.cpp's own `llama-server` inside), picks settings for you and manages model files.
- **ELI18:**
  - Ollama v0.40.22 skipped its CUDA 13 build on our 2014 card ("compute capability not in compiled architectures") and fell back to CUDA 12.
  - Its defaults: Flash Attention **off**, batch 256, and llama.cpp's automatic "fit" to place weights.
  - No Maxwell patch, no GPU sampling.
- **What we found** (same GGUF files, same prompt, 256 tokens, temperature 0):

| | Ollama default | Ollama + FA | Ours (patched, tuned) |
|---|---|---|---|
| Gemma E2B decode | 56.6 tok/s | 63.1 | **68.4** |
| Qwen 35B decode | 16.6 (then 6.1 *) | 16.8 | **17.6–18.0** |

  - Ours is 8% faster on Gemma, and 21% faster than Ollama's defaults.
  - The 35B is closer: llama.cpp's auto-fit found a good GPU/RAM split on its own.
  - Where tuning matters most is reading long prompts. Ours uses `-ub 1024` (140 tok/s at 16k, Phase 7X). Ollama's batch is 256.

  \*The 6.1 was not Ollama's fault. Importing the model made Ollama keep its own 12 GB copy. With 16 GB of RAM, two 12 GB copies can't both stay cached, so weights were re-read from the SSD mid-answer. The same thing hit *our* server right after (13.4 tok/s) until we deleted Ollama's copy (back to 17.6–18.0). Lesson: **RAM for the page cache is part of inference speed** for MoE models whose experts live in RAM.

---

## Part 2: RAG (letting the model look things up)

### 2.1 What RAG is
**Why:** the models were trained before our lab existed. They know nothing about our results.

- **ELI5:** Instead of making the chef remember everything, give them a cookbook and a librarian. Before answering, the librarian finds the right page.
- **ELI10:** **R**etrieval-**A**ugmented **G**eneration. Search your documents for the parts that match the question, paste them into the prompt, and the model answers from them. The model's weights don't change.
- **ELI18:** The pipeline:
  1. Split the documents into **chunks**.
  2. Turn each chunk into an **embedding** vector.
  3. Store the vectors in an **index** (a vector database).
  4. At question time, embed the question and find the nearest chunks.
  5. Put the top-k chunks in the prompt.
  6. Generate.

  Quality depends mostly on step 4: if the right chunk isn't retrieved, the best model can't answer.
- **Versus fine-tuning:** RAG adds *knowledge* you can update anytime. Fine-tuning (Part 3) changes *behavior and style*. Rule of thumb: facts → RAG, voice → fine-tune.

### 2.2 Embeddings (meaning as coordinates)
**Why:** this is what makes "search by meaning" possible.

- **ELI5:** Every sentence gets a spot on a giant map. Sentences that mean similar things live close together, even with different words.
- **ELI10:** An **embedding model** turns text into a list of numbers: 1,024 for ours (Qwen3-Embedding-0.6B). "How fast is the wireless?" and "Wi-Fi ~41 Mbit/s" land near each other on that map.
- **ELI18:**
  - We take the model's hidden state at the last token (`--pooling last`) and normalize it.
  - Similarity = **cosine**: the dot product of normalized vectors, 1.0 = same direction.
  - Qwen3-Embedding is *instruction-aware*. Queries get a prefix ("Instruct: … Query:") but documents don't, which tilts the map toward question→answer matching.
  - Ours runs CPU-only as `llama-embed.service`, so it never takes VRAM from chat.
- **What we found:** 81 chunks of our notes embedded in 127 s on 4 CPU threads (slow but one-time). Queries take well under a second.

### 2.3 Keyword vs meaning vs hybrid search
**Why:** the classic method (keywords) is free and fast. Is the embedding model worth it?

- **ELI5:** The keyword librarian looks for the exact words you said. The meaning librarian understands what you mean.
- **ELI10:**
  - **BM25** scores chunks by how often your words appear, weighting rare words higher.
  - **Embeddings** score by meaning.
  - **Hybrid** blends both rankings.
- **ELI18:** BM25 is a tuned TF-IDF (k1 = 1.2, b = 0.75 length normalization). Our hybrid uses **reciprocal rank fusion**: score = Σ 1/(60 + rank) across both lists. It's simple and robust because it needs no score calibration. Production systems often add a **reranker**: a small model that rereads the top 20 pairs (question, chunk) and reorders them.
- **What we found** (`labs/phase10/rag_eval.py`, 12 questions, is the right file in the top 3?):

| Method | Hits |
|---|---|
| Keyword (BM25) | 10/12 |
| **Meaning (embeddings)** | **12/12** |
| Hybrid (RRF) | 11/12 |

  - Keyword missed "How fast is the wireless connection?" because our notes say "Wi-Fi", never "wireless". That's the **vocabulary mismatch** problem embeddings solve.
  - It also missed "switching to the big model": the notes say "swap" and "35B".
  - Hybrid lost one because BM25's wrong guesses pulled a right answer down. On jargon-heavy questions (error codes, flag names) keywords usually win, which is why hybrid is the common default.

### 2.4 Chunking and top-k (the knobs)
- **ELI10:** Chunks too big carry noise and waste context. Too small, they lose the surrounding meaning. Top-k is how many chunks go into the prompt.
- **ELI18:**
  - We use ~900 characters with 150 overlap, so a fact split across a boundary still appears whole somewhere.
  - Open WebUI is set to chunk 1024 / overlap 100, top-k 5.
  - Context math: 5 chunks × ~250 tokens ≈ 1.3k tokens of a 16k–32k window, which leaves room for the chat.
  - More k = better recall but slower prefill, and models get "lost in the middle" of long contexts.

### 2.5 RAG in the chat site
- In a chat, attach a file, or make a **Knowledge** collection (Workspace → Knowledge) and type `#` to pick it.
- Open WebUI chunks the file, sends the chunks to our embedding server (127.0.0.1:8081), stores the vectors, and adds the top 5 to your prompt.
- Try it: upload `labs/phase7x/results.md` and ask Qwen 4B "Why does the server need -np 1?"

### 2.6 Tools vs RAG
The `search_notes` tool (Phase 9M) is RAG the model *chooses* to run, with keyword search. Open WebUI's document RAG runs every time, by meaning. **Agentic RAG** (the model decides when and what to look up, then reads more if needed) is where the field is heading. It needs a model good at tool calls: on this card, Qwen 4B.

---

## Quiz (easy → hard)
1. What is a token, roughly?
2. Which phase makes "time to first word": prefill or decode?
3. Why does decode speed depend on memory bandwidth, not GPU math power?
4. Why does Q4_0 beat fancier K-quants *on this card*?
5. What grows with conversation length and lives in VRAM?
6. How does a 35B model run at 18 tok/s on a 4 GB card?
7. Why did our 35B drop to 13 tok/s right after the Ollama test?
8. Why did keyword search miss "wireless"?
9. When would you pick fine-tuning over RAG?
10. Why might a hybrid search score worse than meaning-only on our questions, yet still be a good default?

<details><summary>Answers</summary>

1. A word piece, about ¾ of a word.
2. Prefill.
3. Each token must stream all active weights from memory, with little math per byte.
4. Maxwell has no `dp4a`, so K/IQ unpacking costs extra math, while Q4_0 is simple to unpack.
5. The KV cache.
6. MoE: only ~3B weights are active per token. Experts sit in system RAM, attention and KV on the GPU.
7. Ollama's 12 GB copy pushed our model file out of the RAM page cache, so weights came from the SSD.
8. The notes say "Wi-Fi"; BM25 only matches exact words.
9. To change style or behavior (voice, format), not to add facts.
10. BM25's wrong guesses can pull a right answer down. But on exact terms (flags, error codes) keywords win, and hybrid is safer across many kinds of questions.
</details>
