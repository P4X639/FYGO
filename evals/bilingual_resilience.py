#!/usr/bin/env python3
"""Requête bilingue : comportement quand le modèle de traduction est indisponible, occupé ou froid ; latences de bout en
bout (recherche + réponse) à froid et à chaud ; mémoire et modèles chargés. Production non modifiée.

Scénarios (questions françaises du jeu v2, cache de traduction vierge sauf « cache chaud ») :
  indisponible-modele   modèle de traduction inconnu du routeur → repli ; résultats comparés à la production
  indisponible-serveur  serveur injoignable (port fermé) → repli
  occupe                une longue génération occupe gpt-oss-20b (1 emplacement par modèle) → délai dépassé → repli
  chaud                 modèle chargé, cache vide (traduction réelle) puis cache plein
  froid-attente         gpt-oss-20b déchargé (POST /models/unload) ; la traduction attend le chargement
  froid-repli           gpt-oss-20b déchargé ; skip_cold : repli immédiat, le chargement se fait à la génération
  froid-production      gpt-oss-20b déchargé ; réponse de production (référence à froid)
Mémoire : état des modèles du routeur, VRAM / GTT (sysfs amdgpu), MemAvailable, avant et après chaque scénario.
Usage : python3 evals/bilingual_resilience.py > var/reports/bilingue-resilience-….json
"""
import json
import statistics
import sys
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from fygo.system import System  # noqa: E402
import bilingual  # noqa: E402

SCRATCH = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "var" / "cache"
MODEL = "gpt-oss-20b"
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def memoire(tr):
    out = {}
    for c in Path("/sys/class/drm").glob("card*/device"):
        try:
            out["vram_mio"] = int((c / "mem_info_vram_used").read_text()) // 2**20
            out["gtt_mio"] = int((c / "mem_info_gtt_used").read_text()) // 2**20
        except OSError:
            continue
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable"):
            out["ram_disponible_mio"] = int(line.split()[1]) // 1024
    try:
        out["modeles"] = {m["id"]: m["status"]["value"] for m in tr._post("/models", None, 3)["data"]}
    except OSError as e:
        out["modeles"] = f"injoignable ({type(e).__name__})"
    return out


def unload(tr):
    tr._post("/models/unload", {"model": MODEL}, 30)
    for _ in range(60):
        if tr.state() in ("unloaded", "sleeping"):
            return True
        time.sleep(1)
    return False


def answer(kb, tr, q, mode):
    """mode : production | double. Retourne latences et la source de traduction."""
    info = {}
    if mode != "production":
        proxy = types.SimpleNamespace(search=type(kb).search.__get__(kb), brain=kb.brain)

        def patched(query, kbs=None, k=6, **kw):
            r = bilingual.search(proxy, tr, query, kbs, k=k, mode="double")
            info.update(r["bilingue"])
            return r
        kb.search = patched
    t0 = time.time()
    try:
        a = kb.answer(q, None, model=MODEL, actor="eval")
    finally:
        kb.__dict__.pop("search", None)
    return {"ms": round((time.time() - t0) * 1000), "recherche_ms": a["timings"].get("total_ms"),
            "generation_ms": a["timings"].get("generate_ms"), **info, "noms": [h["name"] for h in a["hits"]]}


def search_only(kb, tr, q):
    proxy = types.SimpleNamespace(search=type(kb).search.__get__(kb), brain=kb.brain)
    t0 = time.time()
    r = bilingual.search(proxy, tr, q, None, k=6)
    return {"ms": round((time.time() - t0) * 1000), **r["bilingue"], "liste": [h["id"] for h in r["hits"]]}


