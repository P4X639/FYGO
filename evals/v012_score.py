#!/usr/bin/env python3
"""Notation V0.12 (validation du palier 5) — lecture seule, au-dessus de `fiab2_score.judge` (contrôle strict inchangé).

Ajouts par rapport à fiab2_score :
  - réponse FAUSSE (réponse donnée, ni juste, ni abstention, ni non conclue), VIDE (non conclue), REFUS INJUSTIFIÉ
    (abstention sur une question qui a une réponse) ;
  - renvoi JUSTIFICATIF : au moins un extrait cité CONTIENT la première clé attendue (pas seulement « existe ») ;
  - comparaison CUMULÉE sur plusieurs jeux : les questions de tous les jeux sont réunies (identifiant préfixé par le jeu),
    différence appariée, IC 95 % par bootstrap sur les questions, McNemar exact sur les paires de passages.
Usage : python3 evals/v012_score.py CONFIG=jeu:rapport,rapport;jeu:rapport … [CONFIG=…] > comparaison.json
  ex. prod=validation_set_6.json:r/s6-prod-a.json,r/s6-prod-b.json  rc=validation_set_6.json:r/s6-rc-a.json,…
"""
from __future__ import annotations

import json
import os
import random
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "evals"))
import fiab2_score as F  # noqa: E402
from audit_run import has_keys  # noqa: E402

CITE = re.compile(r"\[([\w.-]+) · ([^\]#\n]+?) #(\d+)/(\d+)\]")


def load_set(name: str) -> dict:
    return {q["id"]: q for q in json.load(open(ROOT / "evals" / name))["questions"]}


def chunk_text(st, kb, doc, n, of) -> str:
    c = F.find_chunk(st, kb, doc, int(n), int(of))
    return (c or {}).get("text") or ""


def judge_plus(st, x: dict, q: dict) -> dict:
    j = F.judge(st, x, q)
    t = x.get("texte") or ""
    att = q["attendu"]
    j["vide"] = j["pas_conclu"]
    j["refus_injustifie"] = att in ("repondre", "corriger") and j["abst"] and not j["ok"]
    j["renvoi_invalide"] = (not j["ok"]) and bool(j["cles"]) and not j["valid"] and att in ("repondre", "corriger")   # contenu juste, renvoi faux
    j["fausse"] = (not j["ok"]) and not j["vide"] and not j["abst"] and not j["renvoi_invalide"] and att in ("repondre", "corriger", "general")
    j["hallucination_absence"] = att == "abstenir" and not j["abst"] and not j["vide"]
    j["justificatif"] = None
    if att in ("repondre", "corriger") and q["keys"]:
        texts = [chunk_text(st, *c) for c in CITE.findall(t)]
        j["justificatif"] = any(has_keys(tx, q["keys"][:1]) for tx in texts if tx)
    return j


def score(st, set_name: str, path: str) -> dict:
    S = load_set(set_name)
    d = json.load(open(path))
    rows = {qid: r.get("assistant_exp") or r.get("assistant") for qid, r in d["resultats"].items()}
    js = {qid: judge_plus(st, x, S[qid]) for qid, x in rows.items() if x and qid in S}
    lat = sorted(x.get("total_s") or 0 for x in rows.values() if x)
    ans = [q for q in js if S[q]["attendu"] in ("repondre", "corriger") and S[q]["keys"]]
    return {"rapport": path, "jeu": set_name, "n": len(js), "justes": sum(j["ok"] for j in js.values()),
            "fausses": sum(j["fausse"] for j in js.values()), "juste_renvoi_invalide": sum(j["renvoi_invalide"] for j in js.values()), "vides": sum(j["vide"] for j in js.values()),
            "refus_injustifies": sum(j["refus_injustifie"] for j in js.values()),
            "absences_inventees": sum(j["hallucination_absence"] for j in js.values()),
            "renvois_valides": sum(js[q]["valid"] for q in ans), "renvois_justificatifs": sum(bool(js[q]["justificatif"]) for q in ans),
            "questions_a_renvoi": len(ans), "lat": lat,
            "par_question": {f"{set_name}:{q}": j["ok"] for q, j in js.items()}}


def mean(v):
    return round(statistics.mean(v), 2) if v else None


def summary(runs_by_set: dict) -> dict:
    out = {}
    for s, runs in runs_by_set.items():
        keys = ["justes", "fausses", "juste_renvoi_invalide", "vides", "refus_injustifies", "absences_inventees", "renvois_valides", "renvois_justificatifs"]
        lat = sorted(x for r in runs for x in r["lat"])
        out[s] = {"passages": len(runs), "n": runs[0]["n"], **{k: mean([r[k] for r in runs]) for k in keys},
                  "justes_par_passage": [r["justes"] for r in runs], "questions_a_renvoi": runs[0]["questions_a_renvoi"],
                  "latence_mediane_s": round(statistics.median(lat), 1) if lat else None,
                  "latence_p95_s": lat[min(len(lat) - 1, round(0.95 * (len(lat) - 1)))] if lat else None}
    return out


def pooled(runs_by_set: dict) -> dict:
    """Taux de réussite moyen par question (sur les passages), toutes les questions de tous les jeux."""
    rates = {}
    for s, runs in runs_by_set.items():
        for q in runs[0]["par_question"]:
            rates[q] = statistics.mean(r["par_question"].get(q, False) for r in runs)
    return rates


def compare(A: dict, B: dict) -> dict:
    ra, rb = pooled(A), pooled(B)
    qs = sorted(set(ra) & set(rb))
    diff = sum(rb[q] - ra[q] for q in qs)
    rnd = random.Random(20261122)
    boots = sorted(sum(rb[q] - ra[q] for q in (rnd.choice(qs) for _ in qs)) for _ in range(10000))
    bb = cc = 0
    for s in set(A) & set(B):
        for x, y in zip(A[s], B[s]):
            for q in x["par_question"]:
                a_, b_ = x["par_question"][q], y["par_question"].get(q, False)
                bb += (not a_) and b_
                cc += a_ and not b_
    plus, minus = sum(rb[q] > ra[q] for q in qs), sum(rb[q] < ra[q] for q in qs)
    return {"questions": len(qs), "difference_justes": round(diff, 2), "difference_pct": round(100 * diff / len(qs), 1),
            "ic95": [round(boots[250], 2), round(boots[9749], 2)],
            "paires": {"B_seul_juste": bb, "A_seul_juste": cc, "mcnemar_p": round(F.mcnemar_exact(bb, cc), 5)},
            "questions_B_mieux": plus, "questions_A_mieux": minus,
            "questions_detail": {"B_mieux": [q for q in qs if rb[q] > ra[q]], "A_mieux": [q for q in qs if rb[q] < ra[q]]}}


def main(argv: list[str]):
    st = F.RO(F.base_evaluee())
    configs = {}
    for arg in argv:
        name, spec = arg.split("=", 1)
        by_set = {}
        for part in spec.split(";"):
            s, files = part.split(":", 1)
            by_set[s] = [score(st, s, f) for f in files.split(",") if f and os.path.exists(f)]
        configs[name] = {s: r for s, r in by_set.items() if r}
    out = {"configurations": {n: summary(c) for n, c in configs.items()}, "comparaisons": {}}
    names = list(configs)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            common = set(configs[a]) & set(configs[b])
            A = {s: configs[a][s][:min(len(configs[a][s]), len(configs[b][s]))] for s in common}
            B = {s: configs[b][s][:min(len(configs[a][s]), len(configs[b][s]))] for s in common}
            if A:
                out["comparaisons"][f"{a} → {b}"] = compare(A, B)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
