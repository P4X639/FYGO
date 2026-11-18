#!/usr/bin/env python3
"""Comparaison des variantes de génération (evals/answer_variants.py) sur v1, v2 et des questions sans réponse.
Production non modifiée ; option bilingue seulement dans la variante qui la nomme (cache temporaire).

Questions : v1 (40) et v2 (120) avec document et clés ; 3 questions sans réponse de rag_demo.json ; 48 questions sans
réponse de evals/rag_negatives.json (question posée à une base qui ne contient pas la réponse). Ordre des variantes
tourné à chaque question ; production passée deux fois (A/A).

Par réponse à une question avec réponse :
  correcte                 clés présentes + au moins un renvoi, tous valides
  renvois_valides          au moins un renvoi, tous valides (hors abstention)
  citation_porteuse        un extrait cité est du bon document et contient les clés
  abstention_justifiee     abstention alors qu'aucun extrait du contexte ne porte la réponse
  abstention_injustifiee   abstention alors qu'un extrait du contexte porte la réponse
  fausse                   ni correcte ni abstention (réponse fausse, incomplète ou sans renvoi valide)
Questions sans réponse : abstention (attendue) ; sinon « réponse produite » (risque d'hallucination), texte conservé.
Usage : python3 evals/answer_compare.py CACHE_DIR [variante …] > var/reports/answer-compare-….json
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from fygo.system import System  # noqa: E402
from fygo.bilingual import Bilingual  # noqa: E402
from fygo.intel.bench import mcnemar  # noqa: E402
from base_selection import has  # noqa: E402
import answer_variants as AV  # noqa: E402

DEFAULT = ["production", "consigne", "production-bis", "consigne+relance", "k8+consigne+relance", "bilingue+consigne+relance"]
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def questions():
    out = []
    for j in ("v1", "v2"):
        for q in json.loads((ROOT / "evals" / f"rag_retrieval_{j}.json").read_text())["questions"]:
            out.append({**q, "id": f"{j}/{q['id']}", "jeu": j, "kbs": None})
    for i, q in enumerate(json.loads((ROOT / "evals" / "rag_demo.json").read_text())):
        if not q.get("doc"):
            out.append({"id": f"sans-reponse/demo-{i + 1:02d}", "jeu": "sans-reponse", "q": q["q"], "doc": None, "keys": [], "kbs": None})
    for q in json.loads((ROOT / "evals" / "rag_negatives.json").read_text())["questions"]:
        out.append({"id": f"sans-reponse/{q['id']}", "jeu": "sans-reponse", "q": q["q"], "doc": None, "keys": [], "kbs": [q["base"]]})
    return out


def score(q, a):
    abst = bool(AV.ABSTAIN_RE.search(a["answer"])) and not a["cited"]
    row = {"ms": a["ms"], "search_ms": a["search_ms"], "generate_ms": a["generate_ms"], "abstention": abst, "relance": a["relance"]}
    if not q["doc"]:
        row["ok"] = abst
        if not abst:
            row["texte"] = a["answer"][:500]
            row["avec_renvois"] = bool(a["cited"])
        return row
    cited = [a["hits"][n - 1] for n in a["cited"]]
    porteur_ctx = any(h["name"] == q["doc"] and has(h["text"], q["keys"]) for h in a["hits"])
    valid = bool(a["cited"]) and not a["invalid_citations"]
    correct = has(a["answer"], q["keys"]) and valid and not abst
    row.update(ok=correct, renvois_valides=valid and not abst, porteur_contexte=porteur_ctx,
               citation_porteuse=any(h["name"] == q["doc"] and has(h["text"], q["keys"]) for h in cited),
               abstention_justifiee=abst and not porteur_ctx, abstention_injustifiee=abst and porteur_ctx,
               fausse=not correct and not abst)
    return row


def main():
    tmp = Path(sys.argv[1])
    names = sys.argv[2:] or DEFAULT
    s = System()
    kb = s.knowledge
    kb._bi = Bilingual(s.cfg, s.store, cache_path=tmp / f"cmp-{time.time_ns()}.sqlite")
    qs = questions()
    kb.search("préchauffage", None, k=3)
    res = {n: {} for n in names}
    for i, q in enumerate(qs):
        for n in names[i % len(names):] + names[:i % len(names)]:
            v = n.replace("production-bis", "production")
            try:
                res[n][q["id"]] = score(q, AV.answer(kb, q["q"], q["kbs"], variant=v))
            except Exception as e:                                     # une erreur compte comme un échec
                res[n][q["id"]] = {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:100]}", "abstention": False, "fausse": True}
        log(f"{i + 1}/{len(qs)} {q['id']} " + " ".join(f"{n}={'ok' if res[n][q['id']]['ok'] else 'KO'}" for n in names))
    groups = {"v1": lambda q: q["jeu"] == "v1", "v2": lambda q: q["jeu"] == "v2", "v1+v2": lambda q: q["jeu"] in ("v1", "v2"),
              "v2-autonomes": lambda q: q["jeu"] == "v2" and q.get("autonome", True),
              "v2-ambigues": lambda q: q["jeu"] == "v2" and not q.get("autonome", True),
              "sans-reponse": lambda q: q["jeu"] == "sans-reponse"}
    keys = ["ok", "renvois_valides", "citation_porteuse", "abstention_justifiee", "abstention_injustifiee", "fausse", "abstention"]
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "modele": "gpt-oss-20b", "questions": len(qs), "variantes": {}}
    for n in names:
        st = {}
        for g, f in groups.items():
            ids = [q["id"] for q in qs if f(q)]
            st[g] = {"n": len(ids), **{k: sum(bool(res[n][i].get(k)) for i in ids) for k in keys}}
            if n != "production":
                st[g]["contre_production"] = {}
                for k in ("ok", "renvois_valides", "abstention_injustifiee", "fausse"):
                    w = sum(bool(res[n][i].get(k)) and not res["production"][i].get(k) for i in ids)
                    l = sum(bool(res["production"][i].get(k)) and not res[n][i].get(k) for i in ids)
                    st[g]["contre_production"][k] = {"plus": w, "moins": l, "p": round(mcnemar(w, l), 3)}
        rows = [r for r in res[n].values() if r.get("ms")]
        lat = sorted(r["ms"] for r in rows)
        st["latence"] = {"ms_mediane": round(statistics.median(lat)), "ms_p95": round(lat[int(0.95 * (len(lat) - 1))]),
                         "generation_ms_mediane": round(statistics.median(r["generate_ms"] for r in rows)),
                         "recherche_ms_mediane": round(statistics.median(r["search_ms"] for r in rows))}
        st["relances"] = {k: sum(r.get("relance") == k for r in res[n].values()) for k in ("corrigée", "abstention imposée")}
        st["erreurs"] = sum("erreur" in r for r in res[n].values())
        out["variantes"][n] = {**st, "detail": res[n]}
        log(n, json.dumps({g: {k: v for k, v in x.items() if k != "contre_production"} for g, x in st.items() if g in ("v1", "v2", "sans-reponse")},
                          ensure_ascii=False), st["latence"])
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
