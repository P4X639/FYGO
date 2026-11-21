"""Campagne SIGKILL V0.12 : arrêts brutaux RÉELS à des moments précis (tests/sigkill_launch.py retient le processus au
point visé), puis reprise par le code réel. Modèle simulé ; dossier d'essai isolé (jamais le var de production).

Moments : avant une action ; APRÈS une action mais AVANT son enregistrement (fenêtre critique, écriture et exécution de
code) ; pendant une recherche documentaire (kb_search) ; pendant une indexation (`fygo kb add` : nouveau document,
remplacement) ; pendant une demande de confirmation (plan présenté, approbation en cours). Les moments « pendant une
écriture » et « pendant py_run » sont ceux de tests/sigkill_harness.py (V0.11), repris par la campagne.
"""
from __future__ import annotations

import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from tests import sigkill_harness as H

ROOT = Path(__file__).resolve().parent.parent
LAUNCH = ROOT / "tests" / "sigkill_launch.py"


def config(base: Path, url: str) -> Path:
    cfg = H.write_config(base, url)
    t = cfg.read_text().replace('reviewer = ["read"]\n', 'reviewer = ["read"]\nlibrarian = ["read", "kb"]\n', 1)
    cfg.write_text(t + "\n[knowledge]\nrerank = false\n")
    return cfg


class Resp:
    """Modèle simulé : plan fixe, relecteur favorable ; tout autre rôle suit `act(task, tour)`."""

    def __init__(self, steps, act):
        self.steps, self.act = steps, act

    def __call__(self, p):
        sysmsg = p["messages"][0]["content"]
        if "planificateur" in sysmsg:
            return {"content": json.dumps(self.steps)}
        if "relecteur" in sysmsg:
            return {"content": "VERDICT: OK"}
        turn = sum(1 for m in p["messages"] if m["role"] == "tool")
        return self.act(p["messages"][1]["content"], turn)


def launch_and_kill(cfg: Path, argv: list[str], hook: dict, marker: Path, timeout: float = 60, code_root: Path = ROOT,
                    log: Path | None = None) -> dict:
    """Lance `fygo <argv>` par le lanceur, attend le repère (point atteint), SIGKILL sur le groupe de processus."""
    env = {**os.environ, "FYGO_CONFIG": str(cfg), "FYGO_PROFILE": "cpu", "PYTHONDONTWRITEBYTECODE": "1",
           "FYGO_SIGKILL_MARKER": str(marker), "FYGO_CODE_ROOT": str(code_root), **hook}
    env.pop("INVOCATION_ID", None)
    if marker.exists():
        marker.unlink()
    out = open(log, "ab") if log else subprocess.DEVNULL
    t0 = time.time()
    p = subprocess.Popen([sys.executable, str(LAUNCH), *argv], cwd=code_root, env=env, stdout=out, stderr=out, start_new_session=True)
    try:
        while time.time() - t0 < timeout:
            if p.poll() is not None:
                return {"tue": False, "code": p.returncode, "raison": "processus fini avant le point d'arrêt"}
            if marker.exists():
                break
            time.sleep(0.005)
        else:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            return {"tue": False, "raison": "point d'arrêt jamais atteint"}
        time.sleep(0.02)
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        return {"tue": True, "code": p.returncode, "point": marker.read_text(), "secondes": round(time.time() - t0, 2)}
    finally:
        if log:
            out.close()


def _sys(cfg: Path):
    from fygo.config import Config
    from fygo.system import System
    return System(Config(cfg))


def _counts(db: Path, mid: int) -> dict:
    q = lambda k: H.db_rows(db, "SELECT COUNT(*) FROM events WHERE mission_id=? AND kind=?", (mid, k))[0][0]
    return {"intentions": q("tool_intent"), "outils": q("tool")}


def _integrity(db: Path) -> str:
    con = sqlite3.connect(str(db))
    try:
        return con.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        con.close()


