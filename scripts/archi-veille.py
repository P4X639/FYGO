#!/usr/bin/env python3
"""Mise en veille des modèles (`sleep_idle_seconds`) : rejeu, sur le journal RÉEL du llama-server, de seuils différents.

Lecture seule (journalctl). Pour chaque modèle : horodatage de chaque requête (lignes `print_timing … eval time`), puis
pour chaque seuil T : nombre de réveils (intervalles sans requête > T), temps total de réveil (réveils × durée médiane de
réveil mesurée dans le même journal), et temps « en veille » gagné (somme des intervalles au-delà de T) multiplié par la
mémoire du modèle (estimation du routeur, var/reports/labo-memoire-routeur.json) = Gio·heures libérées.
Limite : le rejeu suppose les mêmes requêtes aux mêmes instants (pas de rétroaction) et ignore les évictions.

Usage : python3 scripts/archi-veille.py --depuis "2026-11-16" --memoire var/reports/labo-memoire-routeur.json
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.llmjournal import INST, SPAWN, WAKE, INIT, _inst_seconds, journal_lines  # noqa: E402

SEUILS = [120, 300, 600, 900, 1800, 3600, 7200]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--depuis", default="7 days ago")
    ap.add_argument("--memoire", default=str(ROOT / "var/reports/labo-memoire-routeur.json"))
    a = ap.parse_args()
    mem = {k: v.get("gpu_gio") for k, v in (json.loads(Path(a.memoire).read_text()).get("modeles") or {}).items()} if Path(a.memoire).exists() else {}
    port_model, req, wake_at, wakes = {}, {}, {}, {}
    first = last = None
    for ts, msg in journal_lines(a.depuis):
        first = first or ts
        last = ts
        s = SPAWN.search(msg)
        if s:
            port_model[s.group(2)] = s.group(1)
            continue
        i = INST.match(msg)
        if not i or i.group(1) not in port_model:
            continue
        name = port_model[i.group(1)]
        if "print_timing" in msg and " eval time" in msg and "prompt eval time" not in msg:
            req.setdefault(name, []).append(ts)
        elif WAKE in msg:
            wake_at[i.group(1)] = _inst_seconds(i)
        elif INIT in msg and i.group(1) in wake_at:
            wakes.setdefault(name, []).append(_inst_seconds(i) - wake_at.pop(i.group(1)))
    hours = (last - first) / 3600 if first and last else 0
    out = {"periode_h": round(hours, 1), "seuils_s": SEUILS, "modeles": {}}
    for name, ts in sorted(req.items()):
        ts.sort()
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        w = statistics.median(wakes[name]) if wakes.get(name) else None
        rows = []
        for T in SEUILS:
            n = sum(1 for g in gaps if g > T)
            saved_h = sum(g - T for g in gaps if g > T) / 3600
            rows.append({"seuil_s": T, "reveils": n, "reveils_par_jour": round(n / hours * 24, 1) if hours else None,
                         "attente_reveil_s": round(n * w, 1) if w else None, "veille_h": round(saved_h, 1),
                         "gio_heures_liberees": round(saved_h * mem[name], 1) if mem.get(name) else None})
        out["modeles"][name] = {"requetes": len(ts), "reveil_median_s": round(w, 2) if w else None, "n_reveils_mesures": len(wakes.get(name, [])),
                                "memoire_gio": mem.get(name), "intervalle_median_s": round(statistics.median(gaps), 1) if gaps else None,
                                "seuils": rows}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
