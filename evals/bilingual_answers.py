#!/usr/bin/env python3
"""Réponses finales avec citations : production contre requête bilingue (evals/bilingual.py), sans modifier la production.

`knowledge.answer` est appelé tel quel ; seule sa recherche est remplacée, sur l'instance et pour la durée d'un appel.
Stratégies : production, production-bis (second passage identique : bruit de la génération, A/A), bilingue
(double requête), bilingue-en (traduction seule). Modèle de réponse fixé : gpt-oss-20b (celui du chat), réglages de
`knowledge.answer` inchangés. Ordre des stratégies tourné à chaque question.

Questions : jeux figés v1 et v2 (document attendu, clés de réponse « a|b »), et les 3 questions sans réponse de
rag_demo.json (abstention attendue). Mesures par question :
  correcte          toutes les clés dans la réponse ET au moins un renvoi, tous valides
  document_cite     un renvoi pointe vers le document attendu
  citation_porteuse un extrait cité est du document attendu et contient les clés (la citation prouve la réponse)
  abstention        pour les questions sans réponse : « ne permettent pas de répondre » et aucun renvoi
  ms, recherche_ms, traduction (source, ms)
Comparaison appariée à la production : McNemar exact, par jeu, autonomes / ambiguës, base d'origine.
Usage : FYGO_TRAD_CACHE=… python3 evals/bilingual_answers.py [--limite N] > var/reports/bilingue-reponses-….json
"""
import json
import re
import statistics
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from fygo.system import System  # noqa: E402
from fygo.intel.bench import mcnemar  # noqa: E402
import bilingual  # noqa: E402
from base_selection import has  # noqa: E402

MODEL = "gpt-oss-20b"
NAMES = ["production", "bilingue", "production-bis", "bilingue-en"]
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def questions():
    out = []
    for j in ("v1", "v2"):
        for q in json.loads((ROOT / "evals" / f"rag_retrieval_{j}.json").read_text())["questions"]:
            out.append({**q, "jeu": j, "id": f"{j}/{q['id']}"})
    for i, q in enumerate(json.loads((ROOT / "evals" / "rag_demo.json").read_text())):
        if not q.get("doc"):
            out.append({"id": f"abstention/{i + 1:02d}", "jeu": "abstention", "q": q["q"], "doc": None, "keys": []})
    return out


def one(kb, tr, q, name):
    info = {}
    orig = kb.__dict__.get("search")
    if name.startswith("bilingue"):
        proxy = types.SimpleNamespace(search=type(kb).search.__get__(kb), brain=kb.brain)

        def patched(query, kbs=None, k=6, **kw):
            r = bilingual.search(proxy, tr, query, kbs, k=k, mode="en" if name == "bilingue-en" else "double")
            info.update(r["bilingue"])
            return r
        kb.search = patched
    t0 = time.time()
    try:
        a = kb.answer(q["q"], None, model=MODEL, actor="eval")
    finally:
        if orig is None:
            kb.__dict__.pop("search", None)
        else:
            kb.search = orig
    ms = (time.time() - t0) * 1000
    row = {"ms": round(ms), "recherche_ms": a["timings"].get("total_ms"), "generation_ms": a["timings"].get("generate_ms"), **info}
    if not q["doc"]:
        row["ok"] = bool(re.search(r"ne permettent pas de répondre", a["answer"], re.I)) and not a["cited"]
        return row
    good = has(a["answer"], q["keys"])
    valid = bool(a["cited"]) and not a["invalid_citations"]
    cited_hits = [a["hits"][n - 1] for n in a["cited"]]
    row.update(ok=good and valid, reponse=good, renvois_valides=valid,
               document_cite=any(h["name"] == q["doc"] for h in cited_hits),
               citation_porteuse=any(h["name"] == q["doc"] and has(h["text"], q["keys"]) for h in cited_hits),
               retrouve=any(h["name"] == q["doc"] for h in a["hits"]))
    return row


