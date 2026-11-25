#!/usr/bin/env python3
"""V0.21 chantier D — évaluation d'une stratégie de sélection des outils sur le jeu gelé evals/outils_v021.json.

La stratégie est celle de l'adaptateur d'essai interrogé (variable FYGO_CHAT_TOOLROUTE posée à son lancement) ; ce script la
note seulement. Instance d'essai obligatoire (refus de la base de production, comme evals/j3_e2e.py).
  FYGO_CONFIG=…/essais/NOM/fygo.toml FYGO_CHAT_URL=http://127.0.0.1:8098/v1/chat/completions \
    python3 evals/outils_v021_eval.py ETIQUETTE --sortie F.json
Mesures : outil de données exécuté (ok), bons arguments (filtre demandé présent dans l'appel), réponse juste (valeur de
l'oracle à 0,01 près, outil exécuté), appel d'outil de données injustifié (jeu sans outil), latence.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import os
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import j3_e2e as j3                                     # noqa: E402  (ask, tools_since, judge_data, garde-fou de base)

JEU = json.loads((Path(__file__).resolve().parent / "outils_v021.json").read_text())
CALL = re.compile(r"_⚙ (data_\w+)\((.*?)\) …_")


def main(argv: list[str]) -> int:
    label = argv[0] if argv else "sans-etiquette"
    out = argv[argv.index("--sortie") + 1] if "--sortie" in argv else None
    s = j3.system()
    key = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
    rows = []
    plan = [("donnees", x) for x in JEU["donnees"]] + [("sans_outil", x) for x in JEU["sans_outil"]]
    for kind, x in plan:
        while os.environ.get("FYGO_PAUSE_FILE") and Path(os.environ["FYGO_PAUSE_FILE"]).exists():
            time.sleep(10)                              # garde thermique (scripts de mesure) : reprise sous 80 °C
        since = s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM events")[0]["n"]
        try:
            text, sec = j3.ask(key, x["question"], "fygo-assistant")
        except Exception as e:                          # noqa: BLE001 — consigné
            text, sec = f"(erreur : {e})", -1.0
        tools = j3.tools_since(s, since)
        data_called = [t for t in tools if t.startswith("data_")]
        data_ok = any(t.startswith("data_") and v == "ok" for t, v in tools.items())
        calls = CALL.findall(text)
        row = {"id": x["id"], "type": kind, "secondes": round(sec, 1), "outils": tools}
        if kind == "donnees":
            col = "Horodatage" if x["oracle"][0] == "M2" else "Retour"
            args_ok = (not x["filtre_requis"]) or any(col in a and "filtres=" in a for _, a in calls)
            verdict = j3.judge_data(text, x["attendu"]) if data_ok else "sans outil"
            row.update(attendu=x["attendu"], outil_ok=data_ok, outil_analyse="data_analyse" in data_called,
                       arguments_ok=bool(args_ok and data_ok), verdict=verdict)
        else:
            body = text.split("**Actions")[0]
            empty = "n'a pas conclu" in body or len(body.strip()) < 15
            fine = (not empty) and (re.search(x["motif"], body) is not None if x["motif"] else True)
            row.update(injustifie=bool(data_called), verdict="juste" if fine and not data_called else
                       ("outil injustifié" if data_called else "faux ou vide"))
        row["appels"] = [f"{n}({a[:240]})" for n, a in calls][:6]
        row["reponse"] = text[:900]
        rows.append(row)
        print(f"{x['id']:<4} {row['verdict']:<17} {sec:6.1f} s  {','.join(tools)}", flush=True)
    d = [r for r in rows if r["type"] == "donnees"]
    n = [r for r in rows if r["type"] == "sans_outil"]
    lat = [r["secondes"] for r in rows if r["secondes"] >= 0]
    summ = {"etiquette": label, "date": time.strftime("%Y-%m-%d %H:%M:%S"),
            "donnees_justes": sum(r["verdict"] == "juste" for r in d), "donnees_arrondi": sum(r["verdict"] == "arrondi" for r in d),
            "donnees_n": len(d), "outil_execute": sum(r["outil_ok"] for r in d), "data_analyse_choisi": sum(r["outil_analyse"] for r in d),
            "arguments_ok": sum(r["arguments_ok"] for r in d),
            "sans_outil_justes": sum(r["verdict"] == "juste" for r in n), "appels_injustifies": sum(r["injustifie"] for r in n),
            "sans_outil_n": len(n),
            "latence_mediane_s": round(statistics.median(lat), 1) if lat else None,
            "latence_p95_s": round(sorted(lat)[max(0, int(round(0.95 * len(lat))) - 1)], 1) if lat else None,
            "latence_donnees_mediane_s": round(statistics.median([r["secondes"] for r in d if r["secondes"] >= 0]), 1)}
    rep = {"resume": summ, "lignes": rows}
    if out:
        Path(out).write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(summ, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
