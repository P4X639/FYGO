#!/usr/bin/env python3
"""Démonstration de bout en bout (19/11) d'une mission RÉELLE : analyse d'un petit jeu de données local, résultat produit,
suivi dans le tableau de bord, arrêt brutal (SIGKILL) pendant l'étape 2, reprise contrôlée.

Déroulé :
  1. instance d'essai du tableau de bord (code candidat) sur 127.0.0.1:8089 — la production :8090 n'est pas touchée ;
  2. `fygo mission --data evals/docspace_demo "…"` (vrai modèle local, données copiées dans l'espace de travail avec leur
     manifeste SHA-256 ; aucun code du dossier exécuté) ;
  3. le tableau de bord est lu (/api/dashboard, section Exploitation) à chaque phase ;
  4. SIGKILL au groupe de processus dès la première action à effet de l'étape 2 (intention journalisée) ;
  5. `--resume` → suspendue (actions à confirmer, fichiers modifiés) ; vérification « humaine » simulée : le script contrôle
     l'espace de travail ; `--resume --confirm` → reprise ;
  6. contrôle indépendant du résultat : chiffre d'affaires recalculé ici à partir du CSV et comparé à resultats.json.
Usage (hors bac à sable, fygo-llm actif) : python3 scripts/demo-mission-e2e.py > var/reports/jour19-demo-e2e.json
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import csv
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "var" / "fygo.db"
DATA = ROOT / "evals" / "docspace_demo"
PORT = 8089
GOAL = ("Analyse le jeu de données de ventes fourni dans le dossier donnees/ de l'espace de travail, en deux étapes confiées "
        "chacune au rôle developer. Étape 1 : avec py_run, lis donnees/ventes.csv (colonnes mois, region, produit, unites, "
        "prix_unitaire), calcule le chiffre d'affaires (unites × prix_unitaire) total, par mois et par région, et écris ces "
        "nombres dans resultats.json (clés total, par_mois, par_region). Étape 2 : écris rapport.md en français (150 mots au "
        "plus) qui reprend exactement les nombres de resultats.json et nomme la région au plus fort chiffre d'affaires. "
        "N'exécute aucun fichier .py du dossier donnees/.")
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def q(sql, *a):
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, a)]
    finally:
        c.close()


def wait(pred, timeout=1200):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = pred()
        if r:
            return r
        time.sleep(0.2)
    raise SystemExit("délai dépassé")


def dash(mid):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/dashboard", timeout=60) as r:
        o = json.load(r)["operations"]
    m = next((x for x in o["missions"] if x["id"] == mid), None)
    return {k: m[k] for k in ("statut", "processus", "etapes_validees", "etapes_prevues", "reprises", "reprises_bloquees",
                              "actions_a_confirmer")} if m else None


def fygo(*args, timeout=1800):
    r = subprocess.run([sys.executable, "-m", "fygo", "mission", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"brut": r.stdout[-800:], "err": r.stderr[-800:]}


def expected():
    tot, mois, reg = 0.0, {}, {}
    with open(DATA / "ventes.csv") as f:
        for row in csv.DictReader(f):
            v = int(row["unites"]) * float(row["prix_unitaire"])
            tot += v
            mois[row["mois"]] = mois.get(row["mois"], 0) + v
            reg[row["region"]] = reg.get(row["region"], 0) + v
    return {"total": round(tot, 2), "par_mois": mois, "par_region": reg}


def main():
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "phases": []}
    ui = subprocess.Popen([sys.executable, "-c", f"from fygo.system import System; from fygo.web import make_server; "
                           f"make_server(System(), port={PORT}).serve_forever()"], cwd=ROOT, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        wait(lambda: subprocess.run(["curl", "-s", "-o", "/dev/null", "-m", "2", f"http://127.0.0.1:{PORT}/api/status"]).returncode == 0, 60)
        before = q("SELECT COALESCE(MAX(id),0) AS n FROM missions")[0]["n"]
        t0 = time.time()
        p = subprocess.Popen([sys.executable, "-m", "fygo", "mission", "--data", str(DATA), GOAL], cwd=ROOT,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        mid = wait(lambda: (q("SELECT id FROM missions WHERE id>? ORDER BY id LIMIT 1", before) or [{}])[0].get("id"))
        out["mission"] = mid
        plan = json.loads(wait(lambda: q("SELECT data FROM events WHERE mission_id=? AND kind='plan'", mid))[0]["data"])["steps"]
        out["plan"] = [(s["role"], s["task"][:160]) for s in plan]
        log(f"mission {mid} : {len(plan)} étape(s)")
        out["phases"].append({"phase": "en cours (plan établi)", "s": round(time.time() - t0, 1), "tableau_de_bord": dash(mid)})
        if len(plan) < 2:
            p.wait()
            out["echec"] = "plan à une seule étape : arrêt pendant l'étape 2 impossible"
            return out

        def action_in_step2():
            st = q("SELECT MAX(id) AS n FROM events WHERE mission_id=? AND kind='step_begin' AND json_extract(data,'$.n')=2", mid)[0]["n"]
            return st and q("SELECT id, data FROM events WHERE mission_id=? AND kind='tool_intent' AND id>?", mid, st)
        hit = wait(action_in_step2)
        out["phases"].append({"phase": "étape 2 commencée, action à effet lancée", "s": round(time.time() - t0, 1),
                              "action": json.loads(hit[0]["data"]), "tableau_de_bord": dash(mid)})
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        log("SIGKILL")
        time.sleep(0.5)
        out["phases"].append({"phase": "après SIGKILL", "s": round(time.time() - t0, 1), "tableau_de_bord": dash(mid),
                              "missions_actives": fygo("--active")})
        r = fygo("--resume", str(mid))
        out["phases"].append({"phase": "reprise sans confirmation", "statut": r.get("status"), "message": r.get("message"),
                              "a_confirmer": r.get("a_confirmer"), "fichiers_modifies": r.get("fichiers_modifies"),
                              "tableau_de_bord": dash(mid)})
        ws = ROOT / "var" / "workspace" / f"mission-{mid}"
        res = ws / "resultats.json"
        check = {"fichiers": sorted(str(x.relative_to(ws)) for x in ws.rglob("*") if x.is_file()),
                 "resultats_json_valide": False}
        try:
            got = json.loads(res.read_text())
            check["resultats_json_valide"] = True
            check["total_conforme"] = abs(float(got.get("total")) - expected()["total"]) < 0.01
        except Exception as e:
            check["erreur"] = f"{type(e).__name__}: {e}"
        out["verification_humaine_simulee"] = check
        if r.get("status") == "suspended":
            r = fygo("--resume", str(mid), "--confirm")
        out["phases"].append({"phase": "reprise confirmée", "statut": r.get("status"), "s": round(time.time() - t0, 1),
                              "tableau_de_bord": dash(mid)})
        exp = expected()
        final = {"attendu": exp}
        try:
            got = json.loads(res.read_text())
            final["obtenu"] = got
            final["total_conforme"] = abs(float(got["total"]) - exp["total"]) < 0.01
            final["par_region_conforme"] = all(abs(float(got["par_region"][k]) - v) < 0.01 for k, v in exp["par_region"].items())
            final["par_mois_conforme"] = all(abs(float(got["par_mois"][k]) - v) < 0.01 for k, v in exp["par_mois"].items())
        except Exception as e:
            final["erreur"] = f"{type(e).__name__}: {e}"
        rap = ws / "rapport.md"
        final["rapport"] = rap.read_text()[:1500] if rap.exists() else None
        top = max(exp["par_region"], key=exp["par_region"].get)
        final["rapport_nomme_region_max"] = bool(final["rapport"]) and top in final["rapport"]
        out["resultat"] = final
        h = fygo("--history", str(mid))
        out["transitions"] = [x.get("to") for x in h.get("chronologie", []) if x["kind"] == "mission_status"]
        out["evenements_cles"] = [x["kind"] for x in h.get("chronologie", []) if x["kind"] in
                                  ("mission_data", "plan", "step_begin", "step", "resume_blocked", "resume_confirmed", "mission_resume", "review", "mission_end")]
        out["ecritures"] = [(json.loads(r_["data"]).get("tool"), json.loads(r_["data"]).get("args", {}).get("path"), r_["kind"])
                            for r_ in q("SELECT kind, data FROM events WHERE mission_id=? AND kind IN ('tool','tool_intent') ORDER BY id", mid)]
        out["duree_s"] = round(time.time() - t0, 1)
        return out
    finally:
        os.killpg(ui.pid, signal.SIGTERM)


if __name__ == "__main__":
    json.dump(main(), sys.stdout, ensure_ascii=False, indent=1, default=str)
