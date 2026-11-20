#!/usr/bin/env python3
"""Mesure d'une commande `fygo creative …` (docs/CREATIVE-EDITION.md, § mesures).

Lance la commande donnée après `--`, échantillonne toutes les 0,2 s : RSS de chaque processus `sd-cli` (descendants compris,
via /proc) et compteurs globaux du pilote amdgpu (mem_info_vram_used, mem_info_gtt_used). Rapporte le pic de RSS et le pic de
mémoire GPU **au-dessus du niveau mesuré juste avant** (les compteurs sont globaux : un autre processus GPU fausserait l'écart ;
les mesures se font sous `flock ~/experiments/.gpu-bench.lock`, un seul banc à la fois). Ajoute une ligne JSON à --log.

    flock ~/experiments/.gpu-bench.lock python3 scripts/creative-edit-bench.py --label inpaint-bas --log var/reports/creative-v010/bench.jsonl -- \\
        python3 -m fygo creative edit "…" --project mouton --op inpaint
"""
import argparse
import glob
import json
import subprocess
import sys
import threading
import time


def gpu() -> dict:
    out = {}
    for k in ("vram", "gtt"):
        vals = []
        for f in glob.glob(f"/sys/class/drm/card*/device/mem_info_{k}_used"):
            try:
                vals.append(int(open(f).read()))
            except OSError:
                pass
        out[k] = sum(vals) if vals else None
    return out


def sdcli_rss() -> int:
    tot = 0
    for st in glob.glob("/proc/[0-9]*/status"):
        try:
            txt = open(st).read()
        except OSError:
            continue
        if "\nName:\tsd-cli\n" in "\n" + txt[:200] or txt.startswith("Name:\tsd-cli"):
            for line in txt.splitlines():
                if line.startswith("VmRSS:"):
                    tot += int(line.split()[1]) * 1024
    return tot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    base = gpu()
    peak = {"rss": 0, "vram": 0, "gtt": 0}
    stop = threading.Event()

    def sample():
        while not stop.is_set():
            peak["rss"] = max(peak["rss"], sdcli_rss())
            g = gpu()
            for k in ("vram", "gtt"):
                if g[k] is not None:
                    peak[k] = max(peak[k], g[k])
            time.sleep(0.2)

    th = threading.Thread(target=sample, daemon=True)
    th.start()
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True)
    dt = time.time() - t0
    stop.set()
    th.join()
    try:
        res = json.loads(p.stdout)
    except ValueError:
        res = {"stdout": p.stdout[-800:], "stderr": p.stderr[-800:]}
    gib = lambda b: round(b / 2**30, 2)
    row = {"label": a.label, "date": time.strftime("%Y-%m-%d %H:%M:%S"), "code": p.returncode, "wall_s": round(dt, 1),
           "engine_s": res.get("seconds"), "rss_peak_gib": gib(peak["rss"]),
           "vram_base_gib": gib(base["vram"] or 0), "vram_peak_delta_gib": gib(peak["vram"] - (base["vram"] or 0)) if base["vram"] else None,
           "gtt_base_gib": gib(base["gtt"] or 0), "gtt_peak_delta_gib": gib(peak["gtt"] - (base["gtt"] or 0)) if base["gtt"] else None,
           **{k: res.get(k) for k in ("id", "op", "width", "height", "strength", "seed", "file", "sha256", "project", "comparaison")}}
    if p.returncode:
        row["error"] = (p.stderr or p.stdout)[-600:]
    with open(a.log, "a") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps(row, ensure_ascii=False, indent=1))
    sys.exit(p.returncode)


if __name__ == "__main__":
    main()