def main():
    s = System()
    kb = s.knowledge
    qs = [q["q"] for q in json.loads((ROOT / "evals" / "rag_retrieval_v2.json").read_text())["questions"] if bilingual.detect(q["q"]) == "fr"]
    kb.search("préchauffage", None, k=3)
    fresh = lambda name, **kw: bilingual.Translator(s.cfg, cache=SCRATCH / f"resil-{name}-{time.time_ns()}.sqlite", **kw)
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "scenarios": {}}
    base_tr = fresh("etat")
    out["memoire_initiale"] = memoire(base_tr)
    prod = {q: [h["id"] for h in kb.search(q, None, k=6)["hits"]] for q in qs[:10]}

    # 1. indisponible : modèle inconnu, serveur injoignable
    for name, tr in (("indisponible-modele", fresh("absent", model="modele-absent")),
                     ("indisponible-serveur", fresh("serveur"))):
        if name == "indisponible-serveur":
            tr.base = "http://127.0.0.1:9/v1"
        rows = [search_only(kb, tr, q) for q in qs[:10]]
        out["scenarios"][name] = {"n": len(rows), "replis": sum(r["traduction"] == "repli" for r in rows),
                                  "motifs": sorted({r.get("motif", "") for r in rows}),
                                  "identique_production": sum(r["liste"] == prod[q] for r, q in zip(rows, qs)),
                                  "ms_mediane": statistics.median(r["ms"] for r in rows),
                                  "trad_ms_mediane": statistics.median(r["trad_ms"] for r in rows)}
        log(name, out["scenarios"][name])

    # 2. occupé : longue génération concurrente sur le même modèle
    busy_tr = fresh("occupe")
    stop = threading.Event()

    def hog():
        while not stop.is_set():
            try:
                busy_tr._post("/v1/chat/completions", {"model": MODEL, "max_tokens": 3000, "temperature": 0.7, "messages": [
                    {"role": "user", "content": "Écris un long essai détaillé sur l'histoire de l'informatique, en au moins 2 500 mots."}]}, 300)
            except OSError:
                pass
    th = threading.Thread(target=hog, daemon=True)
    th.start()
    time.sleep(3)
    rows = [search_only(kb, busy_tr, q) for q in qs[10:18]]
    stop.set()
    out["scenarios"]["occupe"] = {"n": len(rows), "delai_traduction_s": busy_tr.timeout, "replis": sum(r["traduction"] == "repli" for r in rows),
                                  "motifs": sorted({r.get("motif", "") for r in rows}), "traduites": sum(r["traduction"] == "modele" for r in rows),
                                  "ms_mediane": statistics.median(r["ms"] for r in rows), "ms_max": max(r["ms"] for r in rows)}
    log("occupe", out["scenarios"]["occupe"])
    th.join(320)                                                # attendre la fin de la génération en cours

    # 3. chaud : cache vide puis cache plein, réponse complète
    warm_tr = fresh("chaud")
    cold_cache = [answer(kb, warm_tr, q, "double") for q in qs[20:30]]
    warm_cache = [answer(kb, warm_tr, q, "double") for q in qs[20:30]]
    prod_warm = [answer(kb, warm_tr, q, "production") for q in qs[20:30]]
    med = lambda rows, k="ms": round(statistics.median(r[k] for r in rows if r.get(k) is not None))
    out["scenarios"]["chaud"] = {
        "n": 10,
        "production": {"ms_mediane": med(prod_warm), "recherche_ms_mediane": med(prod_warm, "recherche_ms"), "generation_ms_mediane": med(prod_warm, "generation_ms")},
        "bilingue_cache_vide": {"ms_mediane": med(cold_cache), "recherche_ms_mediane": med(cold_cache, "recherche_ms"),
                                "trad_ms_mediane": med(cold_cache, "trad_ms"), "generation_ms_mediane": med(cold_cache, "generation_ms")},
        "bilingue_cache_plein": {"ms_mediane": med(warm_cache), "recherche_ms_mediane": med(warm_cache, "recherche_ms"),
                                 "generation_ms_mediane": med(warm_cache, "generation_ms")}}
    out["memoire_chaud"] = memoire(warm_tr)
    log("chaud", out["scenarios"]["chaud"])

    # 4. froid : modèle de réponse et de traduction déchargé, trois politiques, 2 cycles chacune
    cold = {"froid-production": [], "froid-attente": [], "froid-repli": []}
    for cycle in range(2):
        for name in cold:
            ok = unload(base_tr)
            mem = memoire(base_tr)
            tr = fresh(name, timeout=120) if name == "froid-attente" else fresh(name, skip_cold=True)
            q = qs[40 + cycle * 3 + list(cold).index(name)]
            r = answer(kb, tr, q, "production" if name == "froid-production" else "double")
            r.update(decharge=ok, memoire_avant=mem)
            cold[name].append(r)
            log(name, cycle, {k: r.get(k) for k in ("ms", "recherche_ms", "generation_ms", "traduction", "trad_ms", "motif")})
    for name, rows in cold.items():
        out["scenarios"][name] = {"n": len(rows), "ms": [r["ms"] for r in rows], "recherche_ms": [r["recherche_ms"] for r in rows],
                                  "generation_ms": [r["generation_ms"] for r in rows], "traduction": [r.get("traduction") for r in rows],
                                  "trad_ms": [r.get("trad_ms") for r in rows], "motifs": [r.get("motif") for r in rows],
                                  "memoire_avant": rows[0]["memoire_avant"]}
    out["memoire_finale"] = memoire(base_tr)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
