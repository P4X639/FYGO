#!/usr/bin/env python3
"""V0.22 (sécurité F) — audit « aucune écriture » des options d'aide, de version et des commandes de consultation.

Chaque commande tourne sur une COPIE (données dans un dossier temporaire, FYGO_CONFIG propre, HOME temporaire pour que
Path.home() ne désigne jamais le vrai dossier), depuis un clone de développement, dans le bac à sable, délai 20 s, entrée vide.
Avant / après : arbre de données (taille, date, empreinte), arbre du clone (git status --ignored), contenu logique de la base
(lignes et rowid maximal par table). Un fichier -wal / -shm créé par une simple ouverture SQLite est noté à part.

  python3 evals/audit_cli.py BASE_SOURCE.db SORTIE.json
Origine : le 25/11, `scripts/kb-fygo-docs.py --help` a réindexé fygo-docs en production (HANDOVER, mission V0.21)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DB, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TMP = Path(tempfile.mkdtemp(prefix="audit-cli-", dir=os.environ.get("TMPDIR")))
DATA, HOME = TMP / "var", TMP / "home"
DATA.mkdir()
HOME.mkdir()
shutil.copy(SRC_DB, DATA / "fygo.db")
toml = (ROOT / "fygo.toml").read_text()
toml = re.sub(r'(?m)^data = ".*?"', f'data = "{DATA}"', toml, count=1)
CFG = TMP / "fygo.toml"
CFG.write_text(toml)
ENV = {k: v for k, v in os.environ.items() if not k.startswith("FYGO_")} | {"FYGO_CONFIG": str(CFG), "HOME": str(HOME),
                                                                             "PYTHONDONTWRITEBYTECODE": "1"}


def tree(d: Path) -> dict:
    out = {}
    for p in sorted(d.rglob("*")):
        if p.is_file():
            st = p.stat()
            h = hashlib.sha256(p.read_bytes()).hexdigest()[:16] if st.st_size < 2_000_000 or p.suffix != ".db" else f"{st.st_mtime_ns}"
            out[str(p.relative_to(d))] = (st.st_size, h)
    return out


def logical(db: Path) -> dict:
    c = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True)
    try:
        tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        out = {}
        for t in tabs:
            try:
                out[t] = list(c.execute(f'SELECT COUNT(*), COALESCE(MAX(rowid),0) FROM "{t}"').fetchone())
            except sqlite3.Error:
                pass
        return out
    finally:
        c.close()


def git_state() -> str:
    return subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--ignored"], capture_output=True, text=True).stdout


def snap() -> dict:
    cv = ROOT / "var"                                   # var/ du dossier de code = la production si lancé depuis ~/workspace/fygo-os
    return {"data": tree(DATA), "home": tree(HOME), "code_var": tree(cv) if cv.exists() else {}, "git": git_state(),
            "db": logical(DATA / "fygo.db")}


def diff(a: dict, b: dict) -> dict:
    d = {}
    for k in ("data", "home", "code_var"):
        new = sorted(set(b[k]) - set(a[k]))
        gone = sorted(set(a[k]) - set(b[k]))
        mod = sorted(x for x in set(a[k]) & set(b[k]) if a[k][x] != b[k][x])
        side = [x for x in new + mod if x.endswith(("-wal", "-shm"))]
        real = [x for x in new + mod + gone if not x.endswith(("-wal", "-shm"))]
        if real:
            d[k] = real
        if side:
            d[k + "_wal_shm"] = side
    if a["git"] != b["git"]:
        d["clone"] = sorted(set(b["git"].splitlines()) ^ set(a["git"].splitlines()))[:20]
    rows = {t: (a["db"].get(t), b["db"].get(t)) for t in set(a["db"]) | set(b["db"]) if a["db"].get(t) != b["db"].get(t)}
    if rows:
        d["base"] = rows
    return d


def fygo_cmds() -> list[list[str]]:
    helptxt = subprocess.run([sys.executable, "-m", "fygo", "--help"], cwd=ROOT, env=ENV, capture_output=True, text=True).stdout
    subs = re.search(r"\{([a-z,-]+)\}", helptxt).group(1).split(",")
    cmds = [["-m", "fygo", "--help"], ["-m", "fygo", "--version"]]
    for s in subs:
        cmds.append(["-m", "fygo", s, "--help"])
        h = subprocess.run([sys.executable, "-m", "fygo", s, "--help"], cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=30).stdout
        m2 = re.search(r"^\s+\{([a-z0-9_,-]+)\}", h, re.M)
        for sub in (m2.group(1).split(",") if m2 else []):
            cmds.append(["-m", "fygo", s, sub, "--help"])
    return cmds


CONSULT = [
    ["-m", "fygo", "version"], ["-m", "fygo", "status"], ["-m", "fygo", "labo"], ["-m", "fygo", "route", "bonjour"],
    ["-m", "fygo", "plan", "résume un document"], ["-m", "fygo", "kb", "list"], ["-m", "fygo", "kb", "docs", "fygo-docs"],
    ["-m", "fygo", "kb", "search", "fygo-docs", "sauvegarde", "--mode", "lexical", "--no-rerank"],
    ["-m", "fygo", "skills", "list"], ["-m", "fygo", "pipeline", "list"], ["-m", "fygo", "mcp-client", "list"],
    ["-m", "fygo", "adapters", "list"], ["-m", "fygo", "budget"], ["-m", "fygo", "memory", "list"], ["-m", "fygo", "report"],
    ["-m", "fygo", "resources"], ["-m", "fygo", "surveillance", "etat"], ["-m", "fygo", "mission", "--history", "1"],
    ["-m", "fygo", "mission", "--deliverables", "1"], ["-m", "fygo", "mission", "--report", "1"],
    ["-m", "fygo", "mission", "--active"], ["-m", "fygo", "mission", "--estimate", "rédige un rapport"],
    ["-m", "fygo", "creative", "list"], ["-m", "fygo", "creative", "history", "--project", "x"], ["-m", "fygo", "discover", "--help"],
    ["-m", "fygo", "intel", "--help"], ["-m", "fygo", "data", "--help"], ["-m", "fygo", "ui-sessions"],
    ["-m", "fygo", "kb", "bilingual", "stats"],
]


def script_cmds() -> list[list[str]]:
    out = []
    for p in sorted((ROOT / "scripts").glob("*.py")):
        for opt in ("--help", "--version", "-h"):
            out.append([str(p.relative_to(ROOT)), opt])
        out.append([str(p.relative_to(ROOT))])                         # sans argument
    for mod in sorted((ROOT / "chat").glob("*.py")):
        if mod.name != "__init__.py":
            out.append(["-m", f"chat.{mod.stem}", "--help"])
    return out


# Prison : tout le système en lecture seule sauf la copie et le clone ; réseau coupé (aucun service joint, rien d'envoyé).
JAIL = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--bind", str(TMP), str(TMP),
        "--bind", str(ROOT), str(ROOT), "--unshare-net", "--die-with-parent"]
EROFS = re.compile(r"Read-only file system|lecture seulement|EROFS")


def run(argv: list[str]) -> dict:
    a = snap()
    t0 = time.time()
    try:
        p = subprocess.run([*JAIL, sys.executable, *argv], cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        rc, tail = p.returncode, (p.stdout + p.stderr)[-300:]
        if EROFS.search(p.stdout + p.stderr):
            rc = f"{rc} — TENTATIVE D'ÉCRITURE HORS COPIE (refusée par la prison)"
    except subprocess.TimeoutExpired as e:
        rc, tail = "délai", ((e.stdout or b"") + (e.stderr or b""))[-300:].decode(errors="replace") if isinstance(e.stdout, bytes) else str(e)[-300:]
    b = snap()
    return {"cmd": " ".join(argv), "rc": rc, "s": round(time.time() - t0, 1), "ecrit": diff(a, b), "fin_sortie": tail}


def main() -> int:
    groups = {"aide_fygo": fygo_cmds(), "consultation_fygo": CONSULT, "scripts_et_chat": script_cmds()}
    res = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "copie": str(TMP), "resultats": {}}
    for g, cmds in groups.items():
        res["resultats"][g] = [run(c) for c in cmds]
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    bad = [(g, r["cmd"], r["ecrit"] or {"rc": r["rc"]}) for g, rs in res["resultats"].items() for r in rs
           if {k for k in r["ecrit"] if not k.endswith("_wal_shm")} or "HORS COPIE" in str(r["rc"])]
    res["fautifs"] = [{"groupe": g, "cmd": c, "ecrit": e} for g, c, e in bad]
    res["total"] = sum(len(v) for v in res["resultats"].values())
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(f"{res['total']} commandes, {len(bad)} avec écriture réelle")
    for g, c, e in bad:
        print(" -", g, c, json.dumps(e, ensure_ascii=False)[:300])
    shutil.rmtree(TMP, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
