#!/usr/bin/env python3
"""Décomposition de la latence de l'Assistant expérimental par poste (V0.21). Lecture seule de la COPIE de la base.

Pour chaque question d'un rapport audit_run, aligné sur son événement `chat_assistant` (cf. latence_queues.py), répartit
la durée totale entre : tour 1 (choix de la base / première requête), tours suivants (recherches reformulées), appels
après la dernière recherche (conclusion, conclusion forcée, revérification, révision), et le reste (recherche RAG,
reclassement, contrôles : durée totale moins le temps modèle). Sort un résumé global et la queue (≥ p90).

Usage : python3 evals/decomp_latence.py BASE.db RAPPORT.json [RAPPORT.json…]
"""
import json, sqlite3, statistics, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from latence_queues import align, p95


def postes(c, t, ts):
    rows = c.execute("select kind,data from events where ts between ? and ? and kind in "
                     "('llm','tool','chat_recheck2','chat_base_hint','chat_abstain_recheck') order by ts",
                     (ts - t - 0.3, ts + 0.2)).fetchall()
    calls, tools, hint, rk = [], 0, 0, 0
    for k, d in rows:
        d = json.loads(d)
        if k == "llm":
            calls.append({"apres_outils": tools, "s": d["seconds"], "tok": d["usage"]["completion_tokens"],
                          "prompt": d["usage"]["prompt_tokens"], "cache": (d["usage"].get("prompt_tokens_details") or {}).get("cached_tokens", 0),
                          "raisonnement": d.get("reasoning_chars", 0), "outil": d.get("tool_calls", 0), "rk": rk})
        elif k == "tool":
            tools += 1
        elif k == "chat_base_hint":
            hint += 1
        else:
            rk = 1
    n = tools
    p = {"tour1": 0.0, "tours_suivants": 0.0, "apres_recherche": 0.0, "revérification": 0.0}
    for x in calls:
        if x["rk"]:
            p["revérification"] += x["s"]
        elif x["apres_outils"] == 0:
            p["tour1"] += x["s"]
        elif x["apres_outils"] < n or x["outil"]:
            p["tours_suivants"] += x["s"]
        else:
            p["apres_recherche"] += x["s"]
    modele = sum(x["s"] for x in calls)
    p["hors_modele"] = max(0.0, t - modele)
    return p, {"recherches": n, "appels": len(calls), "jetons": sum(x["tok"] for x in calls),
               "raisonnement_car": sum(x["raisonnement"] for x in calls), "indice": hint,
               "prompt_max": max((x["prompt"] for x in calls), default=0),
               "non_cache": sum(x["prompt"] - x["cache"] for x in calls)}


def main(db, files):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = []
    for f in files:
        for q, (t, how, ts) in align(c, f).items():
            p, info = postes(c, t, ts)
            rows.append({"q": q, "rapport": f.rsplit("/", 1)[-1], "s": t, "chemin": how, **p, **info})
    T = sorted(r["s"] for r in rows)
    seuil = T[round(.9 * (len(T) - 1))]
    def resume(sel):
        return {k: round(sum(r[k] for r in sel) / max(1, len(sel)), 2) for k in
                ("s", "tour1", "tours_suivants", "apres_recherche", "revérification", "hors_modele", "recherches", "appels", "jetons", "non_cache")}
    print(json.dumps({"n": len(rows), "mediane": statistics.median(T), "p95": p95(T), "p90": seuil,
                      "moyenne_tout": resume(rows), "moyenne_queue": resume([r for r in rows if r["s"] >= seuil]),
                      "moyenne_rapides": resume([r for r in rows if r["s"] <= statistics.median(T)]),
                      "queue": sorted([r for r in rows if r["s"] >= seuil], key=lambda r: -r["s"])}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
