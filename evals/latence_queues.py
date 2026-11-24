#!/usr/bin/env python3
"""Origine des queues de latence de l'Assistant expérimental (V0.20). Lecture seule de la COPIE de la base.

Aligne chaque question d'un rapport audit_run (rc*-?.json) sur son événement `chat_assistant` (même ordre, durée à 2,5 s
près), puis décompose les appels au modèle (événements `llm`) faits après la dernière recherche : conclusion, reprise de
revérification, révision P3, extraction (P4). Le p95 est celui de palier5_detail.py (rang round(0,95·(n−1))).

Usage : python3 evals/latence_queues.py BASE.db RAPPORT.json [RAPPORT.json…]
"""
import json
import os
import sqlite3
import sys


def p95(v):
    v = sorted(v)
    return v[round(.95 * (len(v) - 1))]


def align(c, f):
    res = json.load(open(f))["resultats"]
    tot = [(res[q].get("assistant_exp") or {}).get("total_s", 0) for q in res]
    end = os.path.getmtime(f)
    ev = c.execute("select ts,data from events where kind='chat_assistant' and json_extract(data,'$.experimental')=1 "
                   "and ts between ? and ? order by ts", (end - sum(tot) - 60, end + 5)).fetchall()
    j, out = 0, {}
    for q, t in zip(res, tot):
        while j < len(ev) and abs(json.loads(ev[j][1])["seconds"] - t) > 2.5:
            j += 1
        if j < len(ev):
            out[q] = (t, json.loads(ev[j][1])["conclusion"], ev[j][0])
            j += 1
    return out


def calls(c, t, ts):
    rows = c.execute("select kind,data from events where ts between ? and ? and kind in ('llm','tool','chat_abstain_recheck_answer') "
                     "order by ts", (ts - t - 0.3, ts + 0.2)).fetchall()
    out, last = [], 0
    for k, d in rows:
        d = json.loads(d)
        if k == "llm":
            out.append({"cat": d["category"], "tok": d["usage"]["completion_tokens"], "s": d["seconds"], "stage": ""})
        elif k == "tool":
            last = len(out)
        elif out:
            out[-1]["stage"] = "revérification"
    return out[last:]


def main(db, files):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    for f in files:
        al = align(c, f)
        rows = []
        for q, (t, how, ts) in al.items():
            post = calls(c, t, ts)
            rev = post[-1]["s"] if "révision" in how and post and post[-1]["cat"] == "agent" else 0.0
            rows.append({"q": q, "s": t, "chemin": how, "revision_s": rev,
                         "plus_long": max(post, key=lambda x: x["s"]) if post else None})
        T = [r["s"] for r in rows]
        print(json.dumps({"rapport": f, "alignees": len(rows), "p95": p95(T) if T else None,
                          "queue": sorted(rows, key=lambda r: -r["s"])[:6]}, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
