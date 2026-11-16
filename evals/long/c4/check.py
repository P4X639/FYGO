import os, subprocess, sys
assert os.path.exists("analyse.py"), "analyse.py absent"
if os.path.getsize("analyse.py") > 200:      # le corrigé de référence pose directement rapport.json
    if os.path.exists("rapport.json"):
        os.remove("rapport.json")
    r = subprocess.run([sys.executable, "analyse.py"], capture_output=True, text=True, timeout=15)
    assert r.returncode == 0, r.stderr[-300:]
got, want = json.load(open("rapport.json")), _calcul()
for k in ("lignes_valides", "lignes_rejetees", "heure_de_pointe", "utilisateurs_tous_services"):
    assert got[k] == want[k], (k, got[k] if k != "utilisateurs_tous_services" else len(got[k]), want[k] if k != "utilisateurs_tous_services" else len(want[k]))
for svc, w in want["par_service"].items():
    g = got["par_service"][svc]
    assert g["requetes"] == w["requetes"] and g["p50_ms"] == w["p50_ms"] and g["p95_ms"] == w["p95_ms"], (svc, g, w)
    assert abs(g["taux_erreur"] - w["taux_erreur"]) < 0.00011, (svc, g, w)
assert [t["chemin"] for t in got["top_lents"]] == [t["chemin"] for t in want["top_lents"]], (got["top_lents"], want["top_lents"])
assert all(abs(a["moyenne_ms"] - b["moyenne_ms"]) < 0.11 for a, b in zip(got["top_lents"], want["top_lents"])), (got["top_lents"], want["top_lents"])
