#!/usr/bin/env python3
"""Bêta 1 — analyse des 4 bras (lecture seule). Notation figée : evals/fiab2_score.py (judge, score_run, compare) sur la
copie gelée du jeu 14 (FYGO_EVAL_DB). Décomposition des latences : journal d'évènements de l'essai beta1, fenêtre de
chaque question [début, début + total]. Usage : FYGO_EVAL_SET=validation_set_14.json FYGO_EVAL_DB=… python3 analyse.py
"""
import ast
import json
import os
import sqlite3
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path.home() / "experiments" / "essais" / "beta1" / "src"
sys.path.insert(0, str(SRC)); sys.path.insert(0, str(SRC / "evals"))
import fiab2_score as F  # noqa: E402

EV = sqlite3.connect(f"file:{Path.home()}/experiments/essais/beta1/var/fygo.db?mode=ro", uri=True)
BRAS = ["rapide-froid", "rapide-chaud", "approfondi-froid", "approfondi-chaud"]
J1 = {"justesse_min": 0.90, "vides_max": 0, "absences_inventees_max": 0, "refus_injustifies_max": 2, "mediane_max": 12, "p95_max": 30}


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, round(p * (len(v) - 1)))] if v else None


def evenements(t0, t1):
    out = []
    for ts, kind, data in EV.execute("SELECT ts, kind, data FROM events WHERE ts >= ? AND ts <= ? ORDER BY id", (t0, t1)):
        out.append((ts, kind, json.loads(data)))
    return out


def decomposer(r):
    t0 = r["debut_epoch"]; tot = r.get("total_s") or 0
    ev = evenements(t0, t0 + tot + 1.5)
    llm = [d for _, k, d in ev if k == "llm"]
    ca = [d for _, k, d in ev if k == "chat_assistant"]
    dl = [d for _, k, d in ev if k == "chat_deadline"]
    tools = [(ts, d) for ts, k, d in ev if k == "tool"]
    gen = sum((ast.literal_eval(d["usage"]) if isinstance(d.get("usage"), str) else (d.get("usage") or {})).get("completion_tokens", 0) / (d.get("tps") or 1e9) for d in llm)
    prem = llm[0]["seconds"] if llm else None
    prem_gen = None
    if llm:
        u = llm[0]["usage"]; u = ast.literal_eval(u) if isinstance(u, str) else (u or {})
        prem_gen = u.get("completion_tokens", 0) / (llm[0].get("tps") or 1e9)
    charge = None
    ech = r.get("routeur_echantillons") or []
    deb = {}
    for e in ech:
        for m, s in (e.get("etats") or {}).items():
            if s == "loading" and m not in deb:
                deb[m] = e["t"]
            if s == "loaded" and m in deb and f"{m}_s" not in deb:
                deb[f"{m}_s"] = round(e["t"] - deb[m], 2)
    if ech:
        charge = {k[:-2]: v for k, v in deb.items() if k.endswith("_s")}
    return {"total": tot, "assistant_s": ca[0]["seconds"] if ca else None,
            "avant_boucle_s": round(tot - ca[0]["seconds"], 2) if ca else None,
            "appels": len(llm), "modele_s": round(sum(d["seconds"] for d in llm), 2), "generation_s": round(gen, 2),
            "invite_et_attente_s": round(sum(d["seconds"] for d in llm) - gen, 2),
            "premier_appel_s": prem, "premier_appel_generation_s": round(prem_gen, 2) if prem_gen is not None else None,
            "recherches": sum(1 for _, d in tools if d.get("tool") == "kb_search"), "outils": len(tools),
            "coupures": [d.get("step") for d in dl], "conclusion": ca[0].get("conclusion") if ca else None,
            "invite_max": max(((ast.literal_eval(d["usage"]) if isinstance(d.get("usage"), str) else d.get("usage") or {}).get("prompt_tokens", 0) for d in llm), default=0),
            "chargement": charge}