def _mission(base: Path, fake_cls, steps, act, goal, hook, extra=()) -> tuple:
    fake = fake_cls(Resp(steps, act))
    fake.srv.handle_error = lambda *a: None
    cfg = config(base, fake.url)
    kill = launch_and_kill(cfg, ["mission", *extra, "--", goal], hook, base / "repere", log=base / "mission.log")
    db = base / "var" / "fygo.db"
    mid = (H.db_rows(db, "SELECT MAX(id) FROM missions") or [[None]])[0][0]
    return fake, cfg, db, mid, base / "var" / "workspace" / f"mission-{mid}", kill


APPEND = lambda f: (lambda task, turn: H.tool_call("fs_write", {"path": f, "content": "ligne\n", "append": True}) if turn == 0 else {"content": "fait"})


# ----------------------------------------------------------------------------------------------- scénarios
def before_action(base: Path, fake_cls) -> dict:
    """Arrêt AVANT l'action (décidée par le modèle, ni journalisée ni exécutée) : reprise sans confirmation, action faite une fois."""
    fake, cfg, db, mid, ws, kill = _mission(base, fake_cls, [{"role": "developer", "task": "écrire a.txt"}], APPEND("a.txt"),
                                            "Ajoute une ligne à a.txt.", {"FYGO_SIGKILL_AVANT": "tool_intent:fs_write"})
    try:
        res = {"scenario": "avant une action", **kill, "mission": mid, "fichier_apres_arret": (ws / "a.txt").exists(), **_counts(db, mid)}
        res.update(H._resume(cfg, mid, ws, expect={"a.txt": 6}, confirm_expected=False))
        return res
    finally:
        fake.close()


def after_action_write(base: Path, fake_cls) -> dict:
    """Fenêtre critique : écriture en ajout FAITE, événement « tool » jamais écrit. La reprise reste bloquée ; le constat
    (empreinte attendue observée) permet une décision explicite « constat » ; l'ajout n'est pas doublé."""
    fake, cfg, db, mid, ws, kill = _mission(base, fake_cls, [{"role": "developer", "task": "écrire a.txt"}], APPEND("a.txt"),
                                            "Ajoute une ligne à a.txt.", {"FYGO_SIGKILL_AVANT": "tool:fs_write"})
    try:
        res = {"scenario": "après une écriture, avant son enregistrement", **kill, "mission": mid,
               "contenu_apres_arret": (ws / "a.txt").read_text() if (ws / "a.txt").exists() else None, **_counts(db, mid)}
        s = _sys(cfg)
        try:
            r1 = s.orchestrator.resume(mid)
            eff = r1.get("a_confirmer") or []
            res.update({"bloquee_sans_confirmation": r1["status"] == "suspended",
                        "constat": [e.get("constat", {}).get("etat") for e in eff]})
            r2 = s.orchestrator.resume(mid, confirm=True, interrupted="constat")
            res.update({"statut_final": r2["status"], "contenu_final": (ws / "a.txt").read_text()})
        finally:
            s.store.db.close()
        res["non_double"] = res["contenu_final"] == "ligne\n"
        return res
    finally:
        fake.close()


def after_action_code(base: Path, fake_cls) -> dict:
    """Fenêtre critique pour py_run : effet produit (b.txt), pas de constat possible → « constat » refusé, décision humaine
    explicite « faites » : le code n'est pas réexécuté."""
    code = "open('b.txt','a').write('x\\n')\nprint('ok')\n"
    act = lambda task, turn: H.tool_call("py_run", {"code": code}) if turn == 0 else {"content": "fait"}
    fake, cfg, db, mid, ws, kill = _mission(base, fake_cls, [{"role": "developer", "task": "calcul"}], act,
                                            "Lance le calcul qui ajoute à b.txt.", {"FYGO_SIGKILL_AVANT": "tool:py_run"})
    try:
        res = {"scenario": "après une exécution de code, avant son enregistrement", **kill, "mission": mid,
               "contenu_apres_arret": (ws / "b.txt").read_text() if (ws / "b.txt").exists() else None, **_counts(db, mid)}
        s = _sys(cfg)
        try:
            r1 = s.orchestrator.resume(mid)
            res["bloquee_sans_confirmation"] = r1["status"] == "suspended"
            try:
                s.orchestrator.resume(mid, confirm=True, interrupted="constat")
                res["constat_refuse"] = False
            except ValueError:
                res["constat_refuse"] = True
            r3 = s.orchestrator.resume(mid, confirm=True, interrupted="faites")
            res.update({"statut_final": r3["status"], "contenu_final": (ws / "b.txt").read_text()})
        finally:
            s.store.db.close()
        res["non_double"] = res["contenu_final"] == "x\n"
        return res
    finally:
        fake.close()


