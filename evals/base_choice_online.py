#!/usr/bin/env python3
"""Choix de base par le modèle, avec le signal P2 d'origine et le signal élargi (chantier fiabilité 2) — copie de la base.

FYGO Assistant expérimental (P1–P4, dans ce processus, sans HTTP) répond aux questions d'un jeu ; on relève les appels
`kb_search` (base demandée). Deux conditions par question, ordre alterné : `origine` (FYGO_CHAT_P2_WIDE absent) et `elargi`
(FYGO_CHAT_P2_WIDE=1). Mesures : première base interrogée attendue ; base attendue atteinte ; nombre de recherches ;
abstention sur les questions sans réponse. Aucune écriture hors de la copie de la base (événements de journal).
Usage : FYGO_CONFIG=<copie> python3 evals/base_choice_online.py [dev|jeu3] [répétitions] > rapport.json   (sous verrou GPU)
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
os.environ["FYGO_CHAT_EXPERIMENTAL"] = "1"
os.environ.setdefault("FYGO_CITE_LABELS", "1")
from audit_run import abstains  # noqa: E402
import p2_signal_eval as P  # noqa: E402

log = lambda *a: print(*a, file=sys.stderr, flush=True)


def main(which: str, reps: int) -> dict:
    from chat.adapter import Adapter
    from fygo.system import System
    s = System()
    a = Adapter(s, "http://127.0.0.1:8094")
    qs = P.load(which, s.store)
    calls = []
    real = a.assistant.execute

    def spy(name, args, convo):
        if name == "kb_search":
            calls.append(str(args.get("kb") or "auto"))
        return real(name, args, convo)
    a.assistant.execute = spy
    rows = []
    for rep in range(reps):
        for i, q in enumerate(qs):
            order = ["origine", "elargi"] if (i + rep) % 2 == 0 else ["elargi", "origine"]
            for cond in order:
                if cond == "elargi":
                    os.environ["FYGO_CHAT_P2_WIDE"] = "1"
                else:
                    os.environ.pop("FYGO_CHAT_P2_WIDE", None)
                calls.clear()
                t0 = time.time()
                try:
                    text = "".join(a.assistant.answer({"messages": [{"role": "user", "content": q["q"]}]}))
                except Exception as e:          # noqa: BLE001
                    text = f"ERREUR {type(e).__name__}"
                body = text.split("\n\n---\n")[0]
                exp = set(q["bases"])
                rows.append({"id": q["id"], "cat": q.get("cat"), "lang": q.get("lang"), "cond": cond, "rep": rep, "bases": list(calls),
                             "attendues": sorted(exp), "premiere_juste": bool(calls) and calls[0] in exp,
                             "atteinte": bool(exp & set(calls)), "recherches": len(calls), "abstention": abstains(body),
                             "secondes": round(time.time() - t0, 1)})
                log(q["id"], cond, calls, rows[-1]["atteinte"])
    os.environ.pop("FYGO_CHAT_P2_WIDE", None)
    summ = {}
    for cond in ("origine", "elargi"):
        r = [x for x in rows if x["cond"] == cond]
        ans = [x for x in r if x["attendues"]]
        none = [x for x in r if not x["attendues"]]
        summ[cond] = {"questions_a_reponse": len(ans), "premiere_base_juste": sum(x["premiere_juste"] for x in ans),
                      "base_attendue_atteinte": sum(x["atteinte"] for x in ans), "aucune_recherche": sum(not x["bases"] for x in ans),
                      "recherches_moyenne": round(sum(x["recherches"] for x in r) / max(1, len(r)), 2),
                      "sans_reponse": len(none), "sans_reponse_abstention": sum(x["abstention"] for x in none),
                      "par_langue": {lg: sum(x["atteinte"] for x in ans if x["lang"] == lg) for lg in ("fr", "en")},
                      "ambigues_atteintes": sum(x["atteinte"] for x in ans if x["cat"] == "ambigue")}
    pairs = {}
    for x in rows:
        pairs.setdefault((x["id"], x["rep"]), {})[x["cond"]] = x["atteinte"]
    b = sum(1 for v in pairs.values() if v.get("elargi") and not v.get("origine"))
    c = sum(1 for v in pairs.values() if v.get("origine") and not v.get("elargi"))
    return {"jeu": which, "repetitions": reps, "resume": summ, "paires_atteinte": {"elargi_seul": b, "origine_seul": c}, "detail": rows}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1] if len(sys.argv) > 1 else "dev", int(sys.argv[2]) if len(sys.argv) > 2 else 1),
                     ensure_ascii=False, indent=1))
