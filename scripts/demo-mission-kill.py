"""Démonstration RÉELLE des missions persistantes : un vrai processus `fygo mission` (vrai modèle local) est tué par SIGKILL,
puis repris. Deux cas :
  A. arrêt juste après le point de reprise d'une étape → la reprise ne rejoue que la suite ;
  B. arrêt après une écriture d'une étape, avant son point de reprise → reprise suspendue, puis --confirm ;
  C. (19/11) arrêt PENDANT une exécution py_run de l'étape 2 (intention journalisée, résultat jamais journalisé)
     → reprise suspendue grâce à l'intention, puis --confirm.
Usage (hors bac à sable, service fygo-llm actif) : python3 scripts/demo-mission-kill.py A|B|C
Rien d'autre n'est touché : missions dans var/workspace/mission-N, journal dans la base, comme toute mission."""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "var" / "fygo.db"
GOAL = ("Mission de démonstration en deux étapes distinctes, confiées chacune au rôle developer : "
        "étape 1, crée le fichier alpha.txt contenant exactement le mot alpha ; "
        "étape 2, crée le fichier beta.txt contenant exactement le mot beta. Aucune autre action.")


def q(sql, *a):
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, a)]
    finally:
        c.close()


def wait(pred, timeout=600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = pred()
        if r:
            return r
        time.sleep(0.2)
    raise SystemExit("délai dépassé")


GOAL_C = ("Mission de démonstration en deux étapes distinctes, confiées chacune au rôle developer : "
          "étape 1, crée le fichier alpha.txt contenant exactement le mot alpha ; "
          "étape 2, avec un seul appel py_run, exécute ce code exactement : "
          "import time; time.sleep(40); open('fin.txt','w').write('fin') . Aucune autre action.")


def main(case):
    goal = GOAL_C if case == "C" else GOAL
    before = q("SELECT COALESCE(MAX(id),0) AS n FROM missions")[0]["n"]
    p = subprocess.Popen([sys.executable, "-m", "fygo", "mission", goal], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    mid = wait(lambda: (q("SELECT id FROM missions WHERE id>? ORDER BY id LIMIT 1", before) or [{}])[0].get("id"))
    plan = wait(lambda: q("SELECT data FROM events WHERE mission_id=? AND kind='plan'", mid))
    steps = json.loads(plan[0]["data"])["steps"]
    print(f"mission {mid} : {len(steps)} étape(s) planifiée(s) : {[s['role'] for s in steps]}")
    if len(steps) < 2:
        p.wait()
        raise SystemExit("le planificateur n'a prévu qu'une étape : démonstration impossible, relancer")
    if case == "A":
        wait(lambda: q("SELECT id FROM events WHERE mission_id=? AND kind='step'", mid))
        os.killpg(p.pid, signal.SIGKILL)
        print("SIGKILL après le point de reprise de l'étape 1")
    elif case == "C":
        def running_exec():
            st = q("SELECT MAX(id) AS n FROM events WHERE mission_id=? AND kind='step_begin' AND json_extract(data,'$.n')=2", mid)[0]["n"]
            if not st:
                return None
            it = q("SELECT id FROM events WHERE mission_id=? AND kind='tool_intent' AND id>? AND json_extract(data,'$.tool')='py_run'", mid, st)
            return it if it and not q("SELECT id FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.intent')=?", mid, it[0]["id"]) else None
        wait(running_exec)
        time.sleep(3)                                  # py_run en cours (sommeil de 40 s)
        os.killpg(p.pid, signal.SIGKILL)
        print("SIGKILL pendant l'exécution py_run de l'étape 2 (résultat non journalisé)")
    else:
        def write_in_step2():
            if not q("SELECT id FROM events WHERE mission_id=? AND kind='step'", mid):
                return None
            last = q("SELECT MAX(id) AS n FROM events WHERE mission_id=? AND kind='step'", mid)[0]["n"]
            return q("SELECT id FROM events WHERE mission_id=? AND kind='tool' AND id>? AND json_extract(data,'$.risk')='write' "
                     "AND json_extract(data,'$.verdict')='ok'", mid, last)
        wait(write_in_step2)
        os.killpg(p.pid, signal.SIGKILL)
        print("SIGKILL après une écriture de l'étape 2, avant son point de reprise")
    p.wait()
    st = q("SELECT status FROM missions WHERE id=?", mid)[0]["status"]
    tools_before = [(r["kind"], json.loads(r["data"]).get("tool"), json.loads(r["data"]).get("args", {}).get("path")) for r in
                    q("SELECT kind, data FROM events WHERE mission_id=? AND kind IN ('tool','tool_intent') AND json_extract(data,'$.risk') IN ('write','exec') ORDER BY id", mid)]
    print(f"après l'arrêt : statut {st} ; écritures journalisées {tools_before}")
    r = subprocess.run([sys.executable, "-m", "fygo", "mission", "--resume", str(mid)], cwd=ROOT, capture_output=True, text=True, timeout=1800)
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {"brut": r.stdout[-500:], "err": r.stderr[-500:]}
    print("reprise :", out.get("status"), out.get("message", "")[:200])
    print("à confirmer :", [(a.get("tool"), a.get("verdict")) for a in out.get("a_confirmer") or []], "fichiers :", out.get("fichiers_modifies"))
    if case in ("B", "C") and out.get("status") == "suspended":
        ws = ROOT / "var" / "workspace" / f"mission-{mid}"
        print("vérification humaine simulée de l'espace :", sorted(x.name for x in ws.iterdir() if not x.name.startswith(".")))
        r = subprocess.run([sys.executable, "-m", "fygo", "mission", "--resume", str(mid), "--confirm"], cwd=ROOT, capture_output=True, text=True, timeout=1800)
        out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {"brut": r.stdout[-500:]}
        print("reprise confirmée :", out.get("status"))
    writes = [json.loads(r["data"]).get("args", {}).get("path") for r in q("SELECT data FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.risk')='write'", mid)]
    trans = [json.loads(r["data"])["to"] for r in q("SELECT data FROM events WHERE mission_id=? AND kind='mission_status' ORDER BY id", mid)]
    ws = ROOT / "var" / "workspace" / f"mission-{mid}"
    files = {x.name: x.read_text()[:40] for x in ws.iterdir() if x.is_file() and not x.name.startswith(".")}
    print(json.dumps({"mission": mid, "cas": case, "transitions": trans, "ecritures": writes, "fichiers": files}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "A")
