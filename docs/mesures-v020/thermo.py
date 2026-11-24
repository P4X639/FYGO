#!/usr/bin/env python3
"""Échantillonne toutes les 2 s : température GPU (edge), CPU (Tctl), fréquence GPU, puissance, activité, fréquence CPU moyenne et max."""
import glob, json, sys, time
def rd(p, f=float):
    try: return f(open(p).read().split()[0])
    except Exception: return None
hw = {open(h + "/name").read().strip(): h for h in glob.glob("/sys/class/hwmon/hwmon*")}
g, k = hw.get("amdgpu"), hw.get("k10temp")
dev = glob.glob("/sys/class/drm/card*/device/gpu_busy_percent")[0].rsplit("/", 1)[0]
out = open(sys.argv[1], "w"); end = time.time() + float(sys.argv[2])
while time.time() < end:
    cf = [rd(p) for p in glob.glob("/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq")]; cf = [x for x in cf if x]
    out.write(json.dumps({"t": round(time.time(), 1), "gpu_c": (rd(g + "/temp1_input") or 0) / 1000, "cpu_c": (rd(k + "/temp1_input") or 0) / 1000,
        "sclk_mhz": (rd(g + "/freq1_input") or 0) / 1e6, "w": (rd(g + "/power1_average") or rd(g + "/power1_input") or 0) / 1e6,
        "busy": rd(dev + "/gpu_busy_percent"), "cpu_mhz_moy": round(sum(cf) / len(cf) / 1000) if cf else None,
        "cpu_mhz_max": round(max(cf) / 1000) if cf else None}) + "\n"); out.flush(); time.sleep(2)
