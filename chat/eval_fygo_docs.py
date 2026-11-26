"""Banc « FYGO s'explique lui-même » : questions d'administration (evals/fygo_docs.json) + témoins hors FYGO.

Modes : assistant sans documentation fournie d'office (FYGO_ASSISTANT_DOCS=0), assistant avec, FYGO RAG (choix automatique
des bases). Par question : éléments de commande attendus présents, renvoi vers fygo-docs présent, document attendu cité.
Par l'adaptateur dans le processus (vrais modèles, vraies bases ; pas Open WebUI). → var/fygo-docs-eval.json
Usage (hors bac à sable, services lancés) : python3 -m chat.eval_fygo_docs
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import os
import re
import sys
import time
from pathlib import Path

from chat.adapter import Adapter
from fygo.system import System

ROOT = Path(__file__).resolve().parent.parent
QS = json.loads((ROOT / "evals" / "fygo_docs.json").read_text())
CONTROLS = [{"q": "@python-docs À quoi sert functools.lru_cache et comment vider son cache ?", "keys": ["cache_clear"], "cite": "python-docs"},
            {"q": "Cherche dans la base python-docs comment vider le cache de functools.lru_cache.", "keys": ["cache_clear"], "cite": "python-docs"}]


def score(text: str, q: dict, base: str = "fygo-docs") -> dict:
    low = text.lower()
    keys = all(any(k.lower() in low for k in key.split("|")) for key in q["keys"])
    cite = f"{base} ·" in text
    doc = q.get("doc") is None or q["doc"] in text
    return {"cles": keys, "renvoi": cite, "document": doc, "ok": keys and cite and doc}


def main() -> int:
    s = System()
    a = Adapter(s, "http://127.0.0.1:8091")
    rows = []
    for mode in ("assistant_sans_doc", "assistant_avec_doc", "rag_auto"):
        os.environ["FYGO_ASSISTANT_DOCS"] = "0" if mode == "assistant_sans_doc" else "1"
        for q in QS + ([c | {"doc": None} for c in CONTROLS] if mode != "assistant_sans_doc" else []):
            body = {"model": "fygo-assistant" if mode.startswith("assistant") else "fygo-rag", "messages": [{"role": "user", "content": q["q"]}]}
            t0 = time.time()
            out = (a.assistant_chat(body) if mode.startswith("assistant") else a.rag_chat(body))["choices"][0]["message"]["content"]
            sc = score(out, q, q.get("cite", "fygo-docs"))
            rows.append({"mode": mode, "q": q["q"], "temoin": "cite" in q, "s": round(time.time() - t0, 1), **sc,
                         "invente": "sans outil ni document consulté" in out, "reponse": out[-1200:]})
            print(f"{mode:20} {'OK' if sc['ok'] else 'KO'} {rows[-1]['s']:5}s {q['q'][:70]}", flush=True)
    summary = {}
    for mode in ("assistant_sans_doc", "assistant_avec_doc", "rag_auto"):
        r = [x for x in rows if x["mode"] == mode and not x["temoin"]]
        c = [x for x in rows if x["mode"] == mode and x["temoin"]]
        summary[mode] = {"questions": len(r), "ok": sum(x["ok"] for x in r), "cles": sum(x["cles"] for x in r), "renvoi": sum(x["renvoi"] for x in r),
                         "sans_document": sum(x["invente"] for x in r), "temoins_ok": f"{sum(x['ok'] for x in c)}/{len(c)}",
                         "s_median": sorted(x["s"] for x in r)[len(r) // 2]}
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "voie": "adaptateur dans le processus (sans Open WebUI)", "summary": summary, "rows": rows}
    (ROOT / "var" / "fygo-docs-eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
