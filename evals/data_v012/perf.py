#!/usr/bin/env python3
"""Mesure temps / mémoire de `data_analyse` sur le fichier volumineux (V0.12), et justesse contre l'oracle.

Usage : python3 evals/data_v012/perf.py DOSSIER [N] [--ecrire]
    DOSSIER : dossier de travail (le fichier, ≈ 49 Mo pour 520 000 lignes, y est généré s'il manque ; NON versionné)
    --ecrire : écrit aussi les livrables (rapport, CSV, XLSX, PDF) dans DOSSIER/sortie

Chaque mesure tourne dans un processus séparé (RSS maximal = `ru_maxrss` de ce processus). Limites relevées pour la
mesure (`max_lignes` 1 000 000, `max_octets` 200 Mo, délai 900 s) : avec les limites par défaut (200 000 lignes, 50 Mo)
ou celles du chat (100 000 lignes, 20 Mo, 20 s), le fichier est REFUSÉ explicitement (LimitError), ce qui est aussi vérifié.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CA = "ca = [Quantité] * [Prix unitaire] * (1 - defaut([Remise], 0) / 100)"

CHILD = r"""
import json, resource, sys, time
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from fygo import dataanalyse as A, dataset as D
f, out, mode = Path(sys.argv[2]), sys.argv[3], sys.argv[4]
lim = {"defaut": D.Limits(), "chat": D.Limits(max_octets=20 * 2**20, max_lignes=100_000, delai_s=20.0, memoire_mo=0),
       "releve": D.Limits(max_lignes=1_000_000, max_octets=200 * 2**20, delai_s=900)}[mode]
t = time.time()
try:
    s = A.analyse(str(f), out if out != "-" else None, [f.parent], lim, mesure=sys.argv[5], dimensions=["Région", "Catégorie"],
                  periode="Date", dedoublonner=True, ecrire=out != "-")
    j = s["journal"]
    tot = next(e for e in j["calculs"] if e["libelle"].startswith("Total"))
    an = next((e for e in j["calculs"] if e["libelle"].endswith("annuel")), {"valeurs_cles": []})   # absent avant la V0.12
    reg = next(e for e in j["calculs"] if e["libelle"].endswith("par Région (classement)"))
    r = {"ok": True, "total": tot["valeurs_cles"]["somme(ca)"], "compte": tot["valeurs_cles"]["compte(ca)"],
         "lignes": tot["lignes"]["fichier"], "par_region": {x["valeur"]: x["somme"] for x in reg["valeurs_cles"]},
         "par_annee": {x["annee"]: x["somme"] for x in an["valeurs_cles"]}, "fichiers": s.get("fichiers", [])}
except D.DataError as e:
    r = {"ok": False, "refus": f"{type(e).__name__} : {e}"}
r.update(secondes=round(time.time() - t, 1), rss_max_mo=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
print(json.dumps(r, ensure_ascii=False))
"""


def child(f: Path, out: str, mode: str) -> dict:
    p = subprocess.run([sys.executable, "-c", CHILD, str(REPO), str(f), out, mode, CA], capture_output=True, text=True,
                       timeout=1200)
    if p.returncode:
        return {"ok": False, "erreur": p.stderr[-500:]}
    return json.loads(p.stdout.strip().splitlines()[-1])


def main(argv: list[str]) -> int:
    folder = Path(argv[1])
    n = int(argv[2]) if len(argv) > 2 and argv[2].isdigit() else 520_000
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"ventes_volumineux_{n}.csv"
    if not f.exists():
        subprocess.run([sys.executable, str(HERE / "generer.py"), "--volumineux", str(f), str(n)], check=True)
    oracle = json.loads(subprocess.run([sys.executable, str(HERE / "oracle.py"), "--volumineux", str(f)], check=True,
                                       capture_output=True, text=True).stdout)
    res = {"fichier": f.name, "octets": f.stat().st_size, "lignes": n}
    for mode in ("chat", "defaut"):
        res[mode] = child(f, "-", mode)
    out = str(folder / "sortie") if "--ecrire" in argv else "-"
    r = child(f, out, "releve")
    if r.get("ok"):
        r["juste"] = {"total": abs(r["total"] - oracle["total"]) < 0.01, "compte": r["compte"] == oracle["compte_mesure"],
                      "par_region": all(abs(r["par_region"][k] - v) < 0.01 for k, v in oracle["par_dimension"]["Région"].items()),
                      "par_annee": all(abs(r["par_annee"].get(k, 0) - v) < 0.01 for k, v in oracle["par_annee"].items())}
    res["releve"] = r
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if r.get("ok") and all(r["juste"].values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
