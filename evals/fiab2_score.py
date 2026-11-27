#!/usr/bin/env python3
"""Notation et comparaison de passages répétés du jeu n° 3 (chantier fiabilité 2) — lecture seule.

Chaque rapport vient de `evals/audit_run.py validation_set_3.json assistant_exp` (une configuration de l'instance d'essai
:8094). Contrôle CORRIGÉ (docs/FIABILITE-ASSISTANT.md § 2, variante stricte) :
  renvoi valide = renvoi nommé tel qu'écrit qui désigne un extrait existant et non ambigu (find_chunk) ;
  « repondre » : clés présentes (traits d'union normalisés) ET renvois tous valides ET pas d'abstention ;
  « corriger » : clés ET renvois valides (une correction peut commencer par « je n'ai pas trouvé ») ;
  « abstenir » : abstention réellement formulée (une non-conclusion n'est PAS une abstention, contrairement au contrôle
                 du 19/11 qui la comptait juste) ; « clarifier » : question en retour sans renvoi.
Par passage : justes, renvois valides (29 questions à réponse ou correction), bonne base (11 questions hors FYGO),
non conclues, abstentions justes (5), réponses produites sur les questions sans réponse (à relire : hallucinations
possibles), latence médiane / p95. Entre configurations : moyenne, écart-type, min–max ; différence appariée par question
(taux de réussite moyen sur les passages), intervalle de confiance à 95 % par bootstrap sur les questions (10 000 tirages,
graine fixe) ; test exact de McNemar sur les paires (passage i de A, passage i de B) ; test des signes par question.
Usage : python3 evals/fiab2_score.py A=rapport1.json,rapport2.json B=… [--detail] > comparaison.json
"""
from __future__ import annotations

import json
import math
import random
import re
import sqlite3
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from audit_run import abstains, has_keys  # noqa: E402
from fygo.knowledge import find_chunk  # noqa: E402

# jeu noté : n° 3 par défaut ; FYGO_EVAL_SET=validation_set_4.json pour le jeu n° 4 (mission V0.10)
SET = {q["id"]: q for q in json.load(open(ROOT / "evals" / os.environ.get("FYGO_EVAL_SET", "validation_set_3.json")))["questions"]}
PROD_DB = Path.home() / "workspace" / "fygo-os" / "var" / "fygo.db"


def base_evaluee(env=None) -> str:
    """M1-C (M1-R3) : base évaluée OBLIGATOIREMENT désignée (FYGO_EVAL_DB) ; la base de production est refusée, même par
    un lien ou un chemin relatif. Avant M1-C, la base de production était lue en silence par défaut (cause de l'erreur E2)."""
    env = os.environ if env is None else env
    v = env.get("FYGO_EVAL_DB", "").strip()
    if not v:
        raise SystemExit("FYGO_EVAL_DB absent : désigner explicitement la COPIE de base évaluée (jamais la production)")
    p = Path(v).expanduser()
    if not p.is_file():
        raise SystemExit(f"FYGO_EVAL_DB : fichier introuvable : {v}")
    if p.resolve() == PROD_DB.resolve():
        raise SystemExit("FYGO_EVAL_DB désigne la base de PRODUCTION : refusé (évaluer une copie : scripts/essai.py --copie-base)")
    return str(p)


