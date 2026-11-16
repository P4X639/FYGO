"""Construit evals/agentic_long.json à partir de evals/long/<id>/ et vérifie chaque tâche.

Usage : python3 evals/build_long.py            (écrit le JSON)
        python3 evals/build_long.py --verify   (corrigé conforme ET état initial en échec)

Une tâche longue = un répertoire :
  prompt.txt   consigne donnée à l'agent
  files/       état de départ de l'espace de travail (plusieurs fichiers)
  setup.py     facultatif : code exécuté dans l'espace de travail avant l'agent (données volumineuses, déterministes)
  check.py     vérification cachée, exécutée après l'agent ; doit se terminer sans erreur
  common.py    facultatif : code placé en tête de check.py et de ref_run.py
  ref_run.py   facultatif : corrigé sous forme de code à exécuter dans l'espace de travail
  ref/         corrigé (fichiers posés par-dessus files/) — jamais écrit dans le JSON
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "long"


def tree(d: Path) -> dict[str, str]:
    return {str(p.relative_to(d)): p.read_text() for p in sorted(d.rglob("*")) if p.is_file() and "__pycache__" not in p.parts} if d.is_dir() else {}


def load() -> list[dict]:
    out = []
    for d in sorted(p for p in SRC.iterdir() if p.is_dir()):
        setup, common = d / "setup.py", d / "common.py"
        pre = common.read_text() + "\n" if common.exists() else ""     # code partagé par la vérification et le corrigé
        run = d / "ref_run.py"
        out.append({"id": d.name, "category": "agent_long", "split": "long", "prompt": (d / "prompt.txt").read_text().strip(),
                    "files": tree(d / "files"), "setup": setup.read_text() if setup.exists() else "",
                    "check": pre + (d / "check.py").read_text(), "ref": tree(d / "ref"),
                    "ref_run": pre + run.read_text() if run.exists() else ""})
    return out


def verify(tasks) -> int:
    bad = 0
    for t in tasks:
        for label, apply_ref, expect in (("référence", True, True), ("état initial", False, False)):
            with tempfile.TemporaryDirectory() as d:
                def put(files):
                    for name, content in files.items():
                        p = Path(d, name); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
                put(t["files"])
                if t["setup"]:
                    subprocess.run([sys.executable, "-c", t["setup"]], cwd=d, check=True, timeout=60)
                if apply_ref:
                    put(t["ref"])
                    if t["ref_run"]:
                        subprocess.run([sys.executable, "-c", t["ref_run"]], cwd=d, check=True, timeout=60)
                try:
                    r = subprocess.run([sys.executable, "-c", t["check"]], cwd=d, capture_output=True, text=True, timeout=20)
                    ok, why = r.returncode == 0, r.stderr.strip().splitlines()[-1:] if r.returncode else ""
                except subprocess.TimeoutExpired:
                    ok, why = False, "délai dépassé"
                good = ok == expect
                bad += not good
                print(f"{t['id']:4} {label:13} {'conforme' if good else 'ANOMALIE'}  {why if (apply_ref and not ok) else ''}")
    return bad


if __name__ == "__main__":
    tasks = load()
    if "--verify" in sys.argv:
        sys.exit(1 if verify(tasks) else 0)
    (HERE / "agentic_long.json").write_text(json.dumps([{k: v for k, v in t.items() if k not in ("ref", "ref_run")} for t in tasks], ensure_ascii=False, indent=1))
    print(f"{len(tasks)} tâches longues écrites")
