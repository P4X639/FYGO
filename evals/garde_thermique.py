#!/usr/bin/env python3
"""Garde thermique des passages GPU (V0.21). Lit le thermo.jsonl écrit par docs/mesures-v020/thermo.py (un point / 2 s).
Arrêt conservateur : GPU ≥ 95 °C ou CPU ≥ 95 °C sur 30 s consécutives (15 points), ou SSD NVMe ≥ 85 °C sur 3 relevés
consécutifs (30 s) → SIGTERM au groupe de processus du passage, trace dans le journal ; la reprise est manuelle, après
retour sous 80 °C (documentée dans le rapport).
V0.23 : seuil CPU abaissé de 98 à 95 °C — Tjmax de 100 °C annoncée par AMD pour le Ryzen AI Max+ 395 (aucune limite
critique exposée par k10temp ni amdgpu ; 98 °C ne laissait que 2 °C de marge ; pic mesuré en mission : 93,8 °C) ; ajout
des SSD NVMe, qui exposent leurs propres limites (max 89 °C, crit 94 °C sur l'un des disques) et n'étaient pas surveillés.
Usage : garde_thermique.py THERMO.jsonl PGID"""
import json, os, signal, sys, time
f, pgid = sys.argv[1], int(sys.argv[2])
GPU, CPU, NVME, N = 95.0, 95.0, 85.0, 15
import glob


def nvme_max() -> float:
    v = []
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            if open(h + "/name").read().strip() == "nvme":
                v.append(int(open(h + "/temp1_input").read()) / 1000)
        except (OSError, ValueError):
            pass
    return max(v, default=0.0)


chaud = 0
while True:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        sys.exit(0)
    try:
        pts = [json.loads(l) for l in open(f).readlines()[-N:]]
    except (OSError, ValueError):
        pts = []
    chaud = chaud + 1 if nvme_max() >= NVME else 0
    if chaud >= 3 or (len(pts) == N and (all(p.get("gpu_c", 0) >= GPU for p in pts) or all(p.get("cpu_c", 0) >= CPU for p in pts))):
        print(time.strftime("%H:%M:%S"), "ARRÊT THERMIQUE", pts[-1] if pts else {}, "nvme", nvme_max(), flush=True)
        os.killpg(pgid, signal.SIGTERM)
        sys.exit(3)
    time.sleep(10)
