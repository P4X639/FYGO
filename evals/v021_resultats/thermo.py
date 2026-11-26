"""Sonde thermique + garde : échantillon toutes les 2 s (GPU, CPU, W) ; GPU ≥ 95 °C ou CPU ≥ 98 °C pendant 30 s → fichier PAUSE ;
retiré quand GPU et CPU < 80 °C. Usage : thermo.py SORTIE.jsonl PAUSE  (s'arrête quand le fichier STOP existe à côté)."""
import glob, json, sys, time
from pathlib import Path
out, pause = Path(sys.argv[1]), Path(sys.argv[2]); stop = pause.with_name("STOP")
hw = {open(h + "/name").read().strip(): h for h in glob.glob("/sys/class/hwmon/hwmon*")}
def t(name, f="temp1_input"):
    try: return float(open(f"{hw[name]}/{f}").read()) / 1000
    except Exception: return None
def w():
    for f in ("power1_average", "power1_input"):
        try: return float(open(f"{hw['amdgpu']}/{f}").read()) / 1e6
        except Exception: pass
cpu_name = next((n for n in ("k10temp", "zenpower", "coretemp") if n in hw), None)
hot_since = None
with out.open("a") as f:
    while not stop.exists():
        g, c = t("amdgpu", "temp1_input"), t(cpu_name, "temp1_input") if cpu_name else None
        hot = (g or 0) >= 95 or (c or 0) >= 98
        hot_since = (hot_since or time.time()) if hot else None
        if hot_since and time.time() - hot_since >= 30 and not pause.exists():
            pause.write_text(time.strftime("%H:%M:%S")); f.write(json.dumps({"pause": time.time()}) + "\n")
        if pause.exists() and (g or 0) < 80 and (c or 0) < 80:
            pause.unlink(); f.write(json.dumps({"reprise": time.time()}) + "\n")
        f.write(json.dumps({"t": round(time.time(), 1), "gpu_c": g, "cpu_c": c, "w": w()}) + "\n"); f.flush()
        time.sleep(2)
