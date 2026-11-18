#!/usr/bin/env python3
"""Étalonnage du seuil de sens de chat/claims.py sur v1 (40 questions) — jamais sur l'audit ni la validation.

Réponses de production (evals/answer_variants.py, variante production). Pour chaque affirmation citée :
  positif : (affirmation, extrait qu'elle cite) quand la réponse est juste (clés présentes) et que l'extrait cité contient les clés ;
  négatif : (affirmation, un extrait du contexte d'un AUTRE document, non cité).
Le seuil retenu laisse passer ≥ 95 % des positifs ; on rapporte la part de négatifs qui passeraient quand même.
Usage : python3 evals/claims_calibrate.py > var/reports/claims-calibrage-….json
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from fygo.system import System  # noqa: E402
from chat import claims  # noqa: E402
from audit_run import has_keys  # noqa: E402
import answer_variants as AV  # noqa: E402


def main():
    s = System()
    kb = s.knowledge
    rnd = random.Random(7)
    pos, neg = [], []
    qs = json.loads((ROOT / "evals" / "rag_retrieval_v1.json").read_text())["questions"]
    for i, q in enumerate(qs):
        a = AV.answer(kb, q["q"], variant="production")
        hits = a["hits"]
        right = has_keys(a["answer"], q["keys"])
        for u in claims.units(a["answer"]):
            if not claims.factual(u) or not u["renvois_num"]:
                continue
            idx = [n for n in u["renvois_num"] if 1 <= n <= len(hits)]
            if not idx:
                continue
            text = claims.CITE_NUM.sub(" ", u["texte"]).strip()[:600]
            cited = [hits[n - 1] for n in idx]
            if right and any(h["name"] == q["doc"] and has_keys(h["text"], q["keys"]) for h in cited):
                sc = s.brain.rerank(text, [h["text"][:2000] for h in cited])
                pos.append({"q": q["id"], "aff": text[:200], "score": max(sc)})
            others = [h for h in hits if h["name"] not in {c["name"] for c in cited}]
            if others:
                o = rnd.choice(others)
                neg.append({"q": q["id"], "aff": text[:200], "score": s.brain.rerank(text, [o["text"][:2000]])[0]})
        print(f"{i + 1}/{len(qs)} positifs={len(pos)} négatifs={len(neg)}", file=sys.stderr, flush=True)
    ps = sorted(p["score"] for p in pos)
    out = {"positifs": len(pos), "negatifs": len(neg), "seuils": {}}
    for t in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
        out["seuils"][t] = {"positifs_retenus_pct": round(100 * sum(x >= t for x in ps) / len(ps), 1),
                            "negatifs_acceptes_pct": round(100 * sum(n["score"] >= t for n in neg) / len(neg), 1)}
    out["seuil_p95"] = ps[int(0.05 * (len(ps) - 1))] if ps else None
    out["detail"] = {"positifs": pos, "negatifs": neg}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
