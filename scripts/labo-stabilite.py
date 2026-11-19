#!/usr/bin/env python3
"""Banc COURT de stabilité (laboratoire de modèles, V0.9) : R répétitions d'une même consigne par modèle DÉJÀ CHARGÉ.

N'installe, ne télécharge ni ne charge rien : un modèle non chargé (état du routeur `GET /models`) est sauté et noté.
Mesure par répétition : premier jeton, débit de génération, durée ; mémoire GPU (sysfs VRAM + GTT) avant / après.
À lancer sous `flock ~/experiments/.gpu-bench.lock` (un banc à la fois), hors bac à sable (boucle locale) :
  FYGO_KEY_FILE_LOCAL=~/workspace/fygo-os/var/llm-api-key python3 scripts/labo-stabilite.py --models gpt-oss-20b qwen3.6-35b-a3b
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from evals.concurrency_bench import gpu_used  # noqa: E402
from fygo.config import Config  # noqa: E402
from fygo.intel.bench import timed_stream  # noqa: E402
from fygo.route import router_state  # noqa: E402

PROMPT = "Explique en cinq phrases le principe du cache clé-valeur (KV cache) dans un modèle de langage."


def st(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    if not xs:
        return None
    m = statistics.mean(xs)
    return {"n": len(xs), "mediane": round(statistics.median(xs), 3), "min": round(min(xs), 3), "max": round(max(xs), 3),
            "cv_pct": round(100 * statistics.pstdev(xs) / m, 1) if m and len(xs) > 1 else 0.0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--max-tokens", type=int, default=256)
    a = ap.parse_args()
    cfg = Config()
    state = router_state(cfg, timeout=3)
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "ts": time.time(), "consigne": PROMPT, "max_tokens": a.max_tokens,
           "repetitions": a.repeat, "nature": "mesure locale (banc court, llama-server de production)", "modeles": {}}
    for m in a.models:
        etat = (state.get(m) or {}).get("etat")
        if etat != "loaded":
            out["modeles"][m] = {"saute": f"non chargé ({etat}) : aucun chargement par ce banc"}
            continue
        base, key = cfg.endpoint(cfg.models()[m].endpoint)
        timed_stream(base, key, m, "Bonjour.", 8)           # préchauffage (réveil éventuel), non compté
        g0 = gpu_used()
        reps = []
        for _ in range(a.repeat):
            r = timed_stream(base, key, m, PROMPT, a.max_tokens)
            r.pop("texte", None)
            reps.append(r)
        out["modeles"][m] = {"repetitions": reps, "gpu_avant_gio": round((g0 or 0) / 2**30, 2),
                             "gpu_apres_gio": round((gpu_used() or 0) / 2**30, 2),
                             "generation_tps": st([r.get("gen_tps") for r in reps]),
                             "premier_jeton_s": st([r.get("ttft_s") for r in reps]),
                             "duree_s": st([r.get("total_s") for r in reps])}
        print(m, out["modeles"][m]["generation_tps"], out["modeles"][m]["premier_jeton_s"], file=sys.stderr, flush=True)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
