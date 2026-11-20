#!/usr/bin/env python3
"""Mission V0.10, chantier 7 — banc du décodage spéculatif par n-grammes (sans téléchargement) sur une instance
llama-server ISOLÉE (port 8086, jamais la production :8080), modèle gpt-oss-20b, Vulkan, à lancer sous le verrou GPU.

Configurations : none (référence), ngram-mod, ngram-simple. Invites : réponses documentaires qui recopient des extraits
(cas favorable) et une conversation libre (cas défavorable). Décodage glouton (temperature 0, graine fixe) : la sortie doit
être IDENTIQUE à la référence (le décodage spéculatif ne change pas le résultat en glouton) ; sinon c'est signalé.
Mesures : débit de génération (timings.predicted_per_second), premier jeton, jetons d'ébauche proposés / acceptés, mémoire GPU.
Usage : flock ~/experiments/.gpu-bench.lock python3 scripts/banc-ngram-v010.py --rep 3 > rapport.json
"""
import argparse
import glob
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BIN = Path("~/upstream/llama.cpp-b12418-vulkan/llama-b12418/llama-server").expanduser()
MODEL = Path("~/models/gpt-oss-20b-MXFP4.gguf").expanduser()
PORT = 8086
CONFS = {"none": [], "ngram-mod": ["--spec-type", "ngram-mod"], "ngram-simple": ["--spec-type", "ngram-simple"]}
EXTRAIT = ("[python-docs · subprocess.txt #16/60] For maximum reliability, use a fully qualified path for the executable. To search "
           "for an unqualified name on PATH, use shutil.which(). On all platforms, passing sys.executable is the recommended way to "
           "launch the current Python interpreter again, and use the -m command-line format to launch an installed module.\n"
           "[inference-locale · server-README.md #67/174] repeat_last_n: Last n tokens to consider for penalizing repetition. "
           "Default: 64, where 0 is disabled. presence_penalty: Repeat alpha presence penalty. Default: 0.0, which is disabled. "
           "frequency_penalty: Repeat alpha frequency penalty. Default: 0.0, which is disabled. dry_multiplier: Set the DRY "
           "(Don't Repeat Yourself) repetition penalty multiplier. Default: 0.0, which is disabled. dry_base: Set the DRY repetition "
           "penalty base value. Default: 1.75")
PROMPTS = {
    "doc-recopie": f"Extraits :\n{EXTRAIT}\n\nRecopie mot pour mot, sans rien changer, chaque phrase des extraits qui donne une valeur par défaut, chacune suivie de son renvoi entre crochets.",
    "doc-synthese": f"Extraits :\n{EXTRAIT}\n\nQuestion : quelles options de pénalité de répétition existent et quelles sont leurs valeurs par défaut ? Réponds en français en citant les renvois.",
    "conversation": "Explique en quelques paragraphes, en français, pourquoi la mémoire unifiée est utile pour faire tourner des modèles de langage en local.",
}


def vram() -> int | None:
    vals = []
    for f in glob.glob("/sys/class/drm/card*/device/mem_info_vram_used") + glob.glob("/sys/class/drm/card*/device/mem_info_gtt_used"):
        try:
            vals.append(int(open(f).read()))
        except OSError:
            pass
    return sum(vals) if vals else None


def post(body: dict) -> dict:
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/completion", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())


def start(extra: list[str]) -> subprocess.Popen:
    args = [str(BIN), "-m", str(MODEL), "--host", "127.0.0.1", "--port", str(PORT), "-ngl", "999", "-c", "8192",
            "--parallel", "1", "--no-webui", *extra]
    p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, start_new_session=True)
    for _ in range(240):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2) as r:
                if r.status == 200:
                    return p
        except OSError:
            pass
        if p.poll() is not None:
            raise RuntimeError("llama-server s'est arrêté : " + (p.stderr.read() or "")[-800:])
        time.sleep(0.5)
    raise RuntimeError("llama-server ne répond pas")


def one(prompt: str) -> dict:
    body = {"messages": [{"role": "user", "content": prompt}], "temperature": 0, "seed": 1, "max_tokens": 400,
            "chat_template_kwargs": {"reasoning_effort": "low"}}
    t0 = time.time()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.loads(r.read())
    tm = d.get("timings") or {}
    msg = d["choices"][0]["message"]
    return {"texte": (msg.get("reasoning_content") or "") + "\n--\n" + (msg.get("content") or ""), "total_s": round(time.time() - t0, 3),
            "debit": tm.get("predicted_per_second"), "jetons": tm.get("predicted_n"), "lecture_ms": tm.get("prompt_ms"),
            "ebauche": tm.get("draft_n"), "acceptes": tm.get("draft_n_accepted")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rep", type=int, default=3)
    a = ap.parse_args()
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "moteur": str(BIN), "modele": MODEL.name, "port": PORT, "configurations": {}}
    ref = {}
    for name, extra in CONFS.items():
        v0 = vram()
        p = start(extra)
        try:
            one("Bonjour")                                                       # chauffe
            rows = {k: [one(v) for _ in range(a.rep)] for k, v in PROMPTS.items()}
        finally:
            v1 = vram()
            os.killpg(p.pid, 15)
            p.wait(timeout=30)
        conf = {"memoire_gpu_gio": round((v1 - v0) / 2**30, 2) if v0 and v1 else None, "invites": {}}
        for k, rs in rows.items():
            if name == "none":
                ref[k] = rs[0]["texte"]
            conf["invites"][k] = {"debit_median": statistics.median(r["debit"] for r in rs), "debits": [r["debit"] for r in rs],
                                  "total_median_s": statistics.median(r["total_s"] for r in rs), "jetons": rs[0]["jetons"],
                                  "ebauche": rs[0]["ebauche"], "acceptes": rs[0]["acceptes"],
                                  "identique_a_la_reference": all(r["texte"] == ref.get(k) for r in rs),
                                  "stable_entre_repetitions": len({r["texte"] for r in rs}) == 1}
        out["configurations"][name] = conf
        print(name, json.dumps({k: (v["debit_median"], v["identique_a_la_reference"]) for k, v in conf["invites"].items()}), file=sys.stderr, flush=True)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
