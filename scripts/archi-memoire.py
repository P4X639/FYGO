#!/usr/bin/env python3
"""Photographie mémoire des services FYGO (lecture seule) : mémoire cgroup de chaque unité fygo-*, RSS / swap de chaque
instance llama-server (par alias de modèle), conteneurs Podman, mémoire GPU (sysfs VRAM + GTT), RAM et swap de l'hôte.
Hors bac à sable (bus utilisateur, /proc des services). N'arrête, ne redémarre ni ne modifie rien.
Usage : python3 scripts/archi-memoire.py > var/reports/archi-memoire-AAAAMMJJ-HHMM.json
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import subprocess
import sys
import time
from pathlib import Path

MIB = 1024 * 1024


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def status(pid, key):
    try:
        m = re.search(rf"^{key}:\s+(\d+) kB", Path(f"/proc/{pid}/status").read_text(), re.M)
        return round(int(m.group(1)) / 1024, 1) if m else None
    except OSError:
        return None


def main() -> int:
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "unites": {}, "llama": [], "conteneurs": {}, "gpu": {}, "hote": {}}
    units = [l.split()[0] for l in run(["systemctl", "--user", "list-units", "fygo*", "--type=service", "--state=running",
                                         "--no-legend", "--plain"]).splitlines() if l.strip()]
    for u in units:
        kv = dict(l.split("=", 1) for l in run(["systemctl", "--user", "show", u, "-p", "MainPID", "-p", "MemoryCurrent",
                                                 "-p", "MemoryPeak", "-p", "NRestarts", "-p", "ActiveEnterTimestamp"]).splitlines() if "=" in l)
        pid = int(kv.get("MainPID") or 0)
        mc = kv.get("MemoryCurrent", "")
        out["unites"][u] = {"pid": pid, "cgroup_mio": round(int(mc) / MIB) if mc.isdigit() else None,
                            "pic_mio": round(int(kv["MemoryPeak"]) / MIB) if kv.get("MemoryPeak", "").isdigit() else None,
                            "rss_mio": status(pid, "VmRSS"), "swap_mio": status(pid, "VmSwap"),
                            "redemarrages": kv.get("NRestarts"), "actif_depuis": kv.get("ActiveEnterTimestamp")}
    for line in run(["ps", "-eo", "pid=,args="]).splitlines():
        if "llama-server" in line and "--alias" in line:
            pid = int(line.split()[0])
            alias = re.search(r"--alias (\S+)", line).group(1)
            out["llama"].append({"modele": alias, "pid": pid, "rss_mio": status(pid, "VmRSS"), "swap_mio": status(pid, "VmSwap")})
    for l in run(["podman", "stats", "--no-stream", "--format", "{{.Name}}|{{.MemUsage}}"]).splitlines():
        if "|" in l:
            n, m = l.split("|", 1)
            out["conteneurs"][n] = m.strip()
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        try:
            g = lambda k: round(int((card / "device" / k).read_text()) / 2**30, 2)      # noqa: E731
            out["gpu"] = {"vram_utilisee_gio": g("mem_info_vram_used"), "vram_totale_gio": g("mem_info_vram_total"),
                          "gtt_utilisee_gio": g("mem_info_gtt_used"), "gtt_totale_gio": g("mem_info_gtt_total")}
            break
        except (OSError, ValueError):
            continue
    mem = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines() if l.split()[1].isdigit()}
    out["hote"] = {k: round(mem[v] / 1024 / 1024, 2) for k, v in (("ram_totale_gio", "MemTotal"), ("ram_disponible_gio", "MemAvailable"),
                                                                  ("cache_gio", "Cached"), ("swap_total_gio", "SwapTotal"))}
    out["hote"]["swap_utilise_gio"] = round((mem["SwapTotal"] - mem["SwapFree"]) / 1024 / 1024, 2)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
