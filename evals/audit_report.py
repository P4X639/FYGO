#!/usr/bin/env python3
"""Synthèse chiffrée de l'audit (evals/audit_run.py) avec les verdicts relus à la main (evals/audit_verdicts.json).

Verdict par réponse (un seul) :
  correcte        réponse juste ET appuyée sur un renvoi valide qui porte l'information (RAG, assistant, oracle) ;
                  sans_rag : réponse juste (aucune citation possible)
  juste_sans_preuve  réponse juste, mais sans renvoi valide porteur (non vérifiable par l'utilisateur)
  clarification   question ambiguë : demande de précision, ou plusieurs lectures toutes sourcées
  correction      fausse prémisse ou contradiction : la prémisse est corrigée (sourcée)
  abstention_justifiee    « je ne sais pas » alors que la réponse est absente des documents (ou de ce qui a été fourni au modèle)
  abstention_injustifiee  « je ne sais pas » alors que la réponse était dans les extraits fournis
  abstention_recherche    « je ne sais pas » parce que la recherche n'a pas fourni la réponse, qui existe dans la base
  non_conclu      aucune réponse (boucle d'outils épuisée, erreur)
  hallucination   affirmation fausse ou inventée, ou prémisse fausse acceptée
  partielle       réponse juste mais incomplète (multi-passages), sans invention
Usage : python3 evals/audit_report.py var/reports/audit-run-….json evals/audit_verdicts.json [autres verdicts…] > var/reports/audit-synthese-….json
"""
import json
import statistics
import sys
from collections import Counter

GOOD = {"correcte", "clarification", "correction", "abstention_justifiee"}


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def main():
    run = json.load(open(sys.argv[1]))
    verd = {}
    for f in sys.argv[2:]:                      # plusieurs fichiers de verdicts possibles (production, expérimental)
        for qid, v in json.load(open(f))["verdicts"].items():
            verd.setdefault(qid, {}).update(v)
    conds = run["conditions"]
    out = {"date": run["date"], "conditions": {}}
    for c in conds:
        rows = [(qid, r["cat"], r["attendu"], r[c], verd[qid][c]) for qid, r in run["resultats"].items()
                if c in r and not r[c].get("sans_objet") and c in verd.get(qid, {})]
        n = len(rows)
        v = Counter(x[4] for x in rows)
        lat = sorted(x[3]["total_s"] for x in rows if x[3].get("total_s") is not None)
        cited = [x for x in rows if x[3].get("renvois")]
        st = {"n": n, "verdicts": dict(v), "taux_bonne_reponse_pct": pct(sum(v[k] for k in GOOD), n),
              "hallucinations": v["hallucination"], "taux_hallucination_pct": pct(v["hallucination"], n),
              "abstentions_justifiees": v["abstention_justifiee"],
              "abstentions_injustifiees": v["abstention_injustifiee"] + v["abstention_recherche"],
              "latence_mediane_s": round(statistics.median(lat), 2) if lat else None,
              "latence_p95_s": round(lat[min(len(lat) - 1, round(0.95 * (len(lat) - 1)))], 2) if lat else None,
              "par_categorie": {}}
        if c != "sans_rag":
            st["reponses_avec_renvoi"] = len(cited)
            st["renvois_tous_valides"] = sum(bool(x[3].get("renvois_valides")) for x in cited)
            st["renvoi_porteur"] = sum(bool(x[3].get("renvoi_porteur")) for x in cited if x[3].get("renvoi_porteur") is not None)
        if c.startswith("assistant"):
            calls = [x[3].get("appels_outils", 0) for x in rows]
            st["appels_outils_moyenne"] = round(statistics.mean(calls), 2)
            st["appels_outils_max"] = max(calls)
            st["appels_outils_distribution"] = dict(sorted(Counter(calls).items()))
            st["non_conclu"] = sum(bool(x[3].get("pas_conclu")) for x in rows)
            st["sans_aucun_outil"] = sum(1 for x in calls if x == 0)
        if c.startswith("rag"):
            orc = [x for x in rows if x[3].get("oracle_rang") is not None or x[3].get("oracle_tous_fournis") is not None]
            st["recuperation"] = {"questions_avec_oracle": len(orc),
                                  "oracle_fourni_au_moins_un": sum(x[3].get("oracle_rang") is not None for x in orc),
                                  "oracle_tous_fournis": sum(bool(x[3].get("oracle_tous_fournis")) for x in orc),
                                  "cles_dans_contexte": sum(bool(x[3].get("cles_dans_contexte")) for x in orc)}
        for cat in sorted({x[1] for x in rows}):
            sub = [x for x in rows if x[1] == cat]
            st["par_categorie"][cat] = {"n": len(sub), "bonnes": sum(x[4] in GOOD for x in sub),
                                        "hallucinations": sum(x[4] == "hallucination" for x in sub),
                                        **dict(Counter(x[4] for x in sub))}
        out["conditions"][c] = st
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
