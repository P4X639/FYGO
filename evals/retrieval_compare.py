#!/usr/bin/env python3
"""Compare des stratégies de récupération sur le jeu figé evals/rag_retrieval_v1.json, sans rien modifier en production.

Usage : python3 evals/retrieval_compare.py [--jeu v1|v2] [stratégie …] > var/reports/retrieval-AAAA-MM-JJ.json
        (sans argument : toutes les stratégies ; tableau lisible sur la sortie d'erreur)

Deux scénarios par stratégie :
- « auto » : aucune base désignée (choix automatique, comme le chat « toutes les bases ») ;
- « base » : les bases qui contiennent le document attendu (comme `@base` dans le chat).
Mesures par scénario : Recall@1/3/6/10 (document attendu parmi les k premiers), MRR@10, extrait porteur de la réponse
dans les 6 premiers (extrait du document attendu contenant tous les faits attendus), latence médiane et p95, et
détail des temps. Mémoire : GPU (sysfs) et pic de RSS du processus. Deux passages : les rangs doivent être identiques
(reproductibilité) ; sinon la stratégie est signalée.
"""
import hashlib
import json
import resource
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.compute import _vram_used  # noqa: E402
from fygo.system import System  # noqa: E402

SET = Path(__file__).parent / "rag_retrieval_v1.json"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.intel.bench import mcnemar  # noqa: E402
STRATEGIES = {
    "production": {"mode": "hybrid", "rerank": True},                                   # pool 40, reclassement des 24 premiers
    "lexical": {"mode": "lexical", "rerank": False},
    "semantique": {"mode": "semantic", "rerank": False},
    "hybride-sans-rerank": {"mode": "hybrid", "rerank": False},
    "hybride-sem2": {"mode": "hybrid", "rerank": True, "weights": {"semantic": 2.0}},
    "rerank-12": {"mode": "hybrid", "rerank": True, "rerank_pool": 12},
    "rerank-40": {"mode": "hybrid", "rerank": True, "rerank_pool": 40},
    "pool80-rerank40": {"mode": "hybrid", "rerank": True, "pool": 80, "rerank_pool": 40},
}
flat = lambda x: x.lower().replace(" ", " ").replace(" ", " ").replace("‑", "-")
has = lambda text, keys: all(any(alt.lower() in flat(text) for alt in k.split("|")) for k in keys)
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def run(kb, qs, params, scenario):
    rows = []
    for q in qs:
        kbs = None if scenario == "auto" else q["bases"]
        t0 = time.time()
        r = kb.search(q["q"], kbs, k=10, **params)
        ms = (time.time() - t0) * 1000
        names = [h["name"] for h in r["hits"]]
        rank = names.index(q["doc"]) + 1 if q["doc"] in names else 0
        carrier = any(h["name"] == q["doc"] and has(h["text"], q["keys"]) for h in r["hits"][:6])
        rows.append({"id": q["id"], "rang": rank, "porteur@6": carrier, "ms": round(ms, 1),
                     "bases_retenues": sorted({h["kb"] for h in r["hits"][:6]}),
                     "liste": [f"{h['kb']}/{h['name']}#{h['n']}" for h in r["hits"]], "temps": r["timings"]})
    return rows


def summarize(rows):
    n = len(rows)
    rec = lambda k: round(sum(0 < r["rang"] <= k for r in rows) / n, 3)
    ms = sorted(r["ms"] for r in rows)
    return {"n": n, "recall@1": rec(1), "recall@3": rec(3), "recall@6": rec(6), "recall@10": rec(10),
            "mrr@10": round(sum(1 / r["rang"] for r in rows if r["rang"]) / n, 3),
            "porteur@6": round(sum(r["porteur@6"] for r in rows) / n, 3),
            "ms_mediane": round(statistics.median(ms), 1), "ms_p95": round(ms[int(round(0.95 * (n - 1)))], 1),
            "echecs@6": [r["id"] for r in rows if not 0 < r["rang"] <= 6]}


def main():
    global SET
    args = sys.argv[1:]
    if args[:1] == ["--jeu"]:
        SET = Path(__file__).parent / f"rag_retrieval_{args[1]}.json"
        args = args[2:]
    s = System()
    kb = s.knowledge
    data = json.loads(SET.read_text())
    qs = data["questions"]
    names = args or list(STRATEGIES)
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "jeu": SET.name, "sha256": hashlib.sha256(SET.read_bytes()).hexdigest()[:12],
           "bases": {b["name"]: {"docs": b["docs"], "extraits": b["chunks"]} for b in kb.list()},
           "exclues_du_choix_auto": s.cfg.get("knowledge.auto_exclude", []), "strategies": {}}
    kb.search("préchauffage", None, k=3)                       # modèles d'embedding et de reclassement chargés, non compté
    for name in names:
        params = STRATEGIES[name]
        gpu0 = _vram_used()
        res = {}
        for scenario in ("auto", "base"):
            a = run(kb, qs, params, scenario)
            b = run(kb, qs, params, scenario)                  # second passage : reproductibilité des rangs
            same = sum(x["liste"] == y["liste"] for x, y in zip(a, b))
            res[scenario] = {**summarize(a), "rangs_identiques_2_passages": f"{same}/{len(a)}", "detail": a}
            auto_ids = {q["id"] for q in qs if q.get("autonome", True)}
            if len(auto_ids) < len(qs):                        # jeu v2 : questions autonomes (annotées avant mesure)
                res[scenario]["autonomes"] = {k: v for k, v in summarize([r for r in a if r["id"] in auto_ids]).items() if k != "echecs@6"}
            log(f"{name:20} {scenario:4} " + " ".join(f"{k}={v}" for k, v in res[scenario].items() if k not in ("detail", "echecs@6")) +
                f" échecs@6={res[scenario]['echecs@6']}")
        res["gpu_gio"] = round(max(gpu0, _vram_used()) / 2**30, 2)
        res["params"] = params
        out["strategies"][name] = res
    out["rss_pic_mio"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    # comparaison appariée à la production, question par question (test exact de McNemar), globale et par base
    ref = out["strategies"].get("production")
    if ref:
        group = {q["id"]: q.get("base_origine") or q["bases"][0] for q in qs}
        for name, res in out["strategies"].items():
            res["contre_production"] = {}
            for sc in ("auto", "base"):
                a = {r["id"]: r["rang"] for r in ref[sc]["detail"]}
                b = {r["id"]: r["rang"] for r in res[sc]["detail"]}
                cmp = {}
                for k in (1, 6):
                    ok = lambda rk: 0 < rk <= k
                    auto_ids = {q["id"] for q in qs if q.get("autonome", True)}
                    for g in ["tout", "autonomes", *sorted(set(group.values()))]:
                        ids = [i for i in a if g == "tout" or (g == "autonomes" and i in auto_ids) or group[i] == g]
                        won = sum(ok(b[i]) and not ok(a[i]) for i in ids)
                        lost = sum(ok(a[i]) and not ok(b[i]) for i in ids)
                        cmp[f"recall@{k}/{g}"] = {"n": len(ids), "prod": sum(ok(a[i]) for i in ids), "strat": sum(ok(b[i]) for i in ids),
                                                  "gagnees": won, "perdues": lost, "p": round(mcnemar(won, lost), 3)}
                res["contre_production"][sc] = cmp
            log(f"{name:20} vs production (auto) : " + " ; ".join(f"{k} {v['prod']}→{v['strat']} p={v['p']}"
                                                          for k, v in res["contre_production"]["auto"].items() if k.endswith("/tout")))
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
