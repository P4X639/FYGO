#!/usr/bin/env python3
"""Méthodes de sélection automatique des bases RAG, comparées sans modifier la production.

Constat (18/11, jeu v2) : en choix automatique, toutes les bases partagent un même pool de 40 candidats lexicaux et 40
sémantiques ; la base `fygo-docs` (seule base en français) évince les documents anglais des autres bases pour des
questions en français. Les méthodes ci-dessous sont composées à partir des appels existants (`knowledge.search`,
`brain.rerank`) : rien n'est changé dans fygo/.

  production    recherche commune à toutes les bases (référence)
  quota-N       recherche par base séparée (sans reclassement), N meilleurs extraits de chaque base, puis UN
                reclassement commun du lot (5 bases × N) et 6 premiers : chaque base est représentée devant le reclasseur
  rrf-par-base  recherche par base séparée, fusion des listes par rang dans leur base (RRF), 24 premiers reclassés
  route-K       routage : chaque base est notée par le meilleur score de reclassement de ses 4 premiers extraits,
                puis recherche de production restreinte aux K meilleures bases
  oracle        bases attendues nommées (borne haute : ce que donnerait une sélection parfaite)
  pool-N        recherche de production avec N candidats lexicaux + N sémantiques (production = pool-40) ;
                la fenêtre de reclassement reste 24
  pool-N-rM     idem avec une fenêtre de reclassement de M (sépare l'effet du pool de celui de la fenêtre)
  sans-fygo     production sans la base fygo-docs (diagnostic du déséquilibre : à lire hors questions fygo-docs)
  en-seule      production avec la question traduite en anglais (diagnostic)
  double-fr     requête doublée : classement de production (sans reclassement) de la question et de sa traduction
                anglaise, fusionnés par RRF, 24 premiers reclassés avec la question d'origine
  double-en     idem, reclassement avec la traduction anglaise
  bilingue      composant expérimental evals/bilingual.py (détection de langue, cache persistant, traduction
                effort « low », repli automatique) en mode double requête ; bilingue-en : traduction seule
  integre       option intégrée knowledge.search(bilingual=True) : délai de 2 s sur l'opération complète, repli
  Traductions : modèle local gpt-oss-20b, température 0, figées dans evals/rag_traductions_en.json (le temps de
  traduction mesuré y est conservé à part ; la latence des méthodes « double » l'exclut).

Mesures : sélection des bases (part du top 6 issue des bases attendues, base du 1er résultat correcte), recall@1/6/10,
MRR@10, extrait porteur de la réponse dans le top 6, latence médiane / p95, reproductibilité (2 passages), comparaison
appariée à la production (McNemar), globale, questions autonomes / ambiguës, par base.
Usage : python3 evals/base_selection.py [--jeu v1|v2] [méthode …] > var/reports/base-selection-….json
"""
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from fygo.system import System  # noqa: E402
from fygo.intel.bench import mcnemar  # noqa: E402

log = lambda *a: print(*a, file=sys.stderr, flush=True)
flat = lambda x: x.lower().replace(" ", " ").replace(" ", " ").replace("‑", "-")
has = lambda text, keys: all(any(alt.lower() in flat(text) for alt in k.split("|")) for k in keys)


def _rerank(kb, q, hits, k):
    scores = kb.brain.rerank(q, [h["text"][:2000] for h in hits]) if hits else None
    if scores:
        for h, s in zip(hits, scores):
            h["rerank"] = s
        hits = sorted(hits, key=lambda h: -h["rerank"])
    return hits[:k]


def m_production(kb, q, bases, k):
    return kb.search(q, None, k=k)["hits"]


def m_oracle(kb, q, bases, k):
    return kb.search(q, bases, k=k)["hits"]


def m_quota(n):
    def run(kb, q, bases, k):
        lot = []
        for b in kb.auto_names():
            lot += kb.search(q, b, k=n, rerank=False)["hits"]
        return _rerank(kb, q, lot, k)
    return run


def m_rrf_par_base(kb, q, bases, k):
    score, keep = {}, {}
    for b in kb.auto_names():
        for rank, h in enumerate(kb.search(q, b, k=24, rerank=False)["hits"]):
            score[h["id"]] = 1 / (60 + rank)
            keep[h["id"]] = h
    head = [keep[i] for i in sorted(score, key=lambda i: -score[i])[:24]]
    return _rerank(kb, q, head, k)


def m_route(kk):
    def run(kb, q, bases, k):
        best = {}
        for b in kb.auto_names():
            hs = _rerank(kb, q, kb.search(q, b, k=4, rerank=False)["hits"], 4)
            best[b] = max((h.get("rerank", 0) for h in hs), default=0)
        chosen = sorted(best, key=lambda b: -best[b])[:kk]
        return kb.search(q, chosen, k=k)["hits"]
    return run


