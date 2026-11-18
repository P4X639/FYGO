#!/usr/bin/env python3
"""Diagnostic : réponses justes sans renvoi valide (4 cas relevés le 18/11 dans evals/bilingual_answers.py).

Regénère plusieurs fois les réponses de questions désignées, en production et avec l'option bilingue (cache temporaire),
et garde le texte brut quand les renvois manquent ou sont invalides, pour classer les formes rencontrées.
Usage : python3 evals/citations_diag.py CACHE_DIR [répétitions] > var/reports/citations-diag-….json
        python3 evals/citations_diag.py CACHE_DIR --tout > …   (v1 + v2, production, un passage : toutes les réponses
        sans renvoi valide, texte brut et forme)
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from fygo.system import System  # noqa: E402
from fygo.bilingual import Bilingual  # noqa: E402
from base_selection import has  # noqa: E402

CASES = [("v1", "fygo_docs-05"), ("v1", "fygo_docs-07"), ("v2", "python-docs-19"), ("v2", "fygo-docs-16")]


def classify(text):
    forms = []
    if re.search(r"\[\d{1,2}\]", text):
        forms.append("[n]")
    for name, pat in (("[n, m] / [n-m]", r"\[\d{1,2}\s*[,;–-]\s*\d{1,2}[^\]]*\]"), ("[n†…] ascii", r"\[\d{1,2}†[^\]]*\]"),
                      ("(n)", r"\(\d{1,2}\)"), ("[Extrait n]", r"\[(?:extrait|source|doc)\w*\s*\d{1,2}\]"), ("[^n]", r"\[\^\d{1,2}\]"),
                      ("【…】 restant", r"【[^】]*】"), ("nom de fichier cité", r"\b[\w-]+\.(?:md|txt|pdf)\b")):
        if re.search(pat, text, re.I):
            forms.append(name)
    return forms or ["aucun renvoi"]


def main():
    tmp = Path(sys.argv[1])
    s = System()
    kb = s.knowledge
    if sys.argv[2:3] == ["--tout"]:
        rows = []
        for j in ("v1", "v2"):
            for q in json.loads((ROOT / "evals" / f"rag_retrieval_{j}.json").read_text())["questions"]:
                a = kb.answer(q["q"], None, model="gpt-oss-20b", actor="eval")
                ok_cit = bool(a["cited"]) and not a["invalid_citations"]
                juste = has(a["answer"], q["keys"])
                if not ok_cit:
                    rows.append({"id": f"{j}/{q['id']}", "reponse_juste": juste, "cites": a["cited"], "invalides": a["invalid_citations"],
                                 "abstention": bool(re.search(r"ne permettent pas de répondre", a["answer"], re.I)),
                                 "formes": classify(a["answer"]), "texte": a["answer"][:1500]})
                print(j, q["id"], juste, ok_cit, file=sys.stderr, flush=True)
        json.dump({"date": time.strftime("%Y-%m-%d %H:%M"), "questions": 160, "sans_renvoi_valide": rows}, sys.stdout, ensure_ascii=False, indent=1)
        return
    rep = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    kb._bi = Bilingual(s.cfg, s.store, cache_path=tmp / f"diag-{time.time_ns()}.sqlite")
    sets = {j: {q["id"]: q for q in json.loads((ROOT / "evals" / f"rag_retrieval_{j}.json").read_text())["questions"]} for j in ("v1", "v2")}
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "repetitions": rep, "cas": {}}
    for j, qid in CASES:
        q = sets[j][qid]
        rows = []
        for i in range(rep):
            for mode in (False, True):
                a = kb.answer(q["q"], None, model="gpt-oss-20b", actor="eval", bilingual=mode)
                ok_cit = bool(a["cited"]) and not a["invalid_citations"]
                row = {"bilingue": mode, "reponse_juste": has(a["answer"], q["keys"]), "renvois_valides": ok_cit,
                       "cites": a["cited"], "invalides": a["invalid_citations"], "extraits": len(a["hits"])}
                if not ok_cit:
                    row["formes"] = classify(a["answer"])
                    row["texte"] = a["answer"][:1500]
                rows.append(row)
                print(j, qid, i, "bilingue" if mode else "production", row["reponse_juste"], ok_cit, row.get("formes", ""), file=sys.stderr, flush=True)
        out["cas"][f"{j}/{qid}"] = {"question": q["q"], "lignes": rows}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
