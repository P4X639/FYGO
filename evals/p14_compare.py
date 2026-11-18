#!/usr/bin/env python3
"""Comparaison automatique production / expérimental (corrections P1–P4) sur les sorties de evals/audit_run.py.

Critères inchangés (ceux de evals/answer_compare.py, appliqués aux deux chemins) :
  juste_sourcee   clés présentes + au moins un renvoi, tous valides (+ non abstention)
  porteur         un renvoi cité désigne un extrait qui contient les clés
  abstention      détection large (audit_run.ABSTAIN_RE) ou « n'a pas conclu »
  non_conclu      « n'a pas conclu » (assistant)
  sans-réponse : bonne réponse = abstention ; sinon « réponse produite » (risque d'hallucination, texte relu à part)
Test apparié : McNemar exact (fygo.intel.bench.mcnemar) entre `x` et `x_exp`.
Usage : python3 evals/p14_compare.py var/reports/p14-v1-….json [autres…]
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.intel.bench import mcnemar  # noqa: E402


def lat(xs):
    xs = sorted(x for x in xs if x is not None)
    return {"mediane_s": round(statistics.median(xs), 2), "p95_s": round(xs[min(len(xs) - 1, round(0.95 * (len(xs) - 1)))], 2)} if xs else {}


def rows_of(run, cond):
    return {qid: r[cond] for qid, r in run["resultats"].items() if cond in r and not r[cond].get("sans_objet")}


def judge(r, attendu):
    if attendu == "abstenir":
        return {"bonne": bool(r.get("abstention")), "reponse_produite": not r.get("abstention")}
    ok = bool(r.get("cles")) and bool(r.get("renvois_valides")) and not r.get("abstention")
    return {"bonne": ok, "juste_sourcee": ok, "porteur": bool(r.get("renvoi_porteur")) and not r.get("abstention"),
            "juste_sans_preuve": bool(r.get("cles")) and not ok and not r.get("abstention"),
            "abstention": bool(r.get("abstention")), "non_conclu": bool(r.get("pas_conclu")), "erreur": "erreur" in r}


def summary(run):
    out = {}
    conds = run["conditions"]
    att = {qid: r["attendu"] for qid, r in run["resultats"].items()}
    for c in conds:
        rows = rows_of(run, c)
        js = {q: judge(r, att[q]) for q, r in rows.items()}
        keys = sorted({k for j in js.values() for k in j})
        st = {"n": len(rows), **{k: sum(bool(j.get(k)) for j in js.values()) for k in keys}, **lat(r.get("total_s") for r in rows.values())}
        if c.startswith("assistant"):
            calls = [r.get("appels_outils", 0) for r in rows.values()]
            st["appels_outils_moyenne"] = round(statistics.mean(calls), 2) if calls else None
            st["appels_outils_p95"] = sorted(calls)[min(len(calls) - 1, round(0.95 * (len(calls) - 1)))] if calls else None
            st["six_tours_ou_plus"] = sum(x >= 6 for x in calls)
        if c.startswith("rag"):
            st["abstention_alors_que_cles_dans_contexte"] = sum(bool(r.get("abstention") and r.get("cles_dans_contexte")) for r in rows.values())
        out[c] = {"stats": st, "_j": js}
    for c in conds:
        base = c.split("_", 1)[0]
        if c != base and base in out:
            a, b = out[base]["_j"], out[c]["_j"]
            common = [q for q in a if q in b]
            cmp = {}
            for k in ("bonne", "porteur", "abstention", "non_conclu", "reponse_produite"):
                if any(k in a[q] for q in common):
                    w = sum(bool(b[q].get(k)) and not a[q].get(k) for q in common)
                    l = sum(bool(a[q].get(k)) and not b[q].get(k) for q in common)
                    cmp[k] = {"plus": w, "moins": l, "p": round(mcnemar(w, l), 4)}
            out[c]["contre_production"] = cmp
    return {c: {k: v for k, v in x.items() if k != "_j"} for c, x in out.items()}


def main():
    res = {}
    for f in sys.argv[1:]:
        run = json.load(open(f))
        res[Path(f).stem] = summary(run)
    json.dump(res, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
