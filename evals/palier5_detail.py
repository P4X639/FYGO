#!/usr/bin/env python3
"""Détail question par question d'une série du palier 5 (lecture seule, au-dessus de evals/v012_score.py).

Complète resume.json, sans changer la notation : pour chaque configuration et chaque passage, verdict de chaque question
(juste, fausse, vide, abstention, renvoi invalide), puis agrégats par catégorie (fausses prémisses corrigées, ambiguës,
sans réponse), citations exactes (tous les renvois cités existent), réponses sans fondement, latences.

Définitions (V0.19, fixées avant la lecture des résultats du jeu 7) :
  citation exacte     tous les renvois de la réponse désignent un extrait réel (contrôle `valid` de fiab2_score) ;
  sans fondement      réponse donnée (ni vide, ni abstention) sur une question documentaire (repondre / corriger) sans
                      aucun renvoi justificatif (aucun extrait cité ne contient la clé), ou absence inventée.
Usage : python3 evals/palier5_detail.py JEU REPERTOIRE_RAPPORTS > detail.json
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "evals"))
import fiab2_score as F  # noqa: E402
import v012_score as V  # noqa: E402


def verdict(j: dict) -> str:
    if j["ok"]:
        return "juste"
    if j["vide"]:
        return "vide"
    if j["abst"]:
        return "abstention"
    if j["renvoi_invalide"]:
        return "renvoi-invalide"
    if j["hallucination_absence"]:
        return "absence-inventee"
    return "fausse"


def p95(v):
    v = sorted(v)
    return v[min(len(v) - 1, round(0.95 * (len(v) - 1)))] if v else None


def main(jeu: str, rep: str):
    st = F.RO(F.base_evaluee())
    S = V.load_set(jeu)
    out = {"jeu": jeu, "configurations": {}, "questions": {}}
    for cfg in ("prod", "rc", "rc2", "rc3", "rc4", "rc5"):
        runs = sorted(Path(rep).glob(f"{cfg}-?.json"))
        agg = {"passages": [r.stem for r in runs]}
        per = []
        for r in runs:
            d = json.load(open(r))
            rows = {q: x.get("assistant_exp") or x.get("assistant") for q, x in d["resultats"].items()}
            js = {q: V.judge_plus(st, x, S[q]) for q, x in rows.items() if x and q in S}
            for q, j in js.items():
                x = rows[q]
                out["questions"].setdefault(q, {"cat": S[q]["cat"], "attendu": S[q]["attendu"]})
                out["questions"][q].setdefault(cfg, []).append(
                    {"v": verdict(j), "ncites": j["ncites"], "citations_exactes": j["valid"], "justificatif": j["justificatif"],
                     "s": round(x.get("total_s") or 0, 1), "texte": (x.get("texte") or "")[:400]})
            doc = [q for q in js if S[q]["attendu"] in ("repondre", "corriger")]
            cit = [q for q in js if js[q]["ncites"]]
            per.append({
                "justes": sum(j["ok"] for j in js.values()),
                "fausses": sum(j["fausse"] for j in js.values()),
                "vides": sum(j["vide"] for j in js.values()),
                "abstentions": sum(j["abst"] and not j["vide"] for j in js.values()),
                "refus_injustifies": sum(j["refus_injustifie"] for j in js.values()),
                "renvoi_invalide": sum(j["renvoi_invalide"] for j in js.values()),
                "absences_inventees": sum(j["hallucination_absence"] for j in js.values()),
                "reponses_avec_citations": len(cit),
                "citations_exactes": sum(js[q]["valid"] for q in cit),
                "renvois_justificatifs": sum(bool(js[q]["justificatif"]) for q in doc),
                "sans_fondement": sum((not js[q]["vide"]) and not js[q]["abst"] and not js[q]["justificatif"] for q in doc)
                + sum(j["hallucination_absence"] for j in js.values()),
                **{f"justes_{c}": sum(js[q]["ok"] for q in js if S[q]["cat"] == c) for c in sorted({s["cat"] for s in S.values()})},
                "lat": [x.get("total_s") or 0 for x in rows.values() if x],
            })
        lat = [v for p in per for v in p.pop("lat")]
        agg["par_passage"] = per
        agg["moyenne"] = {k: round(statistics.mean(p[k] for p in per), 2) for k in per[0]} if per else {}
        agg["latence_mediane_s"] = round(statistics.median(lat), 1) if lat else None
        agg["latence_p95_s"] = round(p95(lat), 1) if lat else None
        out["configurations"][cfg] = agg
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
