#!/usr/bin/env python3
"""Coût réel de chargement / déchargement des modèles (V0.11, chantier routage) — mesure PASSIVE, sans rien charger.

Lit le journal de fygo-llm (routeur llama-server) : chaque « load_model: loading model 'X' » suivi de « model loaded »
dans la même instance donne la durée de chargement (horloge interne de l'instance, à la milliseconde) ; chaque
« unload: stopping model instance name=Y » juste avant un chargement est une éviction (Y libéré pour charger X).
Usage : python3 scripts/charge-modeles.py [--depuis "2026-11-14"] [--json]   (hors bac à sable : journalctl --user)
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import collections
import json
import re
import statistics
import subprocess
import sys

since = sys.argv[sys.argv.index("--depuis") + 1] if "--depuis" in sys.argv else "7 days ago"
txt = subprocess.run(["journalctl", "--user", "-u", "fygo-llm", "--since", since, "--no-pager", "-o", "short-iso",
                      "--grep", "load_model: loading model|server_run_i: model loaded|unload: stopping model instance"],
                     capture_output=True, text=True).stdout
T = re.compile(r"(\d+)\.(\d\d)\.(\d{3})\.(\d{3}) I srv")
loads, evict, pending, last_unload = collections.defaultdict(list), collections.Counter(), {}, None
for line in txt.splitlines():
    inst = re.search(r"\]: \[(\d+)\]", line)
    m = T.search(line)
    if not m:
        continue
    t = int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000
    if "unload: stopping" in line:
        last_unload = re.search(r"name=(\S+)", line).group(1)
    elif "loading model" in line and inst:
        name = re.search(r"/([^/']+)\.gguf'", line).group(1)
        pending[inst.group(1)] = (name, t)
        if last_unload:
            evict[(last_unload, name)] += 1
            last_unload = None
    elif "model loaded" in line and inst and inst.group(1) in pending:
        name, t0 = pending.pop(inst.group(1))
        if t >= t0:
            loads[name].append(t - t0)
out = {"depuis": since, "chargements": {n: {"nombre": len(v), "median_s": round(statistics.median(v), 1), "max_s": round(max(v), 1),
                                            "min_s": round(min(v), 1)} for n, v in sorted(loads.items())},
       "evictions": [{"libere": a, "pour": b, "fois": c} for (a, b), c in evict.most_common()]}
if "--json" in sys.argv:
    print(json.dumps(out, ensure_ascii=False, indent=1))
else:
    print(f"Chargements de modèles (fygo-llm, depuis {since}) :")
    for n, d in out["chargements"].items():
        print(f"  {n:45s} {d['nombre']:4d} fois  médiane {d['median_s']:6.1f} s  (min {d['min_s']}, max {d['max_s']})")
    print("Évictions (modèle libéré → modèle chargé) :")
    for e in out["evictions"][:12]:
        print(f"  {e['libere']:28s} → {e['pour']:40s} {e['fois']} fois")
