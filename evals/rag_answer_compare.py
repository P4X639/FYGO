#!/usr/bin/env python3
"""Validation de bout en bout d'une stratégie de récupération contre la production : réponse générée, renvois, document
cité, abstention, latence. Rien n'est modifié : la stratégie est passée en paramètre à `knowledge.answer`.

Usage : python3 evals/rag_answer_compare.py [--rep N] STRATÉGIE… > var/reports/rag-answers-AAAA-MM-JJ.json
Stratégies : production (hybride + reclassement), semantique (sans reclassement), hybride-sans-rerank.
Questions : evals/rag_demo.json (choix automatique des bases, comme le chat ; celles sans document attendent une
abstention) et evals/fygo_docs.json (base fygo-docs). Même modèle, température 0, ordre des stratégies alterné à chaque
répétition. Comparaison appariée à la production : test exact de McNemar (p < 0,05) sur « réponse correcte et renvois
valides » ; latences : médianes et p95.
"""
import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.system import System  # noqa: E402
from fygo.intel.bench import mcnemar  # noqa: E402

STRATEGIES = {"production": {"mode": "hybrid", "rerank": True}, "semantique": {"mode": "semantic", "rerank": False},
              "hybride-sans-rerank": {"mode": "hybrid", "rerank": False}}
SETS = (("rag_demo.json", None), ("fygo_docs.json", "fygo-docs"))
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def one(kb, q, base, params, model):
    t0 = time.time()
    a = kb.answer(q["q"], [base] if base else None, model=model, actor="eval", **params)
    ms = (time.time() - t0) * 1000
    if not q.get("doc"):
        ok = bool(re.search(r"ne permettent pas de répondre", a["answer"], re.I)) and not a["cited"]
        return {"ok": ok, "abstention": True, "ms": ms, "recherche_ms": a["timings"].get("total_ms")}
    good = all(re.search(k, a["answer"], re.I) for k in q["keys"])
    valid = bool(a["cited"]) and not a["invalid_citations"]
    cited = any(q["doc"] in (s["cite"] or "") for s in a["sources"])
    found = any(q["doc"] in (h.get("name") or "") for h in a.get("hits", []))
    return {"ok": good and valid, "reponse": good, "renvois_valides": valid, "document_cite": cited, "retrouve": found,
            "ms": ms, "recherche_ms": a["timings"].get("total_ms")}


def main():
    args = sys.argv[1:]
    rep = 1
    if args[:1] == ["--rep"]:
        rep, args = int(args[1]), args[2:]
    names = args or ["production", "semantique"]
    if "production" not in names:
        names = ["production", *names]
    s = System()
    kb = s.knowledge
    model = "gpt-oss-20b"                                       # modèle fixé (celui du banc), pour que seule la récupération varie
    qs = [(f"{f.split('.')[0]}-{i + 1:02d}", q, base) for f, base in SETS for i, q in enumerate(json.loads((ROOT / "evals" / f).read_text()))]
    res = {n: {} for n in names}
    for r in range(rep):
        order = names if r % 2 == 0 else names[::-1]
        for qid, q, base in qs:
            for n in order:
                try:
                    x = one(kb, q, base, STRATEGIES[n], model)
                except Exception as e:                          # une erreur compte comme un échec, jamais comme un succès
                    x = {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:80]}", "ms": None, "recherche_ms": None}
                res[n].setdefault(qid, []).append(x)
            log(f"{r + 1}/{rep} {qid} " + " ".join(f"{n}={'ok' if res[n][qid][-1]['ok'] else 'KO'}" for n in names))
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "modele": model, "repetitions": rep, "questions": len(qs), "strategies": {}}
    for n in names:
        rows = [x for v in res[n].values() for x in v]
        lat = sorted(x["ms"] for x in rows if x["ms"])
        rl = sorted(x["recherche_ms"] for x in rows if x.get("recherche_ms"))
        maj = {qid: sum(x["ok"] for x in v) * 2 > len(v) for qid, v in res[n].items()}      # majorité sur les répétitions
        st = {"correctes": f"{sum(maj.values())}/{len(maj)}",
              "document_cite": f"{sum(x.get('document_cite', False) for x in rows)}/{sum('document_cite' in x for x in rows)}",
              "abstentions_ok": f"{sum(x['ok'] for x in rows if x.get('abstention'))}/{sum(bool(x.get('abstention')) for x in rows)}",
              "erreurs": sum("erreur" in x for x in rows),
              "ms_mediane": round(statistics.median(lat)) if lat else None, "ms_p95": round(lat[int(0.95 * (len(lat) - 1))]) if lat else None,
              "recherche_ms_mediane": round(statistics.median(rl)) if rl else None}
        if n != "production":
            ref = {qid: sum(x["ok"] for x in v) * 2 > len(v) for qid, v in res["production"].items()}
            won = sorted(q for q in maj if maj[q] and not ref[q])
            lost = sorted(q for q in maj if ref[q] and not maj[q])
            st["contre_production"] = {"gagnees": won, "perdues": lost, "p": round(mcnemar(len(won), len(lost)), 3)}
        out["strategies"][n] = {**st, "detail": res[n]}
        log(n, json.dumps({k: v for k, v in st.items()}, ensure_ascii=False))
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
