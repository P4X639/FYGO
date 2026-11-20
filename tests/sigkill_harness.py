"""Arrêt brutal RÉEL d'un processus de mission (V0.11) : `python -m fygo mission` est lancé dans son propre groupe de
processus, puis tué par SIGKILL (groupe entier : le code exécuté par py_run meurt aussi) à un moment précis — pendant une
écriture de fichier, pendant l'attente du modèle, pendant py_run, entre deux étapes, pendant les contrôles.

Le modèle est simulé (tests/fake.py, servi par le processus qui pilote l'essai) ; tout le reste est le code réel. La
configuration et les données vivent dans un dossier d'essai : jamais le var de production (refus explicite).
Utilisé par tests/test_v011_sigkill.py (unitaire, dossier temporaire) et scripts/sigkill_missions.py (campagne).
"""
from __future__ import annotations

import json
import os
import random
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROD_VAR = Path.home() / "workspace" / "fygo-os" / "var"


def write_config(base: Path, url: str) -> Path:
    base = Path(base).resolve()
    if base == PROD_VAR or PROD_VAR in base.parents or base in PROD_VAR.parents:
        raise SystemExit("refus : le dossier d'essai ne doit pas contenir ni être le var de production")
    models = base / "models"
    models.mkdir(parents=True, exist_ok=True)
    for f in ("small.gguf", "big.gguf", "embed.gguf"):
        (models / f).touch()
    cfg = base / "fygo-essai.toml"
    cfg.write_text(f'''# configuration d'essai SIGKILL (V0.11) — aucune donnée de production
[paths]
data = "{base / 'var'}"
models = "{models}"
experiments = "{base / 'experiments'}"
backups = "{base / 'backups'}"
llama_bin = "{base / 'bin'}"

[endpoints.local]
base_url = "{url}"

[models.small]
file = "small.gguf"
capabilities = ["chat", "tools"]
prior = 0.4
cost = 1.0

[models.big]
file = "big.gguf"
capabilities = ["chat", "tools"]
prior = 0.7
cost = 3.0

[models.embed]
file = "embed.gguf"
capabilities = ["embedding"]

[guardian]
allow_unsandboxed_exec = true
exec_timeout_s = 120
max_output_bytes = 4000
max_tool_calls_per_run = 8
net_allow_hosts = []

[guardian.roles]
planner = []
researcher = ["read"]
developer = ["read", "write", "exec"]
reviewer = ["read"]

[profiles.cpu]
n-gpu-layers = 0
threads = 4
''')
    return cfg


class Responder:
    """LLM simulé d'un scénario : planificateur, développeur (suite d'actions par tour), relecteur."""

    def __init__(self, steps, dev, block_on=None):
        self.steps, self.dev, self.block_on = steps, dev, block_on
        self.release = threading.Event()

    def __call__(self, p):
        sysmsg = p["messages"][0]["content"]
        if "planificateur" in sysmsg:
            return {"content": json.dumps(self.steps)}
        if "relecteur" in sysmsg:
            return {"content": "VERDICT: OK"}
        if "développeur" not in sysmsg:
            return {"content": "ok"}
        task = p["messages"][1]["content"]
        turn = sum(1 for m in p["messages"] if m["role"] == "tool")
        if self.block_on and self.block_on(task, turn):
            self.release.wait(60)                       # le processus de la mission attend le modèle… et meurt
        return self.dev(task, turn)


