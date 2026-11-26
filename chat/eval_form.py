"""Banc : consignes de forme retirées ou non de la requête de recherche (chat/adapter.py, search_query) — hors bac à sable.
Questions de evals/rag_demo.json à réponse connue, telles quelles puis suivies de consignes de forme ; toutes les bases.
Mesure : document attendu parmi les extraits transmis (6), et son rang. Aucun appel au modèle de réponse.
Usage : python3 -m chat.eval_form → var/form-strip-eval.json
"""
import json
import os
import sys
import time
from pathlib import Path

from chat.adapter import Adapter, search_query
from fygo.system import System

SUFFIXES = [" Compare-les et cite précisément les sources utilisées.",
            " Réponds en français, sous forme de tableau, en citant tes sources.",
            " Sois concis et indique les références exactes.",
            " Ne présente que les informations réellement accessibles, avec les sources."]


def main() -> int:
    a = Adapter(System(), "http://127.0.0.1:8091")
    base = [q for q in json.loads((Path(__file__).resolve().parent.parent / "evals" / "rag_demo.json").read_text()) if q.get("doc")]
    cases = [(q["q"], q["doc"], "sans consigne") for q in base] + [(q["q"] + s, q["doc"], s.strip()[:25]) for q in base for s in SUFFIXES]
    res = {}
    for mode in ("0", "1"):
        os.environ["FYGO_CHAT_FORM_STRIP"] = mode
        rows, t0 = [], time.time()
        for q, doc, kind in cases:
            hits = a.prepare({"model": "fygo-rag", "messages": [{"role": "user", "content": q}]})["hits"]
            names = [h["cite"].split(" · ", 1)[1].split(" #")[0] for h in hits]
            rows.append({"q": q, "kind": kind, "found": doc in names, "rank": names.index(doc) + 1 if doc in names else None})
        res[mode] = {"rows": rows, "seconds": round(time.time() - t0, 1)}
    summ = {}
    for mode, label in (("0", "avant"), ("1", "après")):
        rows = res[mode]["rows"]
        by = {}
        for r in rows:
            by.setdefault(r["kind"], []).append(r)
        summ[label] = {k: {"trouvé": sum(x["found"] for x in v), "sur": len(v),
                           "rang_moyen": round(sum(x["rank"] for x in v if x["rank"]) / max(1, sum(x["found"] for x in v)), 2)} for k, v in by.items()}
        summ[label]["total"] = {"trouvé": sum(r["found"] for r in rows), "sur": len(rows),
                                "premier_rang": sum(r["rank"] == 1 for r in rows)}
    worse = [b["q"] for b, c in zip(res["0"]["rows"], res["1"]["rows"]) if b["found"] and (not c["found"] or c["rank"] > b["rank"])]
    better = [b["q"] for b, c in zip(res["0"]["rows"], res["1"]["rows"]) if c["found"] and (not b["found"] or b["rank"] > c["rank"])]
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "cases": len(cases), "summary": summ, "worse": worse, "better": better}
    (a.system.cfg.path("data", "var") / "form-strip-eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k not in ("worse", "better")}, ensure_ascii=False, indent=1))
    print("moins bons après :", len(worse), worse[:5])
    print("meilleurs après :", len(better))
    return 0




def answers() -> int:
    """Bout en bout (modèle compris) : la question large du 17/11 et des variantes à réponse connue, avant / après."""
    flat = lambda x: x.lower().replace("\u202f", " ").replace("\xa0", " ").replace("\u2011", "-")      # même notation que chat/validate.py
    has = lambda text, keys: all(any(alt.lower() in flat(text) for alt in k.split("|")) for k in keys)
    a = Adapter(System(), "http://127.0.0.1:8091")
    ref = {q["q"]: q for q in json.loads((Path(__file__).resolve().parent.parent / "evals" / "rag_demo.json").read_text()) if q.get("doc")}
    picked = list(ref)[::7][:4]
    large = "Quelles sont les caractéristiques des modèles IA présents dans ma base documentaire ? Compare-les et cite précisément les sources utilisées."
    cases = [(large, None)] * 3 + [(q + s, ref[q]) for q in picked for s in SUFFIXES]
    out = {}
    for mode in ("0", "1"):
        os.environ["FYGO_CHAT_FORM_STRIP"] = mode
        rows = []
        for q, r in cases:
            res = a.rag_chat({"model": "fygo-rag", "messages": [{"role": "user", "content": q}]})
            text = res["choices"][0]["message"]["content"]
            meta = res.get("fygo", {}).get("rag", {})
            body = text.split("\n\n---\n")[0]
            rows.append({"q": q[:90], "abstention": "ne permettent pas de répondre" in body, "cited": len(meta.get("cited", [])),
                         "exact": has(body, r["keys"]) if r else None})
            print(mode, rows[-1], flush=True)
        out[mode] = {"large_answered": sum(not x["abstention"] and x["cited"] > 0 for x in rows[:3]), "large_runs": 3,
                     "exact": sum(bool(x["exact"]) for x in rows[3:]), "of": len(rows) - 3, "cited": sum(x["cited"] > 0 for x in rows[3:]), "rows": rows}
    path = Path(__file__).resolve().parent.parent / "var" / "form-strip-eval.json"
    d = json.loads(path.read_text())
    d["answers"] = out
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print({m: {k: v for k, v in o.items() if k != "rows"} for m, o in out.items()})
    return 0


if __name__ == "__main__":
    if any(a in ("-h", "--help") for a in sys.argv[1:]) or any(a not in ("--answers",) for a in sys.argv[1:]):
        print(__doc__ or "Usage : python3 -m chat.eval_form [--answers]")   # V0.22 : --help n'exécute plus l'évaluation
        sys.exit(0 if any(a in ("-h", "--help") for a in sys.argv[1:]) else 2)
    sys.exit(answers() if "--answers" in sys.argv else main())
