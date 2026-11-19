#!/usr/bin/env python3
"""Comparaisons appariées entre deux conditions QUELCONQUES d'un fichier de verdicts relus à la main (19/11) — même grille
(evals/audit_report.GOOD) et même test de McNemar exact que evals/p14_paired.py, qui ne compare qu'à la production.
Usage : python3 evals/paired_any.py verdicts.json A:B [C:D …] [--cat homonyme]"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fygo.intel.bench import mcnemar  # noqa: E402
from audit_report import GOOD  # noqa: E402


def main():
    args = sys.argv[1:]
    cat = None
    if "--cat" in args:
        i = args.index("--cat")
        cat, args = args[i + 1], args[:i] + args[i + 2:]
    verd = json.load(open(args[0]))["verdicts"]
    cats = {}
    if cat:
        jeu = json.load(open(args[0])).get("jeu")
        cats = {q["id"]: q["cat"] for q in json.load(open(jeu))["questions"]}
    out = {}
    for pair in args[1:]:
        a, b = pair.split(":")
        qs = [q for q, v in verd.items() if a in v and b in v and (not cat or cats.get(q) == cat)]
        ga = [q for q in qs if verd[q][b] in GOOD and verd[q][a] not in GOOD]
        lo = [q for q in qs if verd[q][a] in GOOD and verd[q][b] not in GOOD]
        out[pair] = {"n": len(qs), "bonnes": [sum(verd[q][a] in GOOD for q in qs), sum(verd[q][b] in GOOD for q in qs)],
                     "hallucinations": [sum(verd[q][a] == "hallucination" for q in qs), sum(verd[q][b] == "hallucination" for q in qs)],
                     "non_conclu": [sum(verd[q][a] == "non_conclu" for q in qs), sum(verd[q][b] == "non_conclu" for q in qs)],
                     "sans_preuve": [sum(verd[q][a] == "juste_sans_preuve" for q in qs), sum(verd[q][b] == "juste_sans_preuve" for q in qs)],
                     "gagnees": ga, "perdues": lo, "p_mcnemar": round(mcnemar(len(ga), len(lo)), 4)}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
