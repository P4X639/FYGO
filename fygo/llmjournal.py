"""Mesures tirées du journal du llama-server de production (V0.9, laboratoire de modèles) — LECTURE SEULE.

Source : `journalctl --user -u fygo-llm` (le routeur llama-server écrit chaque évènement de ses instances). Rien n'est
chargé, déchargé ni redémarré : on relit ce qui s'est réellement passé.

Extrait, par modèle :
- chargements : durée entre le lancement de l'instance et « model loaded » (horloge de l'instance) ;
- réveils après mise en veille (`--sleep-idle-seconds`) : « exiting sleeping state » → « load_model: initializing » ;
- mises en veille, évictions LRU (`models_max`, marge mémoire) ;
- par requête : débit de génération, lecture de l'invite, jetons (lignes `print_timing`), pour la dispersion entre mesures.

Le format des lignes est celui de llama.cpp b12418 (`[PORT] M.SS.mmm.uuu I srv …`). Une ligne inconnue est ignorée.
"""
from __future__ import annotations

import re
import statistics
import subprocess
import time

SPAWN = re.compile(r"load: spawning server instance with name=(\S+) on port (\d+)")
INST = re.compile(r"^\[(\d+)\] (\d+)\.(\d+)\.(\d+)\.(\d+) ")
LOADED = "server_run_i: model loaded"
WAKE = "handle_sleep: server is exiting sleeping state"
SLEEP = "handle_sleep: server is entering sleeping state"
INIT = "load_model: initializing"
EVICT = re.compile(r"evicting idle LRU name=(\S+)")
TG = re.compile(r"eval time =\s+([\d.]+) ms /\s+(\d+) tokens \(.*?([\d.]+) tokens per second\)")
TASK = re.compile(r"\| task (\d+) \|")


def _inst_seconds(m) -> float:
    return int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1e3 + int(m.group(5)) / 1e6


def _stats(xs: list[float]) -> dict | None:
    xs = [x for x in xs if isinstance(x, (int, float))]
    if not xs:
        return None
    med = statistics.median(xs)
    sd = statistics.pstdev(xs) if len(xs) > 1 else 0.0
    q = sorted(xs)
    return {"n": len(xs), "mediane": round(med, 2), "min": round(q[0], 2), "max": round(q[-1], 2),
            "p10": round(q[int(0.1 * (len(q) - 1))], 2), "p90": round(q[int(0.9 * (len(q) - 1))], 2),
            "cv_pct": round(100 * sd / statistics.mean(xs), 1) if statistics.mean(xs) else None}


def parse(lines, min_gen_tokens: int = 64) -> dict:
    """`lines` : itérable de (horodatage unix, message). Renvoie les mesures par modèle."""
    port_model: dict[str, str] = {}
    spawn_ts: dict[str, float] = {}
    pending_eval: dict[tuple, dict] = {}       # (port, tâche) → lecture de l'invite en attente de la génération
    wake_at: dict[str, float] = {}
    per: dict[str, dict] = {}
    first = last = None

    def M(name):
        return per.setdefault(name, {"chargements": [], "reveils": [], "veilles": 0, "evictions": 0, "gen_tps": [],
                                     "prompt_tps": [], "requetes": 0})
    for ts, msg in lines:
        first = first if first is not None else ts
        last = ts
        s = SPAWN.search(msg)
        if s:
            port_model[s.group(2)] = s.group(1)
            spawn_ts[s.group(2)] = ts
            continue
        e = EVICT.search(msg)
        if e:
            M(e.group(1))["evictions"] += 1
            continue
        i = INST.match(msg)
        if not i:
            continue
        port = i.group(1)
        name = port_model.get(port)
        if not name:
            continue
        t_inst = _inst_seconds(i)
        if LOADED in msg:
            M(name)["chargements"].append({"ts": spawn_ts.get(port, ts), "secondes": round(t_inst, 2)})
        elif WAKE in msg:
            wake_at[port] = t_inst
        elif SLEEP in msg:
            M(name)["veilles"] += 1
        elif INIT in msg and port in wake_at:
            M(name)["reveils"].append({"ts": ts, "secondes": round(t_inst - wake_at.pop(port), 2)})
        elif "print_timing" in msg:
            tk = TASK.search(msg)
            g = TG.search(msg)
            if not (tk and g):
                continue
            key = (port, tk.group(1))
            if "prompt eval time" in msg:
                pending_eval[key] = {"prompt_tps": float(g.group(3)), "prompt_tokens": int(g.group(2))}
            else:
                p = pending_eval.pop(key, {})
                rec = M(name)
                rec["requetes"] += 1
                if int(g.group(2)) >= min_gen_tokens:           # générations trop courtes : débit non significatif
                    rec["gen_tps"].append(float(g.group(3)))
                if p.get("prompt_tokens", 0) >= 512:            # lecture d'invite significative seulement
                    rec["prompt_tps"].append(p["prompt_tps"])
    out = {}
    for name, r in sorted(per.items()):
        loads = [x["secondes"] for x in r["chargements"]]
        wakes = [x["secondes"] for x in r["reveils"]]
        out[name] = {"chargement_s": _stats(loads), "chargements": r["chargements"][-10:],
                     "reveil_s": _stats(wakes), "veilles": r["veilles"], "evictions": r["evictions"],
                     "requetes": r["requetes"], "generation_tps": _stats(r["gen_tps"]), "lecture_invite_tps": _stats(r["prompt_tps"])}
    return {"periode": {"debut": first, "fin": last}, "modeles": out}


def journal_lines(since: str = "7 days ago", unit: str = "fygo-llm"):
    """Lignes du journal systemd de l'unité utilisateur (lecture seule). Hors bac à sable : bus utilisateur requis."""
    p = subprocess.Popen(["journalctl", "--user", "-u", unit, "--since", since, "--no-pager", "-o", "short-unix"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
    rx = re.compile(r"^(\d+\.\d+) \S+ [^:]+: (.*)$")
    for line in p.stdout:
        m = rx.match(line)
        if m:
            yield float(m.group(1)), m.group(2)
    p.wait()


def collect(since: str = "7 days ago") -> dict:
    t0 = time.time()
    res = parse(journal_lines(since))
    res.update(source=f"journalctl --user -u fygo-llm --since '{since}' (lecture seule)", date=time.time(),
               duree_analyse_s=round(time.time() - t0, 1))
    return res