def m_pool(n, rp=None):
    def run(kb, q, bases, k):
        return kb.search(q, None, k=k, pool=n, rerank_pool=rp)["hits"]
    return run


def m_sans_fygo(kb, q, bases, k):
    return kb.search(q, [b for b in kb.auto_names() if b != "fygo-docs"], k=k)["hits"]


TRAD = ROOT / "evals" / "rag_traductions_en.json"
TRAD_MODEL = "gpt-oss-20b"
_trad = None


def english(kb, q):
    """Traduction anglaise figée (cache) ; produite une fois par le modèle local si absente."""
    global _trad
    if _trad is None:
        _trad = json.loads(TRAD.read_text()) if TRAD.exists() else {"modele": TRAD_MODEL, "questions": {}}
    if q not in _trad["questions"]:
        r = kb.brain.chat("general", [
            {"role": "system", "content": "Translate the user's question into English for a documentation search. "
                                          "Keep technical terms, names, commands and identifiers unchanged. If it is already "
                                          "in English, return it unchanged. Reply with the translated question only."},
            {"role": "user", "content": q}], model=TRAD_MODEL, temperature=0, max_tokens=1024)
        _trad["questions"][q] = {"en": r["content"].strip().strip('"'), "s": round(r["seconds"], 2)}
        TRAD.write_text(json.dumps(_trad, ensure_ascii=False, indent=1))
    return _trad["questions"][q]["en"]


def m_en_seule(kb, q, bases, k):
    return kb.search(english(kb, q), None, k=k)["hits"]


def m_double(rerank_with):
    def run(kb, q, bases, k):
        en = english(kb, q)
        score, keep = {}, {}
        for query in dict.fromkeys([q, en]):          # traduction identique : une seule liste (production)
            for rank, h in enumerate(kb.search(query, None, k=80, rerank=False)["hits"]):
                score[h["id"]] = score.get(h["id"], 0) + 1 / (60 + rank)
                keep[h["id"]] = h
        head = [keep[i] for i in sorted(score, key=lambda i: -score[i])[:24]]
        return _rerank(kb, en if rerank_with == "en" else q, head, k)
    return run


_tr = None


def m_bilingue(mode):
    """Composant expérimental evals/bilingual.py : détection de langue, cache persistant, traduction en effort de
    raisonnement « low », repli automatique. Cache vierge par exécution (FYGO_TRAD_CACHE) : passage 1 = cache froid."""
    def run(kb, q, bases, k):
        global _tr
        import bilingual
        if _tr is None:
            _tr = bilingual.Translator(kb.cfg)
        return bilingual.search(kb, _tr, q, None, k=k, mode=mode)["hits"]
    return run


def m_integre(kb, q, bases, k):
    """Option intégrée knowledge.search(bilingual=True) (ADR-067), cache isolé (FYGO_TRAD_CACHE ou fichier temporaire)."""
    if getattr(kb, "_bi", None) is None:
        import os
        import tempfile
        from fygo.bilingual import Bilingual
        kb._bi = Bilingual(kb.cfg, kb.store, cache_path=Path(os.environ.get("FYGO_TRAD_CACHE") or tempfile.mktemp(suffix=".sqlite")))
    return kb.search(q, None, k=k, bilingual=True)["hits"]


METHODS = {"production": m_production, "quota-5": m_quota(5), "quota-8": m_quota(8), "rrf-par-base": m_rrf_par_base,
           "route-1": m_route(1), "route-2": m_route(2), "oracle": m_oracle,
           "pool-24": m_pool(24), "pool-60": m_pool(60), "pool-80": m_pool(80), "pool-80-r40": m_pool(80, 40),
           "sans-fygo": m_sans_fygo, "en-seule": m_en_seule, "double-fr": m_double("fr"), "double-en": m_double("en"),
           "bilingue": m_bilingue("double"), "bilingue-en": m_bilingue("en"), "integre": m_integre}


def run(kb, qs, fn):
    rows = []
    for q in qs:
        t0 = time.time()
        hits = fn(kb, q["q"], q["bases"], 10)
        ms = (time.time() - t0) * 1000
        names = [h["name"] for h in hits]
        rank = names.index(q["doc"]) + 1 if q["doc"] in names else 0
        top = hits[:6]
        rows.append({"id": q["id"], "rang": rank, "ms": round(ms, 1),
                     "porteur@6": any(h["name"] == q["doc"] and has(h["text"], q["keys"]) for h in top),
                     "bases_ok@6": round(sum(h["kb"] in q["bases"] for h in top) / max(1, len(top)), 3),
                     "base1_ok": bool(top) and top[0]["kb"] in q["bases"],
                     "liste": [f"{h['kb']}/{h['name']}#{h['n']}" for h in hits]})
    return rows


