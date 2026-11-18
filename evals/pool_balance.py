#!/usr/bin/env python3
"""Occupation des pools de candidats en choix automatique : part de chaque base dans les N candidats lexicaux et
sémantiques, et présence du document attendu. Sert à vérifier l'hypothèse « fygo-docs (seule base française) évince
les autres bases ». Aucun reclassement, aucune modification de fygo/.
Usage : python3 evals/pool_balance.py [--jeu v1|v2] > var/reports/pool-balance-….json"""
import collections, hashlib, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.system import System  # noqa: E402

def main():
    jeu = sys.argv[sys.argv.index("--jeu") + 1] if "--jeu" in sys.argv else "v2"
    path = ROOT / "evals" / f"rag_retrieval_{jeu}.json"
    qs = json.loads(path.read_text())["questions"]
    kb = System().knowledge
    names = kb.auto_names()
    size = {b: kb.store.rows("SELECT COUNT(*) AS n FROM kb_chunks WHERE kb=?", (b,))[0]["n"] for b in names}
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "jeu": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:12],
           "extraits_par_base": size, "pools": {}}
    for n in (24, 40, 60, 80):
        share = {m: collections.Counter() for m in ("lexical", "semantic")}
        target_in = {m: 0 for m in ("lexical", "semantic", "union")}
        by_origin = collections.defaultdict(lambda: collections.Counter())
        for q in qs:
            r = kb.search(q["q"], None, k=2 * n, pool=n, rerank=False)
            got = {"lexical": set(), "semantic": set()}
            for h in r["hits"]:
                for m in h["found_by"]:
                    share[m][h["kb"]] += 1
                    if h["name"] == q["doc"]:
                        got[m].add(1)
            for m in ("lexical", "semantic"):
                target_in[m] += bool(got[m])
            target_in["union"] += bool(got["lexical"] or got["semantic"])
            o = q.get("base_origine") or q["bases"][0]
            by_origin[o]["n"] += 1
            by_origin[o]["cible_dans_pool"] += bool(got["lexical"] or got["semantic"])
            by_origin[o]["fygo_docs_sem"] += sum(1 for h in r["hits"] if "semantic" in h["found_by"] and h["kb"] == "fygo-docs")
        tot = {m: sum(c.values()) or 1 for m, c in share.items()}
        out["pools"][n] = {"part_par_base": {m: {b: round(c[b] / tot[m], 3) for b in names} for m, c in share.items()},
                           "cible_dans_pool": {m: round(v / len(qs), 3) for m, v in target_in.items()},
                           "par_base_origine": {o: {"n": c["n"], "cible_dans_pool": round(c["cible_dans_pool"] / c["n"], 3),
                                                    "fygo_docs_moyen_pool_sem": round(c["fygo_docs_sem"] / c["n"], 1)} for o, c in sorted(by_origin.items())}}
        p = out["pools"][n]
        print(f"pool {n}: cible dans pool {p['cible_dans_pool']} ; part fygo-docs lex {p['part_par_base']['lexical']['fygo-docs']} sem {p['part_par_base']['semantic']['fygo-docs']}", file=sys.stderr, flush=True)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