def main():
    st = F.RO(F.base_evaluee())
    okb = F.oracle_kbs(st)
    res, scores, dec = {}, {}, {}
    for b in BRAS:
        p = HERE / "res" / f"{b}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text())
        s = F.score_run(st, str(p), okb)
        rows = {q: x["assistant_exp"] for q, x in d["resultats"].items()}
        js = {q: F.judge(st, x, F.SET[q]) for q, x in rows.items()}
        dq = {q: decomposer(x) for q, x in rows.items()}
        lat = [x.get("total_s") or 0 for x in rows.values()]
        ids = list(rows)
        vides = [q for q, x in rows.items() if not (x.get("texte") or "").strip()]
        rep = [q for q in rows if F.SET[q]["attendu"] in ("repondre", "corriger")]
        porteur = [q for q in rep if rows[q].get("renvoi_porteur")]
        s.update({
            "vides": vides, "erreurs": [q for q, x in rows.items() if x.get("erreur")],
            "latence_mediane": round(statistics.median(lat), 1), "latence_p95": pct(lat, 0.95), "latence_max": max(lat),
            "premiere_question_s": rows[ids[0]].get("total_s"), "premiere_question": dq[ids[0]],
            "latence_mediane_hors_1re": round(statistics.median(lat[1:]), 1), "latence_p95_hors_1re": pct(lat[1:], 0.95),
            "renvois_par_reponse": round(statistics.mean(js[q]["ncites"] for q in rep), 2),
            "renvois_porteurs": len(porteur), "renvois_tous_fournis": sum(bool(rows[q].get("renvois_valides")) for q in rep),
            "recherches_moy": round(statistics.mean(x["recherches"] for x in dq.values()), 2),
            "sans_recherche": sum(1 for x in dq.values() if x["recherches"] == 0),
            "coupures_chat_deadline": sum(len(x["coupures"]) for x in dq.values()),
            "questions_coupees": [q for q, x in dq.items() if x["coupures"]],
            "premier_appel_mediane_s": statistics.median(x["premier_appel_s"] for x in dq.values() if x["premier_appel_s"]),
            "avant_boucle_mediane_s": statistics.median(x["avant_boucle_s"] for x in dq.values() if x["avant_boucle_s"] is not None),
            "generation_part": round(sum(x["generation_s"] for x in dq.values()) / max(1e-9, sum(x["total"] for x in dq.values())), 3),
            "par_categorie": {c: f"{sum(js[q]['ok'] for q in rows if F.SET[q]['cat'] == c)}/{sum(1 for q in rows if F.SET[q]['cat'] == c)}"
                              for c in sorted({F.SET[q]['cat'] for q in rows})},
        })
        n = s["n"]
        s["J1"] = {"justesse": s["justes"] / n >= J1["justesse_min"], "vides": len(vides) <= J1["vides_max"],
                   "absences_inventees": len(s["sans_reponse_repondues"]) <= J1["absences_inventees_max"],
                   "refus_injustifies": len(s["abstentions_injustifiees"]) <= J1["refus_injustifies_max"],
                   "mediane": s["latence_mediane"] <= J1["mediane_max"], "p95": s["latence_p95"] <= J1["p95_max"]}
        res[b], scores[b], dec[b] = s, s, dq
    comp = {}
    for a, b in [("rapide-froid", "rapide-chaud"), ("approfondi-froid", "approfondi-chaud"),
                 ("rapide-chaud", "approfondi-chaud"), ("rapide-froid", "approfondi-froid")]:
        if a in scores and b in scores:
            comp[f"{b} − {a}"] = F.compare([scores[a]], [scores[b]])
    if all(b in scores for b in BRAS):                       # deux passages par mode (froid + chaud) : moyenne appariée
        comp["approfondi (2 passages) − rapide (2 passages)"] = F.compare([scores["rapide-froid"], scores["rapide-chaud"]],
                                                                          [scores["approfondi-froid"], scores["approfondi-chaud"]])
    json.dump({"scores": res, "comparaisons": comp, "decomposition": dec}, sys.stdout, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
