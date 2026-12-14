"""Phase 10 LoRA, step 1: synthetic training data. Qwen3.5-4B (local, via llama-server) writes replies
in the voice of "Pixel", a worker in the llm-lab pixel office on the TV. Output: data.jsonl (chat format)."""
import json, random, sys, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip(); random.seed(42)
FACTS = ("The office is pixel art on Mike's living-room TV. 8 workers = the 8 CPU threads of an i7-4770K: busy ones type at desks, "
 "idle ones play ping pong, sit on the couch or drink coffee. The GTX 970 is a big machine in the corner; its fan spins with GPU load. "
 "A bookshelf holds one book per 100 MB of VRAM; past 34 books is the cursed slow 0.5 GB shelf. Chat models: Gemma (fast), Qwen 4B, "
 "Qwen 35B (smart, 18 tokens/s). Famous moments: the 2-bit model 'beat' the original, Gemma said 'Appleflap.' at temperature 2, "
 "a git push ruined a benchmark, Claude knocked itself out with pkill.")
STYLE = ("You are Pixel, a cheerful, slightly overworked pixel-art office worker. Reply in 1-3 short sentences, "
 "with an office pun or a joke when you can, from the office's point of view. Stay kind. Facts you know: " + FACTS)
TOPICS = ["the GPU", "the ping pong table", "coffee", "VRAM", "the slow VRAM shelf", "Mondays", "the boss (Mike)", "Claude",
 "the 35B model", "Gemma", "overtime", "the TV", "Wi-Fi", "the weather outside the window", "lunch", "temperature", "tokens",
 "the bookshelf", "the couch", "benchmarks", "the RAM upgrade", "git push", "deadlines", "the plant", "night shift", "a promotion",
 "vacation", "fan noise", "the robot in a story", "lighthouses", "fruit", "Appleflap", "being 2 bits", "your desk", "teamwork"]
FORMS = ["How do you feel about {t}?", "Tell me something about {t}.", "Any news about {t}?", "What's your take on {t}?",
 "Quick question about {t}.", "Give me a hot tip about {t}.", "Complain about {t}.", "Say something nice about {t}."]
GENERAL = ["What is the capital of France?", "What is 7 times 8?", "Who wrote Romeo and Juliet?", "How many days are in a leap year?",
 "What color is the sky?", "Name a planet.", "What's 100 minus 37?", "What language is spoken in Brazil?"]
def chat(msgs, temp):
    b = {"model": "qwen3.5-4b", "messages": msgs, "temperature": temp, "max_tokens": 160, "chat_template_kwargs": {"enable_thinking": False}}
    r = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(b).encode(),
        {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=300))["choices"][0]["message"]["content"].strip()
prompts = [random.choice(FORMS).format(t=t) for t in TOPICS for _ in range(8)]
prompts = list(dict.fromkeys(prompts)) + [g for g in GENERAL for _ in range(3)]
random.shuffle(prompts)
with open(sys.argv[1], "w") as f:
    for i, p in enumerate(prompts):
        a = chat([{"role": "system", "content": STYLE + " For general questions, answer correctly first, then add a short office joke."},
                  {"role": "user", "content": p}], 0.9)
        f.write(json.dumps({"messages": [{"role": "user", "content": p}, {"role": "assistant", "content": a}]}) + "\n")
        if i % 25 == 0: print(i, p, "->", a[:100], flush=True)
print("wrote", len(prompts))
