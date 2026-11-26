"""Banc du choix automatique des bases (lot B de la V0.8) : sans `@base`, la base qui contient le document attendu est-elle choisie ?

Pour les questions de `evals/rag_demo.json`, recherche réelle (hybride + reclassement) sur toutes les bases du rôle `chat`,
puis pertinence par base = meilleur score de reclassement de ses extraits. Mesures : base attendue en tête, base attendue
retenue par la règle de `chat.adapter.choose_bases`, nombre de bases retenues, extraits du bon document parmi les 6 transmis
(avant : toutes les bases mélangées ; après : bases retenues seulement). → var/autobase-eval.json
Usage (hors bac à sable, services lancés) : python3 -m chat.eval_autobase
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import sys
import time
from pathlib import Path

from chat.adapter import K, choose_bases
from fygo.system import System

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    s = System()
    allowed = s.guardian.kb_allowed("chat")
    qs = json.loads((ROOT / "evals" / "rag_demo.json").read_text())
    rows = []
    for q in qs:
        expected = sorted({r["kb"] for r in s.store.rows("SELECT kb FROM kb_docs WHERE name=?", (q["doc"],))}) if q["doc"] else []
        t0 = time.time()
        hits = s.knowledge.search(q["q"], allowed, k=2 * K)["hits"]
        ms = round((time.time() - t0) * 1000)
        chosen, scores = choose_bases(hits, allowed)
        before = hits[:K]
        after = [h for h in hits if h["kb"] in chosen][:K]
        top = max(scores, key=scores.get) if scores else None
        rows.append({"q": q["q"][:90], "doc": q["doc"], "expected": expected, "scores": scores, "top": top, "chosen": chosen,
                     "top_ok": top in expected if expected else None, "chosen_ok": bool(set(chosen) & set(expected)) if expected else None,
                     "doc_hits_before": sum(h["name"] == q["doc"] for h in before), "doc_hits_after": sum(h["name"] == q["doc"] for h in after),
                     "foreign_before": sum(h["kb"] not in expected for h in before) if expected else None,
                     "foreign_after": sum(h["kb"] not in expected for h in after) if expected else None, "search_ms": ms})
        print(json.dumps({k: rows[-1][k] for k in ("doc", "expected", "scores", "chosen", "doc_hits_before", "doc_hits_after")}, ensure_ascii=False), flush=True)
    doc = [r for r in rows if r["expected"]]
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "questions": len(rows), "with_doc": len(doc),
           "top_ok": sum(r["top_ok"] for r in doc), "chosen_ok": sum(r["chosen_ok"] for r in doc),
           "bases_chosen_mean": round(sum(len(r["chosen"]) for r in rows) / len(rows), 2),
           "doc_hits_before": sum(r["doc_hits_before"] for r in doc), "doc_hits_after": sum(r["doc_hits_after"] for r in doc),
           "foreign_before": sum(r["foreign_before"] for r in doc), "foreign_after": sum(r["foreign_after"] for r in doc),
           "no_doc_questions": [{"q": r["q"], "chosen": r["chosen"], "scores": r["scores"]} for r in rows if not r["expected"]], "rows": rows}
    (ROOT / "var" / "autobase-eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
