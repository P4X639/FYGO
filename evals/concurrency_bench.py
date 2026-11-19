#!/usr/bin/env python3
"""Impact de la concurrence sur le serveur d'inférence en service (19/11, mission V0.8, phase 5) — n'installe ni ne charge rien
de nouveau : les modèles déjà déclarés dans fygo.toml, le llama-server de production (127.0.0.1:8080, `parallel = 1`).

Pour chaque modèle et chaque niveau de concurrence N (1, 2, 4) : N requêtes en flux lancées ensemble, R répétitions.
Mesures par requête : premier jeton, durée totale, débit de génération (minutages llama-server) ; par vague : durée de la
vague et débit agrégé (jetons générés / durée de la vague) ; mémoire GPU (sysfs, VRAM + GTT) avant et pic.
Lecture attendue avec `parallel = 1` : les requêtes font la queue — le premier jeton de la k-ième requête ≈ k × durée d'une
requête, le débit agrégé reste celui d'une seule. Le banc le mesure au lieu de le supposer.

Usage (hors bac à sable, GPU et boucle locale) :
  python3 evals/concurrency_bench.py --models gpt-oss-20b qwen3.6-35b-a3b --levels 1 2 4 --repeat 2 > var/reports/jour19-concurrence.json
"""
import argparse
import json
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.config import Config  # noqa: E402
from fygo.intel.bench import timed_stream  # noqa: E402

PROMPT = "Explique en cinq phrases le principe du cache clé-valeur (KV cache) dans un modèle de langage."
MAX_TOKENS = 400


def gpu_used() -> int | None:
    tot = 0
    for card in Path("/sys/class/drm").glob("card[0-9]"):
        for k in ("vram", "gtt"):
            f = card / f"device/mem_info_{k}_used"
            if f.exists():
                tot += int(f.read_text())
    return tot or None


def wave(base, key, model, n) -> dict:
    """N requêtes simultanées ; `model` peut être une liste (une requête par modèle, mode --mix)."""
    targets = model if isinstance(model, list) else [model] * n
    n = len(targets)
    res, peak, stop = [None] * n, [gpu_used() or 0], threading.Event()

    def one(i):
        try:
            r = timed_stream(base, key, targets[i], PROMPT, MAX_TOKENS)
            r["modele"] = targets[i]
            r.pop("texte", None)
            res[i] = r
        except Exception as e:                       # noqa: BLE001 — une requête en échec est comptée, pas masquée
            res[i] = {"erreur": f"{type(e).__name__}: {str(e)[:120]}"}

    def sample():
        while not stop.wait(0.25):
            peak[0] = max(peak[0], gpu_used() or 0)

    s = threading.Thread(target=sample, daemon=True)
    s.start()
    t0 = time.time()
    th = [threading.Thread(target=one, args=(i,)) for i in range(n)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    dur = time.time() - t0
    stop.set()
    toks = sum((r or {}).get("jetons") or 0 for r in res)
    return {"n": n, "duree_vague_s": round(dur, 2), "debit_agrege_tps": round(toks / dur, 1) if dur else None,
            "pic_gpu_gio": round(peak[0] / 2**30, 2), "requetes": res}


def med(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.median(xs), 2) if xs else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--levels", nargs="+", type=int, default=[1, 2, 4])
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("--mix", action="store_true", help="en plus : une requête vers CHAQUE modèle en même temps (processus distincts "
                    "du routeur), à comparer à N=2 sur un seul modèle")
    a = ap.parse_args()
    cfg = Config()
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "consigne": PROMPT, "max_tokens": MAX_TOKENS,
           "parallel_fygo_toml": cfg.get("llm.parallel", None), "modeles": {}}
    for m in a.models:
        base, key = cfg.endpoint(cfg.models()[m].endpoint)
        timed_stream(base, key, m, "Bonjour.", 8)          # préchauffage (chargement éventuel), non compté
        avant = gpu_used()
        lv = {}
        for n in a.levels:
            waves = [wave(base, key, m, n) for _ in range(a.repeat)]
            reqs = [r for w in waves for r in w["requetes"] if r]
            lv[str(n)] = {"vagues": waves,
                          "synthese": {"premier_jeton_median_s": med([r.get("ttft_s") for r in reqs]),
                                       "premier_jeton_max_s": max([r.get("ttft_s") or 0 for r in reqs] or [0]),
                                       "duree_requete_mediane_s": med([r.get("total_s") for r in reqs]),
                                       "debit_par_requete_median_tps": med([r.get("gen_tps") for r in reqs]),
                                       "debit_agrege_median_tps": med([w["debit_agrege_tps"] for w in waves]),
                                       "duree_vague_mediane_s": med([w["duree_vague_s"] for w in waves]),
                                       "erreurs": sum(1 for r in reqs if "erreur" in r)}}
            print(f"{m} N={n}: {lv[str(n)]['synthese']}", file=sys.stderr, flush=True)
        out["modeles"][m] = {"gpu_avant_gio": round((avant or 0) / 2**30, 2), "niveaux": lv}
    if a.mix and len(a.models) >= 2:
        base, key = cfg.endpoint(cfg.models()[a.models[0]].endpoint)
        for m in a.models:                                  # les deux modèles chargés avant de mesurer
            timed_stream(base, key, m, "Bonjour.", 8)
        waves = [wave(base, key, list(a.models), 0) for _ in range(a.repeat)]
        reqs = [r for w in waves for r in w["requetes"] if r]
        out["mix"] = {"modeles": a.models, "vagues": waves, "synthese": {
            "premier_jeton_median_s": med([r.get("ttft_s") for r in reqs]),
            "premier_jeton_max_s": max([r.get("ttft_s") or 0 for r in reqs] or [0]),
            "duree_vague_mediane_s": med([w["duree_vague_s"] for w in waves]),
            "debit_agrege_median_tps": med([w["debit_agrege_tps"] for w in waves]),
            "par_modele_tps": {m: med([r.get("gen_tps") for r in reqs if r.get("modele") == m]) for m in a.models},
            "erreurs": sum(1 for r in reqs if "erreur" in r)}}
        print(f"mix {a.models}: {out['mix']['synthese']}", file=sys.stderr, flush=True)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
