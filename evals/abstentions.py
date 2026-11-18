#!/usr/bin/env python3
"""Classement des abstentions injustifiées et des réponses justes sans renvoi (passage complet du 18/11,
var/reports/citations-diag-tout-2026-11-18.json). Production non modifiée.

Pour chaque question, la recherche de production (déterministe) est rejouée et le contexte réellement donné au modèle
est examiné :
  A  document attendu absent des 6 extraits
  B  document présent, mais l'extrait porteur de la réponse absent (mal classé : rang 7 à 20 ; ou introuvable : découpage)
     ou coupé par le budget du contexte (9 000 caractères)
  C  extrait porteur dans le contexte : on rejoue la génération 3 fois avec la consigne de production puis 3 fois avec
     la consigne révisée (evals/answer_variants.py) :
       C1 la production s'abstient encore ≥ 2 fois sur 3 et la consigne révisée répond juste ≥ 2 fois → consigne de prudence
       C2 aucune des deux ne répond juste ≥ 2 fois → information disponible mais non exploitée
       C3 la production répond juste ≥ 2 fois sur 3 → abstention aléatoire (non reproduite)
  Q  question non autonome (ambiguë par construction, v2) : signalé en plus
Pour les réponses justes sans renvoi : 3 regénérations par consigne, part des réponses sans renvoi valide.
Usage : python3 evals/abstentions.py > var/reports/abstentions-….json
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from fygo.system import System  # noqa: E402
from base_selection import has  # noqa: E402
import answer_variants as AV  # noqa: E402

log = lambda *a: print(*a, file=sys.stderr, flush=True)
REP = 3


def main():
    diag = json.loads((ROOT / "var" / "reports" / "citations-diag-tout-2026-11-18.json").read_text())["sans_renvoi_valide"]
    diag += [{"id": i, "abstention": False, "reponse_juste": True, "invalides": [], "cites": [],
              "texte": "(cas du banc bilingue du 18/11 ; texte non conservé)"}
             for i in ("v1/fygo_docs-05", "v1/fygo_docs-07", "v2/python-docs-19", "v2/fygo-docs-16")]
    Q = {f"{j}/{q['id']}": q for j in ("v1", "v2") for q in json.loads((ROOT / "evals" / f"rag_retrieval_{j}.json").read_text())["questions"]}
    s = System()
    kb = s.knowledge
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "abstentions": [], "sans_renvoi": []}
    for row in diag:
        q = Q[row["id"]]
        r20 = kb.search(q["q"], None, k=20)["hits"]
        hits = r20[:6]
        ctx = kb.context(hits)
        in_ctx = [h for i, h in enumerate(hits, 1) if f"[{i}] {h['name']}" in ctx]
        names20 = [h["name"] for h in r20]
        porteur20 = [i + 1 for i, h in enumerate(r20) if h["name"] == q["doc"] and has(h["text"], q["keys"])]
        doc_in_doc = [c["text"] for c in s.store.rows(
            "SELECT c.text FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE d.name=?", (q["doc"],))]
        info = {"id": row["id"], "question": q["q"], "doc": q["doc"], "cles": q["keys"], "autonome": q.get("autonome", True),
                "rang_document": names20.index(q["doc"]) + 1 if q["doc"] in names20 else None,
                "rangs_porteurs_top20": porteur20,
                "extraits_porteurs_dans_la_base": sum(has(t, q["keys"]) for t in doc_in_doc),
                "extraits_dans_contexte": len(in_ctx),
                "porteur_dans_contexte": any(h["name"] == q["doc"] and has(h["text"], q["keys"]) for h in in_ctx),
                "cles_dans_un_autre_extrait": any(h["name"] != q["doc"] and has(h["text"], q["keys"]) for h in in_ctx)}
        if row["abstention"]:
            if q["doc"] not in [h["name"] for h in in_ctx]:
                info["cause"] = "A document absent des extraits"
            elif not info["porteur_dans_contexte"]:
                info["cause"] = ("B extrait porteur mal classé (rang " + ",".join(map(str, porteur20)) + ")" if porteur20 else
                                 "B extrait porteur introuvable (découpage ou clés)" if not info["extraits_porteurs_dans_la_base"] else
                                 "B extrait porteur hors top 20")
            else:
                runs = {}
                for v in ("production", "consigne"):
                    runs[v] = []
                    for _ in range(REP):
                        a = AV.answer(kb, q["q"], variant=v, hits=hits)
                        runs[v].append({"juste": has(a["answer"], q["keys"]) and bool(a["cited"]) and not a["invalid_citations"],
                                        "abstention": bool(AV.ABSTAIN_RE.search(a["answer"])), "texte": a["answer"][:600]})
                info["rejeu"] = runs
                p_ok = sum(x["juste"] for x in runs["production"])
                p_ab = sum(x["abstention"] for x in runs["production"])
                c_ok = sum(x["juste"] for x in runs["consigne"])
                info["cause"] = ("C3 abstention aléatoire (non reproduite)" if p_ok >= 2 else
                                 "C1 consigne de prudence trop restrictive" if p_ab >= 2 and c_ok >= 2 else
                                 "C2 information disponible mais non exploitée")
            out["abstentions"].append(info)
            log(row["id"], info["cause"], "Q" if not info["autonome"] else "")
        elif row["reponse_juste"] or row["invalides"]:
            runs = {}
            for v in ("production", "consigne", "production+relance"):
                runs[v] = []
                for _ in range(REP):
                    a = AV.answer(kb, q["q"], variant=v, hits=hits)
                    runs[v].append({"juste": has(a["answer"], q["keys"]), "renvois_valides": bool(a["cited"]) and not a["invalid_citations"],
                                    "relance": a["relance"]})
            info.update(texte_initial=row["texte"][:600], invalides_initiaux=row["invalides"], rejeu=runs)
            out["sans_renvoi"].append(info)
            log(row["id"], "sans renvoi", {v: sum(x["renvois_valides"] for x in r) for v, r in runs.items()})
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
