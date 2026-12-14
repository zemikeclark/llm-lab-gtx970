"""Phase 10 LoRA, step 2: train a LoRA adapter on the CPU. Note: the training prompts have NO system prompt,
so the persona must live in the adapter itself."""
import json, os, sys, time, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import LoraConfig, get_peft_model
BASE, DATA, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
torch.manual_seed(0); torch.set_num_threads(8)
tok = AutoTokenizer.from_pretrained(BASE); model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float32)
model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
model.print_trainable_parameters(); sys.stdout.flush()
rows = [json.loads(l)["messages"] for l in open(DATA)]
ex = []
for m in rows:   # loss only on the assistant reply
    prompt = tok.apply_chat_template(m[:1], tokenize=False, add_generation_prompt=True)
    full = tok.apply_chat_template(m, tokenize=False)
    p, f = tok(prompt)["input_ids"], tok(full)["input_ids"][:int(os.environ.get("MAXLEN", 256))]
    ex.append((f, [-100] * len(p) + f[len(p):]))
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=float(os.environ.get("LR", 2e-4)))
EPOCHS, BS, ACC = int(os.environ.get("EPOCHS", 3)), 2, 4          # micro-batch 2, accumulate 4 = effective batch 8, about 1/4 of the memory
steps = EPOCHS * ((len(ex) + BS * ACC - 1) // (BS * ACC)); step = 0; micro = 0; t0 = time.time()
model.train()
for ep in range(EPOCHS):
    order = torch.randperm(len(ex)).tolist()
    for i in range(0, len(ex), BS):
        b = [ex[j] for j in order[i:i + BS]]; L = max(len(x) for x, _ in b)
        ids = torch.tensor([x + [tok.pad_token_id] * (L - len(x)) for x, _ in b])
        lab = torch.tensor([y + [-100] * (L - len(y)) for _, y in b])
        att = torch.tensor([[1] * len(x) + [0] * (L - len(x)) for x, _ in b])
        loss = model(input_ids=ids, attention_mask=att, labels=lab).loss
        (loss / ACC).backward(); micro += 1
        if micro % ACC and i + BS < len(ex): continue      # keep adding up gradients
        for g in opt.param_groups: g["lr"] = float(os.environ.get("LR", 2e-4)) * (1 - step / steps)
        opt.step(); opt.zero_grad(); step += 1
        if step % 5 == 0 or step == steps:
            print(f"epoch {ep+1} step {step}/{steps} loss {loss.item():.3f} {time.time()-t0:.0f}s", flush=True)
model.save_pretrained(OUT); print("saved", OUT, f"total {time.time()-t0:.0f}s")