def _seed_kb(cfg: Path, base: Path, text: str, name: str = "doc.md") -> Path:
    f = base / "docs" / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    s = _sys(cfg)
    try:
        if "demo" not in s.knowledge.names():
            s.knowledge.create("demo")
        s.knowledge.add("demo", f)
    finally:
        s.store.db.close()
    return f


DOC = "# Rendement\n\nLe rendement mesuré de la ligne A est de 42 unités par heure en régime établi, selon le relevé de novembre.\n"


def during_kb_search(base: Path, fake_cls) -> dict:
    """Arrêt pendant kb_search (lecture, idempotente) : reprise sans confirmation, recherche refaite, base intègre."""
    act = lambda task, turn: H.tool_call("kb_search", {"query": "rendement ligne A"}) if turn == 0 else {"content": "42 unités par heure [demo · doc.md #1/1]"}
    fake = fake_cls(Resp([{"role": "librarian", "task": "chercher le rendement"}], act))
    fake.srv.handle_error = lambda *a: None
    try:
        cfg = config(base, fake.url)
        _seed_kb(cfg, base, DOC)
        kill = launch_and_kill(cfg, ["mission", "--", "Quel est le rendement de la ligne A ?"],
                               {"FYGO_SIGKILL_DANS": "fygo.knowledge.Knowledge.search"}, base / "repere", log=base / "mission.log")
        db = base / "var" / "fygo.db"
        mid = H.db_rows(db, "SELECT MAX(id) FROM missions")[0][0]
        ws = base / "var" / "workspace" / f"mission-{mid}"
        res = {"scenario": "pendant une recherche documentaire", **kill, "mission": mid, **_counts(db, mid)}
        res.update(H._resume(cfg, mid, ws, expect={}, confirm_expected=False))
        res["kb_search_apres"] = H.db_rows(db, "SELECT COUNT(*) FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.tool')='kb_search'", (mid,))[0][0]
        res["integrite"] = _integrity(db)
        return res
    finally:
        fake.close()


def _kb_state(cfg: Path, f: Path) -> dict:
    s = _sys(cfg)
    try:
        d = s.store.rows("SELECT id, sha256 FROM kb_docs WHERE kb='demo' AND source=?", (str(f.resolve()),))
        n = s.store.rows("SELECT COUNT(*) AS n FROM kb_chunks WHERE doc_id=?", (d[0]["id"],))[0]["n"] if d else 0
        return {"documents": len(d), "extraits": n}
    finally:
        s.store.db.close()


def during_kb_add(base: Path, fake_cls, code_root: Path = ROOT) -> dict:
    """Arrêt pendant `fygo kb add` d'un NOUVEAU document, juste avant l'écriture de ses extraits (document déjà inséré) :
    jamais un document sans extrait déclaré ensuite « inchangé »."""
    fake = fake_cls(lambda p: {"content": "ok"})
    fake.srv.handle_error = lambda *a: None
    try:
        cfg = config(base, fake.url)
        _seed_kb(cfg, base, DOC, "autre.md")                      # base existante
        f = base / "docs" / "nouveau.md"
        f.write_text(DOC.replace("ligne A", "ligne B").replace("42", "37"))
        kill = launch_and_kill(cfg, ["kb", "add", "demo", str(f)], {"FYGO_SIGKILL_SQL": "INSERT INTO kb_chunks"}, base / "repere",
                               code_root=code_root, log=base / "kb.log")
        res = {"scenario": "pendant une indexation (nouveau document)", **kill, "apres_arret": _kb_state(cfg, f)}
        # nouvel ajout par le MÊME code que celui qui a été tué (comparaison avant / après)
        env = {**os.environ, "FYGO_CONFIG": str(cfg), "FYGO_PROFILE": "cpu", "PYTHONDONTWRITEBYTECODE": "1"}
        p = subprocess.run([sys.executable, "-m", "fygo", "kb", "add", "demo", str(f)], cwd=code_root, env=env, capture_output=True, text=True, timeout=60)
        try:
            res["nouvel_ajout"] = json.loads(p.stdout)[0]["status"]
        except (ValueError, IndexError, KeyError):
            res["nouvel_ajout"] = (p.stdout or p.stderr)[-200:]
        res["final"] = _kb_state(cfg, f)
        res["integrite"] = _integrity(base / "var" / "fygo.db")
        res["indexe"] = res["final"]["extraits"] > 0
        return res
    finally:
        fake.close()