def main():
    args = sys.argv[1:]
    qs = questions()
    if args[:1] == ["--limite"]:
        qs = qs[:int(args[1])]
    s = System()
    kb = s.knowledge
    tr = bilingual.Translator(s.cfg)
    kb.search("préchauffage", None, k=3)
    res = {n: {} for n in NAMES}
    for i, q in enumerate(qs):
        order = NAMES[i % len(NAMES):] + NAMES[:i % len(NAMES)]
        for n in order:
            try:
                res[n][q["id"]] = one(kb, tr, q, n)
            except Exception as e:                                  # une erreur compte comme un échec
                res[n][q["id"]] = {"ok": False, "erreur": f"{type(e).__name__}: {str(e)[:80]}"}
        log(f"{i + 1}/{len(qs)} {q['id']} " + " ".join(f"{n}={'ok' if res[n][q['id']]['ok'] else 'KO'}" for n in NAMES))
    groups = {"tout": lambda q: True, "v1": lambda q: q["jeu"] == "v1", "v2": lambda q: q["jeu"] == "v2",
              "v2-autonomes": lambda q: q["jeu"] == "v2" and q.get("autonome", True),
              "v2-ambigues": lambda q: q["jeu"] == "v2" and not q.get("autonome", True),
              "abstention": lambda q: q["jeu"] == "abstention"}
    for b in sorted({q.get("base_origine") or q["bases"][0] for q in qs if q.get("bases")}):
        groups[f"base:{b}"] = lambda q, b=b: (q.get("base_origine") or (q.get("bases") or [None])[0]) == b and q["doc"]
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "modele_reponse": MODEL, "questions": len(qs), "strategies": {}}
    for n in NAMES:
        rows = res[n]
        st = {}
        for g, f in groups.items():
            ids = [q["id"] for q in qs if f(q)]
            if not ids:
                continue
            ans = [rows[i] for i in ids if "reponse" in rows[i]]
            st[g] = {"n": len(ids), "correctes": sum(rows[i]["ok"] for i in ids),
                     **({"document_cite": sum(r["document_cite"] for r in ans), "citation_porteuse": sum(r["citation_porteuse"] for r in ans),
                         "renvois_valides": sum(r["renvois_valides"] for r in ans), "retrouve": sum(r["retrouve"] for r in ans)} if ans else {})}
            if n != "production":
                won = [i for i in ids if rows[i]["ok"] and not res["production"][i]["ok"]]
                lost = [i for i in ids if res["production"][i]["ok"] and not rows[i]["ok"]]
                st[g]["contre_production"] = {"gagnees": len(won), "perdues": len(lost), "p": round(mcnemar(len(won), len(lost)), 3),
                                              "ids_gagnees": won, "ids_perdues": lost}
        lat = sorted(r["ms"] for r in rows.values() if r.get("ms"))
        tl = {}
        for src in ("modele", "cache", "inutile", "repli"):
            v = sorted(r["ms"] for r in rows.values() if r.get("traduction") == src)
            t = sorted(r["trad_ms"] for r in rows.values() if r.get("traduction") == src and r.get("trad_ms") is not None)
            if v:
                tl[src] = {"n": len(v), "ms_mediane": round(statistics.median(v)), "trad_ms_mediane": round(statistics.median(t)) if t else None}
        st["latence"] = {"ms_mediane": round(statistics.median(lat)), "ms_p95": round(lat[int(0.95 * (len(lat) - 1))]),
                         "recherche_ms_mediane": round(statistics.median(r["recherche_ms"] for r in rows.values() if r.get("recherche_ms"))),
                         "par_traduction": tl}
        st["erreurs"] = sum("erreur" in r for r in rows.values())
        out["strategies"][n] = {**st, "detail": rows}
        log(n, json.dumps({g: (v.get("correctes"), v.get("contre_production", {}).get("p")) for g, v in st.items() if isinstance(v, dict) and "n" in v},
                          ensure_ascii=False), st["latence"]["ms_mediane"])
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
