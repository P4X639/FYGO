#!/usr/bin/env python3
"""Campagne d'arrêts brutaux RÉELS (SIGKILL) sur des processus `fygo mission` (V0.11), modèle simulé.

  python3 scripts/sigkill_missions.py --racine ~/experiments/fygo-v011-missions-var --repetitions 20
  python3 scripts/sigkill_missions.py --racine … --code /chemin/vers/un/clone   # même essai d'écriture sur un autre code (avant/après)

Chaque essai a son propre dossier (configuration, base, espaces de travail) sous --racine ; le var de production est refusé.
Résultat : <racine>/sigkill-<horodatage>.json et un résumé sur la sortie standard.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import sigkill_harness as H  # noqa: E402
from tests.fake import FakeLLM  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--racine", required=True)
    ap.add_argument("--repetitions", type=int, default=10)
    ap.add_argument("--taille-mio", type=int, default=48)
    ap.add_argument("--code", help="autre arborescence de code (écriture seulement, sans reprise) : comparaison avant / après")
    a = ap.parse_args()
    racine = Path(a.racine).expanduser().resolve()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run = racine / f"essai-{stamp}"
    out = []
    t0 = time.time()
    for i in range(a.repetitions):
        if a.code:
            out.append(H.scenario_write(run / f"ecriture-{i}", FakeLLM, size=a.taille_mio * 2**20, resume=False, code_root=Path(a.code)))
        else:
            out.append(H.scenario_write(run / f"ecriture-{i}", FakeLLM, size=a.taille_mio * 2**20))
            out.append(H.scenario_llm_wait(run / f"attente-{i}", FakeLLM))
            out.append(H.scenario_py_run(run / f"pyrun-{i}", FakeLLM))
            out.append(H.scenario_between_steps(run / f"etapes-{i}", FakeLLM))
        print(json.dumps(out[-1], ensure_ascii=False), flush=True)
    summary = {}
    for r in out:
        s = summary.setdefault(r["scenario"], {"essais": 0, "tues": 0, "fichier": {}, "statut_final": {}, "confirmation_exigee": 0,
                                               "tailles_ok": 0, "temporaires_laisses": 0, "reprise_s_max": 0})
        s["essais"] += 1
        s["tues"] += bool(r.get("tue"))
        if "fichier" in r:
            k = "PARTIEL" if r["fichier"].startswith("PARTIEL") else r["fichier"]
            s["fichier"][k] = s["fichier"].get(k, 0) + 1
            s["temporaires_laisses"] += r.get("temporaires", 0)
        if "statut_final" in r:
            s["statut_final"][r["statut_final"]] = s["statut_final"].get(r["statut_final"], 0) + 1
            s["confirmation_exigee"] += bool(r.get("confirmation_exigee"))
            s["tailles_ok"] += bool(r.get("tailles_ok"))
            s["reprise_s_max"] = max(s["reprise_s_max"], r.get("reprise_s", 0))
    rep = {"date": stamp, "code": a.code or str(ROOT), "repetitions": a.repetitions, "duree_s": round(time.time() - t0, 1),
           "resume": summary, "essais": out}
    (racine / f"sigkill-{stamp}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
