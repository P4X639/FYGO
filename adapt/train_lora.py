#!/usr/bin/env python3
"""Entraîne un adaptateur LoRA (PEFT) sur un petit modèle, sur CPU, puis compare le modèle initial et le modèle adapté.

Usage (dans l'environnement ~/upstream/venv-lora) :
  python -I adapt/train_lora.py --base DOSSIER_MODELE --data DOSSIER_JEU --out DOSSIER_SORTIE [--rank 16 --epochs 3 --threads 16]
Sortie : l'adaptateur (format PEFT) et metrics.json (exactitude avant / après sur le jeu de test, durées, pertes).
Aucun appel réseau : modèle et données sont lus sur disque.
"""
import argparse, json, os, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--base", required=True); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--rank", type=int, default=16); ap.add_argument("--epochs", type=int, default=3); ap.add_argument("--lr", type=float, default=3e-4)
ap.add_argument("--batch", type=int, default=16); ap.add_argument("--threads", type=int, default=16); ap.add_argument("--limit-test", type=int, default=100)
a = ap.parse_args()
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

torch.set_num_threads(a.threads); torch.manual_seed(0)
tok = AutoTokenizer.from_pretrained(a.base)
tok.pad_token = tok.pad_token or tok.eos_token
model = AutoModelForCausalLM.from_pretrained(a.base, torch_dtype=torch.float32)
load = lambda n: [json.loads(l) for l in (Path(a.data) / f"{n}.jsonl").read_text().splitlines() if l.strip()]
train, test = load("train"), load("test")[:a.limit_test]
prompt = lambda r: tok.apply_chat_template([{"role": "system", "content": r["system"]}, {"role": "user", "content": r["user"]}], tokenize=False, add_generation_prompt=True)


@torch.no_grad()
def accuracy(m) -> tuple[float, list]:
    m.eval(); ok, samples = 0, []
    for r in test:
        ids = tok(prompt(r), return_tensors="pt")
        out = m.generate(**ids, max_new_tokens=48, do_sample=False, pad_token_id=tok.pad_token_id)
        got = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip().split("\n")[0].strip()
        ok += got == r["assistant"]
        if len(samples) < 5:
            samples.append({"demande": r["user"], "attendu": r["assistant"], "obtenu": got})
    return ok / len(test), samples


t0 = time.time()
base_acc, base_samples = accuracy(model)
t_eval = time.time() - t0
print(f"modèle initial : {base_acc:.1%} ({t_eval:.0f} s)", flush=True)

model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
                                         target_modules=["q_proj", "k_proj", "v_proj", "o_proj"]))
trainable = sum(p.numel() for p in model.parameters() if p.requires_grad); total = sum(p.numel() for p in model.parameters())


def batchify(rows):
    ids, labels = [], []
    for r in rows:
        p = tok(prompt(r), add_special_tokens=False)["input_ids"]
        c = tok(r["assistant"] + tok.eos_token, add_special_tokens=False)["input_ids"]
        ids.append(p + c); labels.append([-100] * len(p) + c)          # la perte ne porte que sur la réponse
    n = max(map(len, ids))
    pad = lambda x, v: [row + [v] * (n - len(row)) for row in x]
    return torch.tensor(pad(ids, tok.pad_token_id)), torch.tensor(pad(labels, -100)), torch.tensor([[1] * len(r) + [0] * (n - len(r)) for r in ids])


opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr)
steps = a.epochs * ((len(train) + a.batch - 1) // a.batch)
sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=steps, pct_start=0.1)
losses, t0, step = [], time.time(), 0
for ep in range(a.epochs):
    model.train()
    order = torch.randperm(len(train)).tolist()
    for i in range(0, len(train), a.batch):
        x, y, mask = batchify([train[j] for j in order[i:i + a.batch]])
        loss = model(input_ids=x, attention_mask=mask, labels=y).loss
        loss.backward(); opt.step(); sched.step(); opt.zero_grad(); step += 1
        losses.append(round(loss.item(), 4))
        if step % 10 == 0:
            print(f"époque {ep + 1} pas {step}/{steps} perte {loss.item():.4f} ({time.time() - t0:.0f} s)", flush=True)
t_train = time.time() - t0
acc, samples = accuracy(model)
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
model.save_pretrained(out)
metrics = {"base": str(a.base), "rank": a.rank, "epochs": a.epochs, "lr": a.lr, "batch": a.batch, "train_examples": len(train), "test_examples": len(test),
           "trainable_params": trainable, "total_params": total, "trainable_percent": round(100 * trainable / total, 3),
           "accuracy_base": round(base_acc, 4), "accuracy_adapted": round(acc, 4), "train_seconds": round(t_train), "eval_seconds": round(t_eval),
           "loss_first": losses[0], "loss_last": losses[-1], "device": "cpu", "threads": a.threads, "torch": torch.__version__,
           "samples_base": base_samples, "samples_adapted": samples}
(out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in metrics.items() if not k.startswith("samples")}, ensure_ascii=False), flush=True)
