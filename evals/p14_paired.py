#!/usr/bin/env python3
"""Comparaison appariée production / expérimental sur verdicts relus à la main (grille de evals/audit_report.py, inchangée).

Paires : assistant ↔ assistant_exp, rag ↔ rag_exp. Pour chaque question commune : bonne réponse (GOOD), hallucination,
abstention injustifiée (abstention_injustifiee + abstention_recherche), réponse sans preuve (juste_sans_preuve).
Test de McNemar exact (fygo.intel.bench.mcnemar) sur les paires discordantes ; liste des questions gagnées et perdues.
Usage : python3 evals/p14_paired.py --runs a.json [b.json…] --verdicts v.json [w.json…]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fygo.intel.bench import mcnemar  # noqa: E402
from audit_report import GOOD  # noqa: E402

METRICS = {"bonne": lambda v: v in GOOD, "hallucination": lambda v: v == "hallucination",
           "abstention_injustifiee": lambda v: v in ("abstention_injustifiee", "abstention_recherche"),
           "juste_sans_preuve": lambda v: v == "juste_sans_preuve", "non_conclu": lambda v: v == "non_conclu"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--verdicts", nargs="+", required=True)
    a = ap.parse_args()
    verd, cats = {}, {}
    for f in a.verdicts:
        for qid, v in json.load(open(f))["verdicts"].items():
            verd.setdefault(qid, {}).update(v)
    for f in a.runs:
        for qid, r in json.load(open(f))["resultats"].items():
            cats[qid] = r.get("cat")
    out = {}
    for base in ("assistant", "rag"):
        qs = sorted(q for q, v in verd.items() if base in v and base + "_exp" in v)
        if not qs:
            continue
        res = {"n": len(qs)}
        for m, f in METRICS.items():
            before = [q for q in qs if f(verd[q][base])]
            after = [q for q in qs if f(verd[q][base + "_exp"])]
            gained = [q for q in qs if f(verd[q][base + "_exp"]) and not f(verd[q][base])]
            lost = [q for q in qs if f(verd[q][base]) and not f(verd[q][base + "_exp"])]
            res[m] = {"avant": len(before), "apres": len(after), "devient_vrai": gained, "devient_faux": lost,
                      "p_mcnemar": round(mcnemar(len(gained), len(lost)), 4)}
        res["par_categorie"] = {}
        for c in sorted({cats.get(q) for q in qs}):
            sub = [q for q in qs if cats.get(q) == c]
            res["par_categorie"][c] = {"n": len(sub), "bonnes_avant": sum(verd[q][base] in GOOD for q in sub),
                                       "bonnes_apres": sum(verd[q][base + "_exp"] in GOOD for q in sub)}
        out[base] = res
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
