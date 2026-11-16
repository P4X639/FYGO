#!/usr/bin/env python3
"""Compare un modèle GGUF avec et sans adaptateur LoRA, servi par llama-server (CPU), sur le jeu de test.

Usage : python3 adapt/eval_gguf.py LLAMA_SERVER BASE.gguf LORA.gguf DOSSIER_JEU [port]
Prouve que l'adaptateur converti est utilisable par le moteur d'inférence de FYGO OS, pas seulement par PyTorch.
"""
import json, subprocess, sys, time, urllib.request
from pathlib import Path

server, base, lora, data = sys.argv[1:5]
port = int(sys.argv[5]) if len(sys.argv) > 5 else 8097
test = [json.loads(l) for l in (Path(data) / "test.jsonl").read_text().splitlines() if l.strip()]


def run(extra: list[str]) -> dict:
    p = subprocess.Popen([server, "-m", base, "--host", "127.0.0.1", "--port", str(port), "-dev", "none", "-ngl", "0", "-c", "2048", "-t", "8", "--jinja", *extra],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1); break
            except Exception:
                time.sleep(0.5)
        ok, t0, toks = 0, time.time(), 0
        for r in test:
            body = json.dumps({"messages": [{"role": "system", "content": r["system"]}, {"role": "user", "content": r["user"]}], "temperature": 0, "max_tokens": 48}).encode()
            d = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", body, {"Content-Type": "application/json"}), timeout=120))
            got = (d["choices"][0]["message"]["content"] or "").strip().split("\n")[0].strip()
            ok += got == r["assistant"]; toks += d["usage"]["completion_tokens"]
        return {"exact": ok, "sur": len(test), "secondes": round(time.time() - t0, 1), "jetons_generes": toks}
    finally:
        p.terminate(); p.wait(timeout=20)


print(json.dumps({"sans_adaptateur": run([]), "avec_adaptateur": run(["--lora", lora])}, ensure_ascii=False))