def summarize(rows):
    n = len(rows) or 1
    rec = lambda k: round(sum(0 < r["rang"] <= k for r in rows) / n, 3)
    ms = sorted(r["ms"] for r in rows) or [0]
    return {"n": len(rows), "selection_bases@6": round(sum(r["bases_ok@6"] for r in rows) / n, 3),
            "base_1er_resultat": round(sum(r["base1_ok"] for r in rows) / n, 3),
            "recall@1": rec(1), "recall@6": rec(6), "recall@10": rec(10),
            "mrr@10": round(sum(1 / r["rang"] for r in rows if r["rang"]) / n, 3),
            "porteur@6": round(sum(r["porteur@6"] for r in rows) / n, 3),
            "ms_mediane": round(statistics.median(ms), 1), "ms_p95": round(ms[int(round(0.95 * (len(ms) - 1)))], 1)}


def main():
    args = sys.argv[1:]
    jeu = "v2"
    if args[:1] == ["--jeu"]:
        jeu, args = args[1], args[2:]
    path = ROOT / "evals" / f"rag_retrieval_{jeu}.json"
    qs = json.loads(path.read_text())["questions"]
    names = args or list(METHODS)
    if "production" not in names:
        names = ["production", *names]
    kb = System().knowledge
    kb.search("préchauffage", None, k=3)
    if any(n in ("en-seule", "double-fr", "double-en") for n in names):   # traductions hors mesure de latence
        for q in qs:
            english(kb, q["q"])
    groups = {"autonomes": lambda q: q.get("autonome", True), "ambigues": lambda q: not q.get("autonome", True)}
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "jeu": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:12],
           "bases_auto": kb.auto_names(), "methodes": {}}
    for name in names:
        a, b = run(kb, qs, METHODS[name]), run(kb, qs, METHODS[name])
        res = {"tout": summarize(a), "latence_passage2": {x: summarize(b)[x] for x in ("ms_mediane", "ms_p95")},
               "rangs_identiques_2_passages": f"{sum(x['liste'] == y['liste'] for x, y in zip(a, b))}/{len(a)}"}
        for g, f in groups.items():
            ids = {q["id"] for q in qs if f(q)}
            if 0 < len(ids) < len(qs):
                res[g] = summarize([r for r in a if r["id"] in ids])
        res["detail"] = a
        out["methodes"][name] = res
        t = res["tout"]
        log(f"{name:13} sel@6={t['selection_bases@6']} base1={t['base_1er_resultat']} r@1={t['recall@1']} r@6={t['recall@6']} "
            f"mrr={t['mrr@10']} porteur={t['porteur@6']} ms={t['ms_mediane']}/{t['ms_p95']} rep={res['rangs_identiques_2_passages']}")
    ref = {r["id"]: r["rang"] for r in out["methodes"]["production"]["detail"]}
    origin = {q["id"]: q.get("base_origine") or q["bases"][0] for q in qs}
    auto_ids = {q["id"] for q in qs if q.get("autonome", True)}
    for name, res in out["methodes"].items():
        cand = {r["id"]: r["rang"] for r in res["detail"]}
        cmp = {}
        for k in (1, 6):
            ok = lambda x: 0 < x <= k
            for g in ["tout", "autonomes", "ambigues", *sorted(set(origin.values()))]:
                ids = [i for i in ref if g == "tout" or (g == "autonomes" and i in auto_ids)
                       or (g == "ambigues" and i not in auto_ids) or origin[i] == g]
                if not ids:
                    continue
                won = sum(ok(cand[i]) and not ok(ref[i]) for i in ids)
                lost = sum(ok(ref[i]) and not ok(cand[i]) for i in ids)
                cmp[f"recall@{k}/{g}"] = {"n": len(ids), "prod": sum(ok(ref[i]) for i in ids), "methode": sum(ok(cand[i]) for i in ids),
                                          "gagnees": won, "perdues": lost, "p": round(mcnemar(won, lost), 3)}
        res["contre_production"] = cmp
        if name != "production":
            log(f"{name:13} vs prod : " + " ; ".join(f"{k.split('/')[1]} {v['prod']}→{v['methode']} (+{v['gagnees']}/−{v['perdues']}, p={v['p']})"
                                                for k, v in cmp.items() if k.startswith("recall@6/")))
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
