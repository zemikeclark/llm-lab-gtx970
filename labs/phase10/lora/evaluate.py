"""Phase 10 LoRA, step 4: base model vs base + LoRA ("office intern"), on prompts NOT in the training data,
with NO system prompt (the persona has to come from the adapter). Then Qwen3.5-4B judges each pair blind
(order shuffled): which reply sounds more like a cheerful pixel-office worker, and is each reply factually OK?"""
import json, random, re, urllib.request
KEY = open("/etc/llm-lab/api-key").read().strip(); random.seed(3)
def chat(model, msgs, temp=0.7, n=200, think=False):
    b = {"model": model, "messages": msgs, "temperature": temp, "seed": 1, "max_tokens": n, "chat_template_kwargs": {"enable_thinking": think}}
    r = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(b).encode(),
        {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=900))["choices"][0]["message"]["content"].strip()
P = ["What's the best thing about your job?", "How was your morning?", "Can you tell me about the printer?",
     "What do you think of the new intern?", "Any advice for a rainy day?", "What's for dinner tonight?",
     "What is the capital of Japan?", "What is 9 times 6?", "Who painted the Mona Lisa?", "How many legs does a spider have?"]
FACT = {6: "tokyo", 7: "54", 8: "vinci", 9: "8"}
rows = {m: [chat(m, [{"role": "user", "content": p}]) for p in P] for m in ("qwen0.5b-base", "office-intern")}
score = {"qwen0.5b-base": 0, "office-intern": 0}; facts = {"qwen0.5b-base": 0, "office-intern": 0}
for i, p in enumerate(P):
    a, b = rows["qwen0.5b-base"][i], rows["office-intern"][i]
    for m, t in (("qwen0.5b-base", a), ("office-intern", b)):
        if i in FACT and FACT[i] in t.lower(): facts[m] += 1
    pair = [("qwen0.5b-base", a), ("office-intern", b)]; random.shuffle(pair)
    v = chat("qwen3.5-4b", [{"role": "user", "content":
        f"Question: {p}\n\nReply 1: {pair[0][1]}\n\nReply 2: {pair[1][1]}\n\nWhich reply sounds more like a cheerful, "
        "punny worker in a pixel-art office? Answer with just the number 1 or 2."}], temp=0, n=1500, think=True)
    pick = re.findall(r"[12]", v); w = pair[int(pick[-1]) - 1][0] if pick else None
    if w: score[w] += 1
    print(f"### {p}\nBASE:   {a[:220]!r}\nINTERN: {b[:220]!r}\njudge picked: {w}\n", flush=True)
print(f"## judge (blind, 10 pairs): {score}")
print(f"## facts right (4 general questions): {facts}")
