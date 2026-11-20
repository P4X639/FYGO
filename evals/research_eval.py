#!/usr/bin/env python3
"""Mesure de la recherche en plusieurs étapes (V0.11) au niveau RECHERCHE, sans modèle de génération.

Pour chaque question à oracle des jeux 4 et 5 : l'extrait attendu (même document, même numéro, quelle que soit la base)
est-il parmi les extraits rendus ? Référence = ce que fait kb_search sans base (choix automatique des bases, 5 extraits) ;
candidat = fygo.research.research (toutes les bases autorisées, volets, reformulation, budget 6, extraits ≥ seuil).
Questions sans réponse : statut rendu (une « preuve trouvée » y est un faux positif de la recherche).
Usage : FYGO_CONFIG=… python3 evals/research_eval.py > rapport.json
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.research import research  # noqa: E402
from fygo.system import System  # noqa: E402

s = System()
K = s.knowledge
allowed = K.names()
auto = K.auto_names(allowed) or allowed
key = {}
out = {"bases": allowed, "auto": auto, "questions": []}
for jeu in ("validation_set_4.json", "validation_set_5.json"):
    for q in json.load(open(ROOT / "evals" / jeu))["questions"]:
        if q["attendu"] not in ("repondre", "corriger", "abstenir"):
            continue
        want = set()
        for o in q["oracle"]:
            r = s.store.rows("SELECT d.name, c.n FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.id=?", (o,))
            if r:
                want.add((r[0]["name"], r[0]["n"]))
        t0 = time.time()
        base = K.search(q["q"], auto, k=5)["hits"]
        tb = time.time() - t0
        t0 = time.time()
        res = research(K, q["q"], allowed)
        tr = time.time() - t0
        got_b = {(h["name"], h["n"]) for h in base}
        got_r = {(h["name"], h["n"]) for sub in res["subs"] for h in sub["hits"]} if res["status"] != "aucune base" else set()
        out["questions"].append({"id": q["id"], "attendu": q["attendu"], "n_oracle": len(want),
                                 "base_found": len(want & got_b), "research_found": len(want & got_r),
                                 "base_top": max([h.get("rerank") or 0 for h in base] or [0]), "research_status": res["status"],
                                 "used": res["used"], "base_s": round(tb, 2), "research_s": round(tr, 2),
                                 "research_n": len(got_r)})
        print(q["id"], out["questions"][-1], file=sys.stderr)
json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
