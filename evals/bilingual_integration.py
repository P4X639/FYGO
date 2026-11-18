#!/usr/bin/env python3
"""Validation sur le système réel de l'option intégrée `knowledge.search(..., bilingual=…)` (ADR-067). Rien n'est activé :
l'option est passée par appel, le cache de traduction est un fichier temporaire, la configuration reste enabled = false.

  options        configuration lue : enabled doit être false
  occupe         une génération longue occupe gpt-oss-20b → la recherche bilingue doit revenir au mode classique tout de
                 suite (aucune attente), avec les résultats de production
  concurrence    8 recherches françaises simultanées, non encore traduites (1 emplacement par modèle)
  abandon        délai forcé à 0,3 s : la génération abandonnée doit s'arrêter (emplacement libre juste après, requête
                 suivante immédiate)
  decharge       gpt-oss-20b déchargé : repli immédiat, et le modèle n'est PAS rechargé par la recherche
  journal        événements kb_bilingual de l'exécution : aucun texte de question ni de traduction
Usage : python3 evals/bilingual_integration.py CACHE_DIR > var/reports/bilingue-integration-….json
"""
import json
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.system import System  # noqa: E402
from fygo import bilingual as bi  # noqa: E402

TMP = Path(sys.argv[1])
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def main():
    s = System()
    kb = s.knowledge
    out = {"date": time.strftime("%Y-%m-%d %H:%M")}
    out["options"] = {"enabled": s.cfg.get("knowledge.bilingual.enabled"), "timeout_s": s.cfg.get("knowledge.bilingual.timeout_s")}
    fresh = lambda **kw: bi.Bilingual(s.cfg, s.store, cache_path=TMP / f"integ-{time.time_ns()}.sqlite")
    qs = [q["q"] for q in json.loads((ROOT / "evals" / "rag_retrieval_v2.json").read_text())["questions"] if bi.detect(q["q"]) == "fr"]
    kb.search("préchauffage", None, k=3)
    t_start = time.time()
    b = kb._bi = fresh()

    def raw(path, payload=None, timeout=10):
        with b._request(path, payload, timeout) as r:
            return json.load(r) if r.headers.get("Content-Type", "").startswith("application/json") else r.read()

    slot_busy = lambda: all(x.get("is_processing") for x in raw(f"/slots?model={b.model}", None, 3))

    # occupé
    stop = threading.Event()

    def hog():
        while not stop.is_set():
            try:
                r = b._request("/v1/chat/completions", {"model": b.model, "stream": True, "max_tokens": 1500, "messages": [
                    {"role": "user", "content": "Écris un long essai sur l'histoire de l'informatique."}]}, 120)
                while not stop.is_set() and r.readline():
                    pass
                r.close()
            except OSError:
                pass
    th = threading.Thread(target=hog, daemon=True)
    th.start()
    for _ in range(50):
        if slot_busy():
            break
        time.sleep(0.1)
    base_ms = []
    for q in qs[:10]:
        t0 = time.time()
        kb.search(q, None, k=6)
        base_ms.append(round((time.time() - t0) * 1000))
    rows = []
    for q in qs[:10]:
        t0 = time.time()
        r = kb.search(q, None, k=6, bilingual=True)
        rows.append({"ms": round((time.time() - t0) * 1000), **r["bilingual"],
                     "identique": [h["id"] for h in r["hits"]] == [h["id"] for h in kb.search(q, None, k=6)["hits"]]})
    stop.set()
    th.join(30)
    out["occupe"] = {"n": len(rows), "resultats": {k: sum(r["resultat"] == k for r in rows) for k in {r["resultat"] for r in rows}},
                     "motifs": sorted({r.get("motif", "") for r in rows}), "identiques_production": sum(r["identique"] for r in rows),
                     "trad_ms_max": max(r["trad_ms"] for r in rows), "recherche_ms_mediane": statistics.median(r["ms"] for r in rows),
                     "production_ms_mediane_meme_charge": statistics.median(base_ms)}
    log("occupe", out["occupe"])
    time.sleep(1)

    # concurrence : 8 recherches simultanées non traduites ; référence : 8 recherches de production simultanées
    kb._bi = b = fresh()
    res, errs, base = [], [], []

    def plain(q):
        t0 = time.time()
        kb.search(q, None, k=6)
        base.append(round((time.time() - t0) * 1000))
    ths = [threading.Thread(target=plain, args=(q,)) for q in qs[50:58]]
    [t.start() for t in ths]
    [t.join(60) for t in ths]

    def worker(q):
        try:
            t0 = time.time()
            r = kb.search(q, None, k=6, bilingual=True)
            res.append({"ms": round((time.time() - t0) * 1000), **r["bilingual"], "hits": len(r["hits"])})
        except Exception as e:  # noqa: BLE001
            errs.append(repr(e))
    ths = [threading.Thread(target=worker, args=(q,)) for q in qs[20:28]]
    t0 = time.time()
    [t.start() for t in ths]
    [t.join(60) for t in ths]
    out["concurrence"] = {"n": 8, "erreurs": errs, "resultats": {k: sum(r["resultat"] == k for r in res) for k in {r["resultat"] for r in res}},
                          "motifs": sorted({r.get("motif", "") for r in res if r.get("motif")}),
                          "tous_avec_resultats": all(r["hits"] for r in res), "duree_totale_ms": round((time.time() - t0) * 1000),
                          "ms_max": max(r["ms"] for r in res), "ms_mediane": statistics.median(r["ms"] for r in res),
                          "trad_ms_max": max(r["trad_ms"] for r in res),
                          "production_simultanee_ms_mediane": statistics.median(base), "production_simultanee_ms_max": max(base)}
    log("concurrence", out["concurrence"])

    # abandon : délai forcé à 0,3 s
    kb._bi = b = fresh()
    b.timeout = 0.3
    ab = []
    for q in qs[30:35]:
        r = kb.search(q, None, k=6, bilingual=True)
        time.sleep(0.15)
        busy_after = slot_busy()
        t0 = time.time()
        raw("/v1/chat/completions", {"model": b.model, "max_tokens": 5, "messages": [{"role": "user", "content": "OK"}],
                                     "chat_template_kwargs": {"reasoning_effort": "low"}}, 60)
        ab.append({"motif": r["bilingual"].get("motif"), "trad_ms": r["bilingual"].get("trad_ms"), "occupe_150ms_apres": busy_after,
                   "requete_suivante_ms": round((time.time() - t0) * 1000)})
    out["abandon"] = {"delai_s": 0.3, "essais": ab}
    log("abandon", ab)

    # déchargé : repli immédiat, pas de rechargement
    kb._bi = b = fresh()
    raw("/models/unload", {"model": b.model}, 30)
    for _ in range(60):
        if b.availability(time.time() + 3) == "modèle unloaded":
            break
        time.sleep(0.5)
    rows = []
    for q in qs[40:45]:
        r = kb.search(q, None, k=6, bilingual=True)
        rows.append(r["bilingual"])
    time.sleep(2)
    state_after = {m["id"]: m["status"]["value"] for m in raw("/models")["data"]}.get(b.model)
    try:
        raw("/models/load", {"model": b.model}, 120)                 # remise en état : le chat l'avait chargé
    except OSError as e:                                             # 400 si un chargement est déjà en cours
        log("chargement :", e)
    for _ in range(120):
        if {m["id"]: m["status"]["value"] for m in raw("/models")["data"]}.get(b.model) == "loaded":
            break
        time.sleep(0.5)
    out["decharge"] = {"motifs": sorted({r.get("motif", "") for r in rows}), "trad_ms_max": max(r["trad_ms"] for r in rows),
                       "etat_apres_recherches": state_after,
                       "etat_final": {m["id"]: m["status"]["value"] for m in raw("/models")["data"]}.get(b.model)}
    log("decharge", out["decharge"])

    # journal
    ev = [e for e in s.store.events(limit=500) if e["kind"] == "kb_bilingual" and e["ts"] >= t_start]
    text = json.dumps([e["data"] for e in ev], ensure_ascii=False)
    out["journal"] = {"evenements": len(ev), "activations": sum(e["data"].get("etape") == "activation" for e in ev),
                      "champs": sorted({k for e in ev for k in e["data"]}),
                      "texte_de_question_trouve": [q[:30] for q in qs[:45] if q[:25] in text]}
    log("journal", out["journal"])
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
