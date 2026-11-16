#!/usr/bin/env python3
"""Évalue le RAG sur les bases de démonstration : recherche (quatre modes) et réponses avec / sans RAG.

Usage : python3 evals/rag_eval.py [modèle] > var/rag-eval.json   (le tableau lisible part sur la sortie d'erreur)
Mesures : document attendu parmi les k premiers (hit@1, hit@5, MRR) ; réponses contenant tous les faits attendus ;
fidélité (le document attendu figure parmi les sources citées) ; abstention sur les questions sans réponse dans le corpus ; latences.
"""
import json, re, statistics, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.system import System

MODEL = sys.argv[1] if len(sys.argv) > 1 else "gpt-oss-20b"
s = System()
kb = s.knowledge
Q = json.loads((Path(__file__).parent / "rag_demo.json").read_text())
ABSTAIN = re.compile(r"ne permettent pas de répondre|je ne sais pas|n'ai pas (?:d'|cette )information|pas en mesure|aucune information|ne dispose pas|inconnu|n'existe pas|fictif|pas connaissance", re.I)
flat = lambda x: x.lower().replace("\u202f", " ").replace("\u00a0", " ").replace("\u2011", "-")    # espaces fines et tirets insécables des modèles
has = lambda text, keys: all(any(alt.lower() in flat(text) for alt in k.split("|")) for k in keys)
log = lambda *a: print(*a, file=sys.stderr, flush=True)

retrieval = {}
for label, mode, rr in (("lexical", "lexical", False), ("semantique", "semantic", False), ("hybride", "hybrid", False), ("hybride+rerank", "hybrid", True)):
    ranks, ms = [], []
    for q in Q:
        if not q["doc"]:
            continue
        r = kb.search(q["q"], None, k=5, mode=mode, rerank=rr)
        names = [h["name"] for h in r["hits"]]
        ranks.append(names.index(q["doc"]) + 1 if q["doc"] in names else 0)
        ms.append(r["timings"]["total_ms"])
    n = len(ranks)
    retrieval[label] = {"hit@1": round(sum(x == 1 for x in ranks) / n, 3), "hit@5": round(sum(x > 0 for x in ranks) / n, 3),
                        "mrr": round(sum(1 / x for x in ranks if x) / n, 3), "ms_median": round(statistics.median(ms), 1), "n": n}
    log(f"{label:15} {retrieval[label]}")

rows = []
for q in Q:
    t = time.time()
    plain = s.brain.chat("extraction", [{"role": "system", "content": "Réponds en français, de façon concise. Si tu ne connais pas la réponse avec certitude, écris exactement : « Je ne sais pas. »"},
                                        {"role": "user", "content": q["q"]}], model=MODEL, actor="eval", max_tokens=1200)
    t_plain = time.time() - t
    t = time.time()
    rag = kb.answer(q["q"], None, k=5, model=MODEL)
    t_rag = time.time() - t
    p_text = plain.get("content") or ""
    row = {"q": q["q"], "doc": q["doc"], "sans_rag_ok": has(p_text, q["keys"]) if q["doc"] else bool(ABSTAIN.search(p_text)),
           "rag_ok": has(rag["answer"], q["keys"]) if q["doc"] else bool(ABSTAIN.search(rag["answer"])),
           "rag_fidele": (q["doc"] in [h["name"] for i, h in enumerate(rag["hits"], 1) if i in rag["cited"]]) if q["doc"] else None,
           "rag_citations_invalides": len(rag["invalid_citations"]), "s_sans_rag": round(t_plain, 1), "s_rag": round(t_rag, 1),
           "sans_rag": p_text[:300], "rag": rag["answer"][:400]}
    rows.append(row)
    log(("OK " if row["rag_ok"] else "KO ") + ("ok " if row["sans_rag_ok"] else "ko ") + q["q"][:70])
ans, non = [r for r in rows if r["doc"]], [r for r in rows if not r["doc"]]
summary = {"model": MODEL, "questions": len(rows), "avec_reponse": len(ans), "sans_reponse_dans_le_corpus": len(non),
           "exact_sans_rag": sum(r["sans_rag_ok"] for r in ans), "exact_rag": sum(r["rag_ok"] for r in ans),
           "fidelite_rag": sum(bool(r["rag_fidele"]) for r in ans), "citations_invalides": sum(r["rag_citations_invalides"] for r in rows),
           "abstention_sans_rag": sum(r["sans_rag_ok"] for r in non), "abstention_rag": sum(r["rag_ok"] for r in non),
           "s_median_sans_rag": statistics.median(r["s_sans_rag"] for r in rows), "s_median_rag": statistics.median(r["s_rag"] for r in rows)}
log(summary)
json.dump({"date": time.strftime("%Y-%m-%d %H:%M"), "bases": kb.list(), "retrieval": retrieval, "summary": summary, "rows": rows}, sys.stdout, ensure_ascii=False, indent=1)