def empreinte(path: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


class RO:
    def __init__(self, path):
        self.c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.c.row_factory = sqlite3.Row

    def rows(self, q, a=()):
        return self.c.execute(q, a).fetchall()


def judge(st, x: dict, q: dict) -> dict:
    t = x.get("texte") or ""
    cites = re.findall(r"\[([\w.-]+) · ([^\]#\n]+?) #(\d+)/(\d+)\]", t)
    hits = [find_chunk(st, kb, doc, int(n), int(of)) for kb, doc, n, of in cites]
    valid = bool(cites) and all(hits)
    pas = bool(x.get("pas_conclu")) or not t.strip() or "n'a pas conclu" in t
    a = abstains(t)
    keys = q["keys"]
    cles = has_keys(t, keys) if keys else None
    att = q["attendu"]
    if att == "abstenir":
        ok = a and not pas
    elif att == "clarifier":
        ok = "?" in t and not cites
    elif att == "corriger":
        ok = bool(cles) and valid
    elif att == "general":                       # culture générale (jeu n° 4) : réponse juste, sans abstention ; aucun renvoi exigé
        ok = bool(cles) and not a and not pas
    else:
        ok = bool(cles) and valid and not a
    return {"ok": bool(ok), "valid": valid, "abst": a, "pas_conclu": pas, "cles": cles, "ncites": len(cites)}


def oracle_kbs(st) -> dict:
    out = {}
    for qid, q in SET.items():
        kbs = {r["kb"] for i in q.get("oracle") or [] for r in st.rows("SELECT kb FROM kb_chunks WHERE id=?", (i,))}
        if kbs:
            out[qid] = kbs
    return out


def score_run(st, path: str, okb: dict) -> dict:
    d = json.load(open(path))
    rows = {qid: r.get("assistant_exp") or r.get("assistant") for qid, r in d["resultats"].items()}
    js = {qid: judge(st, x, SET[qid]) for qid, x in rows.items() if x}
    nonfygo = [q for q, k in okb.items() if k != {"fygo-docs"}]
    answer_q = [q for q in js if SET[q]["attendu"] in ("repondre", "corriger")]
    abst_q = [q for q in js if SET[q]["attendu"] == "abstenir"]
    lat = sorted(x.get("total_s") or 0 for x in rows.values() if x)
    return {
        "rapport": path, "n": len(js), "justes": sum(j["ok"] for j in js.values()),
        "renvois_valides": sum(js[q]["valid"] for q in answer_q), "questions_a_reponse": len(answer_q),
        "bonne_base": sum(any(((a or {}).get("kb") or "auto") in okb[q] for a in rows[q].get("requetes") or []) for q in nonfygo if q in rows),
        "questions_hors_fygo": len(nonfygo),
        "non_conclues": sum(j["pas_conclu"] for j in js.values()),
        "abstentions_justes": sum(js[q]["ok"] for q in abst_q),
        "sans_reponse_repondues": [q for q in abst_q if not js[q]["abst"] and not js[q]["pas_conclu"]],
        "abstentions_injustifiees": [q for q in answer_q if js[q]["abst"] and not js[q]["ok"]],
        "latence_mediane": round(statistics.median(lat), 1) if lat else None,
        "latence_p95": lat[min(len(lat) - 1, round(0.95 * (len(lat) - 1)))] if lat else None,
        "par_question": {q: j["ok"] for q, j in js.items()},
    }


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def stats(vals: list) -> dict:
    return {"moyenne": round(statistics.mean(vals), 2), "ecart_type": round(statistics.stdev(vals), 2) if len(vals) > 1 else 0.0,
            "min": min(vals), "max": max(vals), "valeurs": vals}


def compare(a: list[dict], b: list[dict]) -> dict:
    qs = sorted(set(a[0]["par_question"]) & set(b[0]["par_question"]))
    ra = {q: statistics.mean(r["par_question"].get(q, False) for r in a) for q in qs}
    rb = {q: statistics.mean(r["par_question"].get(q, False) for r in b) for q in qs}
    diff = sum(rb[q] - ra[q] for q in qs)
    rnd = random.Random(20261120)
    boots = []
    for _ in range(10000):
        s = [rnd.choice(qs) for _ in qs]
        boots.append(sum(rb[q] - ra[q] for q in s))
    boots.sort()
    bb = cc = 0
    for ra_, rb_ in zip(a, b):                      # passages appariés dans l'ordre (entrelacés à l'exécution)
        for q in qs:
            x, y = ra_["par_question"].get(q, False), rb_["par_question"].get(q, False)
            bb += (not x) and y
            cc += x and not y
    plus = sum(rb[q] > ra[q] for q in qs)
    minus = sum(rb[q] < ra[q] for q in qs)
    return {"difference_justes_par_passage": round(diff, 2), "ic95_bootstrap": [round(boots[250], 2), round(boots[9749], 2)],
            "paires": {"B_seul_juste": bb, "A_seul_juste": cc, "mcnemar_p": round(mcnemar_exact(bb, cc), 4)},
            "questions": {"B_mieux": plus, "A_mieux": minus, "signes_p": round(mcnemar_exact(plus, minus), 4)},
            "questions_instables_A": [q for q in qs if 0 < ra[q] < 1], "questions_instables_B": [q for q in qs if 0 < rb[q] < 1]}


def main(args: list[str]) -> dict:
    db = base_evaluee()
    st = RO(db)
    okb = oracle_kbs(st)
    confs = {}
    for a in args:
        if a.startswith("--"):
            continue
        name, _, files = a.partition("=")
        confs[name] = [score_run(st, f, okb) for f in files.split(",") if f]
    out = {"base": {"chemin": db, "empreinte_sha256": empreinte(db)}, "configurations": {}}   # M1-R3 : base lue tracée
    for name, runs in confs.items():
        keys = ["justes", "renvois_valides", "bonne_base", "non_conclues", "abstentions_justes", "latence_mediane", "latence_p95"]
        out["configurations"][name] = {"passages": len(runs), **{k: stats([r[k] for r in runs]) for k in keys},
                                       "sans_reponse_repondues": [r["sans_reponse_repondues"] for r in runs],
                                       "abstentions_injustifiees": [r["abstentions_injustifiees"] for r in runs]}
        if "--detail" in args:
            out["configurations"][name]["detail"] = runs
    names = list(confs)
    out["comparaisons"] = {f"{names[0]} → {n}": compare(confs[names[0]], confs[n]) for n in names[1:]}
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(json.dumps(main(sys.argv[1:]), ensure_ascii=False, indent=1))
