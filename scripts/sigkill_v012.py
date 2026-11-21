#!/usr/bin/env python3
"""Campagne d'arrêts brutaux RÉELS V0.12 (SIGKILL) : avant une action, pendant une écriture, après une action et avant son
enregistrement (écriture, code), pendant l'exécution de code, pendant une recherche et une indexation documentaires,
pendant une demande de confirmation (plan). Modèle simulé, dossier d'essai isolé.

  python3 scripts/sigkill_v012.py --racine ~/experiments/fygo-v012-missions-var --repetitions 20
  python3 scripts/sigkill_v012.py --racine … --code ~/experiments/fygo-v012-avant --seulement kb_ajout,kb_remplacement
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import sigkill_harness as H  # noqa: E402
from tests import sigkill_v012 as V  # noqa: E402
from tests.fake import FakeLLM  # noqa: E402

ALL = {**V.SCENARIOS, "pendant_ecriture": lambda b, f: H.scenario_write(b, f, size=16 * 2**20),
       "pendant_code": H.scenario_py_run}
OK = {  # critère de réussite de chaque essai
    "avant_action": lambda r: r["tue"] and not r["confirmation_exigee"] and r["statut_final"] == "done" and r["tailles_ok"],
    "apres_ecriture": lambda r: r["tue"] and r["bloquee_sans_confirmation"] and r["constat"] == ["effet présent"] and r["non_double"],
    "apres_code": lambda r: r["tue"] and r["bloquee_sans_confirmation"] and r["constat_refuse"] and r["non_double"],
    "kb_search": lambda r: r["tue"] and not r["confirmation_exigee"] and r["statut_final"] == "done" and r["integrite"] == "ok",
    "kb_ajout": lambda r: r["tue"] and r["indexe"] and r["integrite"] == "ok",
    "kb_remplacement": lambda r: r["tue"] and r["ancienne_version_conservee"],
    "confirmation_plan": lambda r: r["tue"] and r["actions_sans_approbation"] == 0 and r["actions_apres_arret_approbation"] == 0 and r["une_seule_fois"],
    "pendant_ecriture": lambda r: r["tue"] and r["fichier"] in ("absent", "complet") and r["confirmation_exigee"] and r["tailles_ok"],
    "pendant_code": lambda r: r["tue"] and not r["groupe_vivant_apres"] and not r["fini_ecrit"] and r["confirmation_exigee"],
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--racine", required=True)
    ap.add_argument("--repetitions", type=int, default=10)
    ap.add_argument("--code", help="autre arborescence de code (kb_ajout, kb_remplacement) : comparaison avant / après")
    ap.add_argument("--seulement", default="", help="scénarios séparés par des virgules")
    a = ap.parse_args()
    racine = Path(a.racine).expanduser().resolve()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run = racine / f"essai-v012-{stamp}"
    names = [n for n in (a.seulement.split(",") if a.seulement else ALL) if n]
    out, t0 = [], time.time()
    for i in range(a.repetitions):
        for n in names:
            t = time.time()
            try:
                r = ALL[n](run / f"{n}-{i}", FakeLLM, code_root=Path(a.code)) if a.code else ALL[n](run / f"{n}-{i}", FakeLLM)
                r["reussi"] = bool(OK[n](r))
            except Exception as e:                       # un essai en panne est un échec, jamais ignoré
                r = {"scenario": n, "reussi": False, "erreur": f"{type(e).__name__}: {e}"[:300]}
            r.update({"cle": n, "essai": i, "duree_s": round(time.time() - t, 2)})
            out.append(r)
            print(json.dumps(r, ensure_ascii=False), flush=True)
    summary = {}
    for r in out:
        s = summary.setdefault(r["cle"], {"essais": 0, "tues": 0, "reussis": 0, "duree_max_s": 0})
        s["essais"] += 1
        s["tues"] += bool(r.get("tue"))
        s["reussis"] += r["reussi"]
        s["duree_max_s"] = max(s["duree_max_s"], r["duree_s"])
    rep = {"date": stamp, "code": a.code or str(ROOT), "repetitions": a.repetitions, "duree_s": round(time.time() - t0, 1),
           "resume": summary, "essais": out}
    racine.mkdir(parents=True, exist_ok=True)
    (racine / f"sigkill-v012-{stamp}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if all(r["reussi"] for r in out) else 1


if __name__ == "__main__":
    raise SystemExit(main())
