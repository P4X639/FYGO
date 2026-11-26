#!/usr/bin/env python3
"""Tests de santé de la mise en service (19/11) — LECTURE SEULE : aucun service redémarré, rien d'écrit hors du rapport.

Vérifie : services utilisateur actifs ; points de santé HTTP (boucle locale) ; missions non terminées et état réel de
leur processus (verrou) ; code réellement chargé par chaque service (démarrage du processus comparé aux commits) ;
âge de la dernière sauvegarde ; arbre Git propre. Code de sortie 0 si tout est vert, 1 sinon, 2 si une mission est vivante
(ne pas redémarrer le service qui l'exécute).
Usage (hors bac à sable : services locaux) : python3 scripts/health-check.py [--quiet]
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
UNITS = ["fygo-llm", "fygo-ui", "fygo-chat-adapter", "fygo-chat", "fygo-search"]
HTTP = {"fygo-llm": "http://127.0.0.1:8080/health", "fygo-ui": "http://127.0.0.1:8090/api/version",
        "fygo-chat-adapter": "http://127.0.0.1:8091/health", "fygo-chat": "http://127.0.0.1:8092/health",
        "fygo-search": "http://127.0.0.1:8888/healthz"}


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True, cwd=ROOT).stdout.strip()


def started(unit):
    pid = sh("systemctl", "--user", "show", unit, "-p", "MainPID").split("=")[-1]
    if not pid or pid == "0":
        return None
    ticks = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
    boot = next(float(x.split()[1]) for x in Path("/proc/stat").read_text().splitlines() if x.startswith("btime"))
    return boot + ticks / os.sysconf("SC_CLK_TCK")


def http(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return f"{type(e).__name__}"


def main():
    rep, ok = {"date": time.strftime("%Y-%m-%d %H:%M:%S")}, True
    head = sh("git", "rev-parse", "--short", "HEAD")
    svc = {}
    for u in UNITS:
        act = sh("systemctl", "--user", "is-active", u)
        code = http(HTTP[u])
        t = started(u)
        loaded = sh("git", "log", "-1", f"--before=@{int(t)}", "--format=%h") if t else None
        behind = int(sh("git", "rev-list", "--count", f"{loaded}..HEAD", "--", "fygo", "chat") or 0) if loaded else None
        svc[u] = {"actif": act, "http": code, "demarre": time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else None,
                  "code_charge": loaded, "commits_non_charges_fygo_chat": behind}
        ok &= act == "active" and code == 200
    rep["services"] = svc
    from fygo.system import System
    s = System()
    act = s.orchestrator.active()
    rep["missions_actives"] = act
    live = [m for m in act if m["processus"] == "vivante"]
    unknown = [m for m in act if m["processus"] == "inconnue" and m["statut"] == "en cours"]
    backups = sorted(Path.home().glob("backups/fygo-*.db"), key=lambda p: p.stat().st_mtime)
    rep["derniere_sauvegarde"] = {"fichier": backups[-1].name, "age_h": round((time.time() - backups[-1].stat().st_mtime) / 3600, 1)} if backups else None
    ok &= bool(backups) and rep["derniere_sauvegarde"]["age_h"] < 30
    dirty = sh("git", "status", "--porcelain")
    rep["git"] = {"head": head, "propre": not dirty}
    rep["verdict"] = ("MISSION VIVANTE : ne pas redémarrer le service qui l'exécute" if live else
                      "VÉRIFIER : mission « en cours » sans verrou (lancée par un code antérieur au 19/11)" if unknown else
                      "VERT" if ok else "ROUGE")
    if "--quiet" not in sys.argv:
        json.dump(rep, sys.stdout, ensure_ascii=False, indent=1)
        print()
    print(rep["verdict"], file=sys.stderr)
    sys.exit(2 if live or unknown else 0 if ok else 1)


if __name__ == "__main__":
    main()