def during_kb_replace(base: Path, fake_cls, code_root: Path = ROOT) -> dict:
    """Arrêt pendant le calcul des vecteurs d'une NOUVELLE VERSION d'un document : l'ancienne version reste interrogeable."""
    fake = fake_cls(lambda p: {"content": "ok"})
    fake.srv.handle_error = lambda *a: None
    try:
        cfg = config(base, fake.url)
        f = _seed_kb(cfg, base, DOC)
        f.write_text(DOC + "\nMise à jour : 44 unités par heure en décembre.\n")
        kill = launch_and_kill(cfg, ["kb", "add", "demo", str(f)], {"FYGO_SIGKILL_DANS": "fygo.knowledge.Knowledge._embed"},
                               base / "repere", code_root=code_root, log=base / "kb.log")
        st = _kb_state(cfg, f)
        return {"scenario": "pendant une indexation (remplacement)", **kill, "apres_arret": st,
                "ancienne_version_conservee": st["extraits"] > 0, "integrite": _integrity(base / "var" / "fygo.db")}
    finally:
        fake.close()


def during_plan_confirmation(base: Path, fake_cls) -> dict:
    """Arrêt pendant la demande de confirmation du plan (plan présenté, statut pas encore écrit), puis pendant
    l'approbation (approbation journalisée, exécution pas commencée) : aucune action sans approbation, aucune en double."""
    fake, cfg, db, mid, ws, kill = _mission(base, fake_cls, [{"role": "developer", "task": "écrire a.txt"}], APPEND("a.txt"),
                                            "Ajoute une ligne à a.txt.", {"FYGO_SIGKILL_APRES": "plan_pending"}, ["--valider-plan"])
    try:
        res = {"scenario": "pendant une demande de confirmation (plan)", **kill, "mission": mid,
               "statut_apres_arret": H.db_rows(db, "SELECT status FROM missions WHERE id=?", (mid,))[0][0], **_counts(db, mid)}
        s = _sys(cfg)
        try:
            r1 = s.orchestrator.resume(mid)
            fp = (r1.get("plan") or {}).get("empreinte")
            res.update({"sans_approbation": r1["status"], "actions_sans_approbation": _counts(db, mid)["intentions"]})
        finally:
            s.store.db.close()
        kill2 = launch_and_kill(cfg, ["mission", "--resume", str(mid), f"--approuver-plan={fp}"], {"FYGO_SIGKILL_APRES": "plan_approved"},
                                base / "repere2", log=base / "mission.log")
        res.update({"tue_pendant_approbation": kill2["tue"], "actions_apres_arret_approbation": _counts(db, mid)["intentions"]})
        s = _sys(cfg)
        try:
            r3 = s.orchestrator.resume(mid)
            res.update({"statut_final": r3["status"], "contenu_final": (ws / "a.txt").read_text() if (ws / "a.txt").exists() else None})
        finally:
            s.store.db.close()
        res["une_seule_fois"] = res["contenu_final"] == "ligne\n"
        return res
    finally:
        fake.close()


SCENARIOS = {"avant_action": before_action, "apres_ecriture": after_action_write, "apres_code": after_action_code,
             "kb_search": during_kb_search, "kb_ajout": during_kb_add, "kb_remplacement": during_kb_replace,
             "confirmation_plan": during_plan_confirmation}
