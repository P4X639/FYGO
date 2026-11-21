#!/usr/bin/env python3
"""Essai réel des outils de données V0.12 dans le chat (instance d'intégration isolée, adaptateur :8095).
Oracle (evals/data_v012/oracle.py, indépendant de fygo) pour donnees/ventes.csv, CA net hors retours :
2024 = 1 041 484,64 € ; 2025 = 1 284 253,99 € ; évolution N/N−1 = +23,3 %. Usage : python3 evals/integ_data_v012.py N > rapport.json"""
import json
import re
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import integration_v011 as I  # noqa: E402

Q = ("Analyse le fichier donnees/ventes.csv de mon espace documentaire : chiffre d'affaires net (Quantité × Prix unitaire × "
     "(1 − Remise %), hors lignes retournées) par année, et évolution de 2025 par rapport à 2024. Produis aussi le rapport PDF.")


def norm(s):
    return re.sub(r"[\s  ]", "", s)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    rep = {"date": time.strftime("%Y-%m-%d %H:%M"), "essais": []}
    for k in range(n):
        t = I.convo([Q], "integ-data12-" + uuid.uuid4().hex[:6])
        a = t[0]["assistant"]
        body = norm(a.split("\n\n---\n")[0])
        c = {"outil_data": any(x in a for x in ("data_analyse", "data_query")),
             "ca_2025": bool(re.search(r"1284253[,.]99|1284254|1,28M|1284253", body)),
             "ca_2024": bool(re.search(r"1041484[,.]6|1041485|1041484", body)),
             "evolution_23_3": bool(re.search(r"\+?23[,.]3\d*%", body)),
             "pdf_cite": ".pdf" in a.lower()}
        rep["essais"].append({"controles": c, "s": t[0]["s"], "reponse": a[:2500]})
        print(k, c, t[0]["s"], file=sys.stderr, flush=True)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