def tool_call(name, args):
    return {"tool_calls": [{"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def db_rows(db: Path, sql: str, args=()):
    if not db.exists():
        return []
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=1)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []


def run_and_kill(cfg: Path, goal: str, ready, timeout: float = 60, delay: tuple = (0, 0), code_root: Path = ROOT, log=None) -> dict:
    """Lance la mission, attend `ready()` (vrai quand le moment visé est atteint), attend un délai aléatoire dans `delay`
    (secondes), puis SIGKILL sur tout le groupe de processus. Retourne le constat (pid, temps, code de sortie)."""
    env = {**os.environ, "FYGO_CONFIG": str(cfg), "FYGO_PROFILE": "cpu", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("INVOCATION_ID", None)
    out = open(log, "ab") if log else subprocess.DEVNULL
    t0 = time.time()
    p = subprocess.Popen([sys.executable, "-m", "fygo", "mission", "--", goal], cwd=code_root, env=env,
                         stdout=out, stderr=out, start_new_session=True)
    try:
        while time.time() - t0 < timeout:
            if p.poll() is not None:
                return {"tue": False, "code": p.returncode, "secondes": round(time.time() - t0, 2), "raison": "mission finie avant le point d'arrêt"}
            if ready():
                break
            time.sleep(0.005)
        else:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            return {"tue": False, "code": p.returncode, "raison": "point d'arrêt jamais atteint"}
        d = random.uniform(*delay) if delay[1] else 0
        if d:
            time.sleep(d)
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        return {"tue": True, "code": p.returncode, "delai_s": round(d, 4), "secondes": round(time.time() - t0, 2), "pgid": p.pid}
    finally:
        if log:
            out.close()


def group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


# ------------------------------------------------------------------------------------------------ scénarios
BIG = 48 * 2**20


def scenario_write(base: Path, fake_cls, size: int = BIG, resume: bool = True, code_root: Path = ROOT) -> dict:
    """SIGKILL PENDANT l'écriture d'un gros fichier par fs_write : jamais un fichier partiel sous le nom du livrable."""
    content = "A" * (size - 1) + "\n"
    resp = Responder([{"role": "developer", "task": "écrire gros.txt"}],
                     lambda task, turn: tool_call("fs_write", {"path": "gros.txt", "content": content}) if turn == 0 else {"content": "fait"})
    fake = fake_cls(resp)
    fake.srv.handle_error = lambda *a: None          # client tué en pleine réponse : attendu, pas une erreur
    try:
        cfg = write_config(base, fake.url)
        db = base / "var" / "fygo.db"
        ready = lambda: bool(db_rows(db, "SELECT 1 FROM events WHERE kind='tool_intent'"))
        kill = run_and_kill(cfg, "Écris gros.txt (48 Mio de A).", ready, delay=(0, 0.08), code_root=code_root, log=base / "mission.log")
        mid = (db_rows(db, "SELECT MAX(id) FROM missions") or [[None]])[0][0]
        ws = base / "var" / "workspace" / f"mission-{mid}"
        f = ws / "gros.txt"
        tmp = sorted(x.name for x in ws.glob(".fygo-tmp-*")) if ws.is_dir() else []
        res = {"scenario": "pendant une écriture", **kill, "mission": mid,
               "fichier": "absent" if not f.exists() else ("complet" if f.stat().st_size == size else f"PARTIEL ({f.stat().st_size} octets sur {size})"),
               "temporaires": len(tmp)}
        if resume and kill["tue"]:
            res.update(_resume(cfg, mid, ws, expect={"gros.txt": size}))
        return res
    finally:
        fake.close()


def scenario_llm_wait(base: Path, fake_cls) -> dict:
    """SIGKILL pendant l'attente du modèle, après une écriture en ajout : la reprise exige une confirmation et l'ajout
    déjà fait n'est pas doublé."""
    resp = Responder([{"role": "developer", "task": "écrire a.txt"}],
                     lambda task, turn: tool_call("fs_write", {"path": "a.txt", "content": "ligne\n", "append": True}) if turn == 0 else {"content": "fait"},
                     block_on=lambda task, turn: turn == 1)
    fake = fake_cls(resp)
    fake.srv.handle_error = lambda *a: None          # client tué en pleine réponse : attendu, pas une erreur
    try:
        cfg = write_config(base, fake.url)
        db = base / "var" / "fygo.db"
        ready = lambda: _waiting(fake)
        kill = run_and_kill(cfg, "Écris a.txt avec une ligne.", ready, delay=(0.05, 0.1))
        resp.block_on = None
        resp.release.set()
        mid = db_rows(db, "SELECT MAX(id) FROM missions")[0][0]
        ws = base / "var" / "workspace" / f"mission-{mid}"
        res = {"scenario": "pendant l'attente du modèle", **kill, "mission": mid}
        res.update(_resume(cfg, mid, ws, expect={"a.txt": len("ligne\n")}))
        return res
    finally:
        fake.close()


def _waiting(fake) -> bool:
    """Vrai quand le modèle simulé a reçu la requête du 2e tour (après le résultat de fs_write)."""
    return any(sum(1 for m in r["messages"] if m["role"] == "tool") >= 1 for r in list(fake.requests))


def scenario_py_run(base: Path, fake_cls) -> dict:
    """SIGKILL pendant py_run : le code exécuté meurt avec la mission (groupe de processus), aucun orphelin."""
    code = "import time, pathlib\npathlib.Path('commence.txt').write_text('1')\ntime.sleep(45)\npathlib.Path('fini.txt').write_text('1')\n"
    resp = Responder([{"role": "developer", "task": "lancer le calcul"}],
                     lambda task, turn: tool_call("py_run", {"code": code}) if turn == 0 else {"content": "fait"})
    fake = fake_cls(resp)
    fake.srv.handle_error = lambda *a: None          # client tué en pleine réponse : attendu, pas une erreur
    try:
        cfg = write_config(base, fake.url)
        db = base / "var" / "fygo.db"
        holder = {}

        def ready():
            mid = (db_rows(db, "SELECT MAX(id) FROM missions") or [[None]])[0][0]
            holder["ws"] = base / "var" / "workspace" / f"mission-{mid}"
            return (holder["ws"] / "commence.txt").exists()
        kill = run_and_kill(cfg, "Lance le calcul long dans calcul.txt.", ready, delay=(0, 0.05))
        time.sleep(0.3)
        alive = group_alive(kill["pgid"]) if kill.get("pgid") else None
        mid = db_rows(db, "SELECT MAX(id) FROM missions")[0][0]
        ws = holder["ws"]
        res = {"scenario": "pendant py_run", **kill, "mission": mid, "groupe_vivant_apres": alive,
               "fini_ecrit": (ws / "fini.txt").exists()}
        # reprise : l'action interrompue (effet inconnu) exige une confirmation ; on la déclare « faite » (vérifiée)
        resp.dev = lambda task, turn: {"content": "calcul déjà lancé, rien à refaire"}
        res.update(_resume(cfg, mid, ws, expect={}, interrupted="faites"))
        return res
    finally:
        fake.close()


def scenario_between_steps(base: Path, fake_cls) -> dict:
    """SIGKILL juste après le point de reprise de l'étape 1 : la reprise ne rejoue rien et ne demande rien."""
    resp = Responder([{"role": "developer", "task": "écrire a.txt"}, {"role": "developer", "task": "écrire b.txt"}],
                     lambda task, turn: tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x\n", "append": True})
                     if turn == 0 else {"content": "fait"},
                     block_on=lambda task, turn: "b.txt" in task and turn == 0)
    fake = fake_cls(resp)
    fake.srv.handle_error = lambda *a: None          # client tué en pleine réponse : attendu, pas une erreur
    try:
        cfg = write_config(base, fake.url)
        db = base / "var" / "fygo.db"
        ready = lambda: bool(db_rows(db, "SELECT 1 FROM events WHERE kind='step' AND json_extract(data,'$.n')=1"))
        kill = run_and_kill(cfg, "Produire a.txt puis b.txt", ready)
        resp.block_on = None
        resp.release.set()
        mid = db_rows(db, "SELECT MAX(id) FROM missions")[0][0]
        ws = base / "var" / "workspace" / f"mission-{mid}"
        res = {"scenario": "entre deux étapes", **kill, "mission": mid}
        res.update(_resume(cfg, mid, ws, expect={"a.txt": 2, "b.txt": 2}, confirm_expected=False))
        return res
    finally:
        fake.close()


def _resume(cfg: Path, mid: int, ws: Path, expect: dict, interrupted: str = "a_refaire", confirm_expected: bool | None = None) -> dict:
    """Reprise dans CE processus (code réel, même configuration) : d'abord sans confirmation, puis avec si elle est exigée."""
    from fygo.config import Config
    from fygo.system import System
    s = System(Config(cfg))
    try:
        t0 = time.time()
        r = s.orchestrator.resume(mid)
        needed = r["status"] == "suspended"
        if needed:
            r = s.orchestrator.resume(mid, confirm=True, interrupted=interrupted)
        sizes = {k: (ws / k).stat().st_size if (ws / k).exists() else None for k in expect}
        rep = ws.parent / f"mission-{mid}-rapport.json"
        return {"confirmation_exigee": needed, "statut_final": r["status"], "reprise_s": round(time.time() - t0, 2),
                "tailles": sizes, "tailles_ok": sizes == expect,
                "temporaires_apres": len(list(ws.glob(".fygo-tmp-*"))) if ws.is_dir() else 0,
                "partiels_supprimes": sum(len(json.loads(x["data"]).get("fichiers") or []) for x in
                                          s.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='partial_cleaned'", (mid,))),
                "rapport": rep.exists(), **({"confirmation_attendue_ok": needed == confirm_expected} if confirm_expected is not None else {})}
    finally:
        s.store.db.close()
