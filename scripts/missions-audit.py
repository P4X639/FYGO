#!/usr/bin/env python3
"""Audit des missions et réévaluation avec les critères de sortie V0.19 — LECTURE SEULE.

    python3 scripts/missions-audit.py --db var/fygo.db [--workspaces var/workspace] [--json sortie.json]

La base est ouverte en `mode=ro` puis copiée (API de sauvegarde SQLite) dans un fichier temporaire : tous les calculs se
font sur la copie, qui est supprimée à la fin. Les espaces de travail sont seulement lus (existence, taille, contenu des
livrables nommés). Aucun service n'est joint, aucun verrou de mission n'est sondé.

Pour chaque mission : statut, durée (début → fin déclarée), étapes prévues / validées / en échec, incidents journalisés,
livrables, preuves ; classement des problèmes historiques ; statut qu'auraient donné les critères de sortie
(fygo/sortie.py) — une mission « done » qui ne les satisfait pas aurait été « needs_review ».
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fygo.idempotence import guarded  # noqa: E402
from fygo.sortie import FAILED_STEP, criteres  # noqa: E402


class RoStore:
    def __init__(self, c):
        self.c = c

    def rows(self, sql, args=()):
        return [dict(r) for r in self.c.execute(sql, args)]


def audit(db: Path, workspaces: Path | None) -> dict:
    src = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        dst = sqlite3.connect(tmp)
        src.backup(dst)                                   # copie cohérente ; la base d'origine n'est plus lue ensuite
        src.close()
        dst.row_factory = sqlite3.Row
        st = RoStore(dst)
        out = [one(st, m, workspaces) for m in st.rows("SELECT id, ts, goal, status FROM missions ORDER BY id")]
        dst.close()
    finally:
        os.unlink(tmp)
    cats = Counter(p for m in out for p in m["problemes"])
    change = [m for m in out if m["statut_reevalue"] != m["statut"]]
    return {"missions": out, "par_statut": dict(Counter(m["statut"] for m in out)), "problemes": dict(cats),
            "changements": [{"id": m["id"], "de": m["statut"], "vers": m["statut_reevalue"], "raisons": m["criteres"]["manques"]}
                            for m in change],
            "par_statut_reevalue": dict(Counter(m["statut_reevalue"] for m in out))}


def one(st: RoStore, m: dict, workspaces: Path | None) -> dict:
    mid = m["id"]
    ev = [{**e, "data": json.loads(e["data"])} for e in st.rows("SELECT id, ts, kind, actor, data FROM events WHERE mission_id=? ORDER BY id", (mid,))]
    k = Counter(e["kind"] for e in ev)
    first = lambda kind: next((e for e in ev if e["kind"] == kind), None)
    start, end = first("mission_start"), next((e for e in reversed(ev) if e["kind"] == "mission_end"), None)
    t0 = (start or (ev[0] if ev else None) or {}).get("ts") or m["ts"]
    duree = round(end["ts"] - t0) if end else None
    after_end = Counter(e["kind"] for e in ev if end and e["id"] > end["id"])
    plan = next((e["data"] for e in reversed(ev) if e["kind"] == "plan"), None)
    steps = [e["data"] for e in ev if e["kind"] == "step"]
    failed = sorted({s.get("n") for s in steps if str(s.get("result", "")).startswith(FAILED_STEP)}, key=str)
    tools = [e["data"] for e in ev if e["kind"] == "tool"]
    eff = Counter((t.get("tool"), json.dumps(t.get("args") or {}, sort_keys=True)) for t in tools
                  if guarded(t.get("tool") or "") and t.get("verdict") == "ok")
    repeated = {f"{a}": n for (a, _), n in eff.items() if n > 1}
    ws = Path((start or {}).get("data", {}).get("workspace") or "") if start and start["data"].get("workspace") else \
        (workspaces / f"mission-{mid}" if workspaces else None)
    if ws is not None and workspaces is not None and not ws.is_dir() and (workspaces / f"mission-{mid}").is_dir():
        ws = workspaces / f"mission-{mid}"
    crit = criteres(st, mid, m["goal"], ws if ws and ws.is_dir() else None)
    resumes = k["mission_resume"]
    probs = []
    if resumes or m["status"] in ("running", "pending"):
        probs.append("interrompue")
    if resumes and not k["step_begin"]:
        probs.append("reprise_non_verifiable")             # reprise avant le journal de début d'étape (V0.10) : effets inconnus
    if repeated:
        probs.append("actions_repetees")
    res_ids = [e["id"] for e in ev if e["kind"] == "mission_resume"]
    replayed = []
    for r in res_ids:                                     # action à effet, identique, exécutée avant ET après une reprise
        before = {(e["data"].get("tool"), json.dumps(e["data"].get("args") or {}, sort_keys=True)) for e in ev
                  if e["kind"] == "tool" and e["id"] < r and guarded(e["data"].get("tool") or "") and e["data"].get("verdict") == "ok"}
        replayed += sorted({e["data"].get("tool") for e in ev if e["kind"] == "tool" and e["id"] > r and e["data"].get("verdict") == "ok"
                            and (e["data"].get("tool"), json.dumps(e["data"].get("args") or {}, sort_keys=True)) in before})
    if replayed:
        probs.append("reprise_rejouant_une_action")
    if m["status"] == "done" and (failed or not (crit["criteres"]["controles"]["ok"]) or k["error"]):
        probs.append("terminee_malgre_erreurs")
    if m["status"] == "done" and (k["checks"] == 0 or crit["criteres"]["livrables"]["ok"] is False):
        probs.append("sortie_sans_preuve")
    if m["status"] in ("running", "pending"):
        probs.append("processus_actif")
    # après la fin : contrôles et vérifications a posteriori (fygo mission --verify, avec appels au modèle), correctif
    # d'une mission sur dépôt, reclassement humain — attendus ; toute autre activité serait anormale
    if any(x not in ("checks", "mission_reclassified", "mission_notice", "claims", "patch", "llm") for x in after_end):
        probs.append("activite_apres_fin")
    if m["status"] == "failed":
        probs.append("echec_explicite")
    if m["status"] == "done" and "annulation" in crit["criteres"]:
        probs.append("terminee_malgre_annulation")
    re_st = m["status"] if m["status"] != "done" or crit["ok"] else "cancelled" if "annulation" in crit["criteres"] else "needs_review"
    return {"id": mid, "statut": m["status"], "objectif": m["goal"][:80].replace("\n", " "), "duree_s": duree,
            "etapes_prevues": len(plan.get("steps") or []) if plan else None, "etapes_validees": len({s.get("n") for s in steps}),
            "etapes_en_echec": failed, "appels_outils": len(tools), "outils_en_erreur": sum(t.get("verdict") == "error" for t in tools),
            "incidents": {x: k[x] for x in ("error", "step_retry", "step_timeout", "loop_detected", "mission_resume", "resume_blocked",
                                            "repair", "failed_steps", "mission_reclassified", "cancel_requested") if k[x]},
            "apres_fin": dict(after_end), "actions_repetees": repeated, "rejouees_apres_reprise": replayed,
            "preuves": {"controles": k["checks"], "relecture": k["review"], "plan": bool(plan),
                        "espace": str(ws) if ws and ws.is_dir() else None},
            "reclassement": [e["data"] for e in ev if e["kind"] == "mission_reclassified"],
            "problemes": probs, "criteres": crit, "statut_reevalue": re_st}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--workspaces", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    r = audit(a.db, a.workspaces)
    if a.json:
        a.json.write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str))
    print(f"{'id':>3} {'statut':<13} {'durée':>7} {'étapes':>7} {'échec':>6} {'outils':>6}  {'réévalué':<13} problèmes")
    for m in r["missions"]:
        et = f"{m['etapes_validees']}/{m['etapes_prevues'] if m['etapes_prevues'] is not None else '-'}"
        print(f"{m['id']:>3} {m['statut']:<13} {str(m['duree_s'] if m['duree_s'] is not None else '-'):>7} {et:>7} "
              f"{len(m['etapes_en_echec']):>6} {m['appels_outils']:>6}  {m['statut_reevalue']:<13} {', '.join(m['problemes'])}")
    print("\npar statut :", r["par_statut"], "\nréévalué :", r["par_statut_reevalue"], "\nproblèmes :", r["problemes"])
    for c in r["changements"]:
        print(f"  mission {c['id']} : {c['de']} -> {c['vers']} : {' | '.join(c['raisons'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
