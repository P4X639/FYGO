#!/usr/bin/env python3
"""Passe les scénarios de evals/route_scenarios.json sur fygo/route.py (état du routeur et mémoire IMPOSÉS : simulés).
Aucune génération, aucun chargement. Sortie : JSON {scenario: {attendu, obtenu, ok, raisons}} + bilan."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.route import route  # noqa: E402
from fygo.system import System  # noqa: E402

L, U = {"etat": "loaded", "occupe": False}, {"etat": "unloaded", "occupe": None}
STATES = {
    "tous_charges": {"gpt-oss-20b": L, "qwen3.6-35b-a3b": L, "gpt-oss-120b": L, "embed": L, "rerank": L},
    "seul_20b": {"gpt-oss-20b": L, "qwen3.6-35b-a3b": U, "gpt-oss-120b": U, "embed": L, "rerank": L},
    "seul_qwen": {"gpt-oss-20b": U, "qwen3.6-35b-a3b": L, "gpt-oss-120b": U, "embed": L, "rerank": L},
    "20b_occupe": {"gpt-oss-20b": {"etat": "loaded", "occupe": True}, "qwen3.6-35b-a3b": L, "gpt-oss-120b": U, "embed": L, "rerank": L},
    "routeur_injoignable": {"_erreur": "routeur injoignable : URLError"},
}


def main():
    s = System()
    sc = json.load(open(Path(__file__).with_name("route_scenarios.json")))["scenarios"]
    out, ok = {}, 0
    for x in sc:
        res = {"gpu": {"vram_total_gib": 96.0, "vram_used_gib": 96.0 - x["libre"]}}
        r = route(s, x["demande"], model=x.get("manuel"), tokens=x.get("tokens"), state=STATES[x["etat"]], resources=res)
        good = r["modele"] == x["attendu"] and r["profil"] == x["attendu_profil"]
        for e in x.get("exclus", []):
            good &= any(c["modele"] == e and c.get("exclu") for c in r["candidats"])
        ok += good
        out[x["id"]] = {"ok": good, "attendu": [x["attendu_profil"], x["attendu"]], "obtenu": [r["profil"], r["modele"]],
                        "principe": x["principe"], "raisons": r["raisons"]}
    json.dump({"bilan": f"{ok}/{len(sc)}", "etat": "simulé (routeur et mémoire imposés ; qualités et latences réelles)", "scenarios": out},
              sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
