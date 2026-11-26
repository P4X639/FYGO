#!/usr/bin/env python3
"""V0.12 — essai ISOLÉ : quelles lectures d'état empêchent la mise en veille d'un modèle du routeur llama-server ?

Hypothèse (docs/V012-RESSOURCES.md § 2) : `GET /slots?model=X`, utilisé par `route.router_state` (portail, conseil,
labo) pour savoir si un modèle est occupé, est transmis à l'instance du modèle et remet à zéro son compteur
d'inactivité : un modèle « loaded » interrogé régulièrement ne s'endort jamais.

Banc : un SECOND routeur llama-server, privé (127.0.0.1, port libre), avec le SEUL modèle d'embeddings 0,6B, sur CPU
(aucune mémoire GPU), `--sleep-idle-seconds` court ; sous le verrou ~/experiments/.gpu-bench.lock. Le routeur de
production n'est jamais contacté. Usage (hors bac à sable) :
    flock ~/experiments/.gpu-bench.lock python3 scripts/essai-veille.py [--idle 6] [--json]
"""
from __future__ import annotations

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

BIN = Path(os.path.expanduser(os.environ.get("FYGO_LLAMA_BIN", "~/upstream/llama.cpp-b12418-vulkan/llama-b12418")))
MODEL = Path(os.path.expanduser("~/models/Qwen3-Embedding-0.6B-Q8_0.gguf"))
IDLE = int(sys.argv[sys.argv.index("--idle") + 1]) if "--idle" in sys.argv else 6


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> dict:
    port = free_port()
    root = f"http://127.0.0.1:{port}"
    tmp = Path(tempfile.mkdtemp(prefix="essai-veille-"))
    (tmp / "preset.ini").write_text(f"version = 1\n\n[embed]\nmodel = {MODEL}\nctx-size = 2048\nn-gpu-layers = 0\n"
                                    "device = none\nthreads = 4\nembeddings = true\npooling = last\n")
    cmd = [str(BIN / "llama-server"), "--host", "127.0.0.1", "--port", str(port), "--models-preset", str(tmp / "preset.ini"),
           "--models-max", "1", "--sleep-idle-seconds", str(IDLE), "--no-webui"]
    log = open(tmp / "server.log", "wb")
    proc = subprocess.Popen(cmd, env=dict(os.environ, LD_LIBRARY_PATH=str(BIN)), stdout=log, stderr=subprocess.STDOUT)

    def get(path):
        with urllib.request.urlopen(root + path, timeout=10) as r:
            return json.load(r)

    def state():
        return {m["id"]: (m.get("status") or {}).get("value") for m in get("/models")["data"]}.get("embed")

    def embed():
        req = urllib.request.Request(root + "/v1/embeddings", data=json.dumps({"model": "embed", "input": ["essai"]}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            r.read()

    def wait_state(want, limit):
        t0 = time.time()
        while time.time() - t0 < limit:
            if state() == want:
                return round(time.time() - t0, 1)
            time.sleep(0.5)
        return None

    out = {"banc": {"llama_server": str(BIN), "modele": MODEL.name, "cpu_seulement": True, "sleep_idle_seconds": IDLE}, "essais": {}}
    try:
        for _ in range(60):
            try:
                get("/models")
                break
            except OSError:
                time.sleep(0.5)
        # témoin : une requête puis rien → la veille doit arriver ≈ IDLE s plus tard
        embed()
        out["essais"]["temoin_sans_lecture"] = {"veille_apres_s": wait_state("sleeping", IDLE * 4)}
        print("témoin", out["essais"]["temoin_sans_lecture"], file=sys.stderr, flush=True)
        # lectures répétées pendant 3 × IDLE, toutes les IDLE/3 s
        for name, path in (("GET /models (routeur)", "/models"), ("GET /slots?model=embed", "/slots?model=embed"),
                           ("GET /props?model=embed", "/props?model=embed"), ("GET /health", "/health")):
            embed()                                               # réveil (ou chargement) par une vraie requête
            wait_state("loaded", 30)
            states, t0 = [], time.time()
            while time.time() - t0 < 3 * IDLE:
                try:
                    get(path)
                    code = 200
                except urllib.error.HTTPError as e:
                    code = e.code
                states.append(state())
                time.sleep(IDLE / 3)
            after = wait_state("sleeping", IDLE * 4)
            print(name, "→", states, after, file=sys.stderr, flush=True)
            out["essais"][name] = {"code_http": code, "lectures": len(states), "endormi_pendant_les_lectures": "sleeping" in states,
                                   "veille_apres_arret_des_lectures_s": after}
    finally:
        proc.terminate()
        try:
            proc.wait(20)
        except subprocess.TimeoutExpired:
            proc.kill()
    out["journal"] = str(tmp / "server.log")
    return out


if __name__ == "__main__":
    r = main()
    print(json.dumps(r, ensure_ascii=False, indent=1))
