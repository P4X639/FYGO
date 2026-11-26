#!/usr/bin/env python3
"""Garde thermique des passages GPU (V0.21). Lit le thermo.jsonl écrit par docs/mesures-v020/thermo.py (un point / 2 s).
Arrêt conservateur : GPU ≥ 95 °C ou CPU ≥ 98 °C sur 30 s consécutives (15 points) → SIGTERM au groupe de processus du
passage, trace dans le journal ; la reprise est manuelle, après retour sous 80 °C (documentée dans le rapport).
Usage : garde_thermique.py THERMO.jsonl PGID"""
import json, os, signal, sys, time
f, pgid = sys.argv[1], int(sys.argv[2])
GPU, CPU, N = 95.0, 98.0, 15
while True:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        sys.exit(0)
    try:
        pts = [json.loads(l) for l in open(f).readlines()[-N:]]
    except (OSError, ValueError):
        pts = []
    if len(pts) == N and (all(p.get("gpu_c", 0) >= GPU for p in pts) or all(p.get("cpu_c", 0) >= CPU for p in pts)):
        print(time.strftime("%H:%M:%S"), "ARRÊT THERMIQUE", pts[-1], flush=True)
        os.killpg(pgid, signal.SIGTERM)
        sys.exit(3)
    time.sleep(10)
