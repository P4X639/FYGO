"""FYGO Evolution : amélioration contrôlée, mesurable et réversible.

Cycle : propose (clone Git local isolé + branche) -> measure (tests + métrique, base et
candidat) -> verdict automatique -> promote (fusion --no-ff, uniquement avec accord
humain explicite et verdict « eligible ») -> rollback = git revert du commit de fusion.

Le clone vit dans ~/experiments ; rien ne quitte la machine (aucun dépôt distant réseau).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .config import ROOT, Config
from .store import Store

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")


def _git(args: list[str], cwd: Path, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip()


def run_tests(repo: Path, timeout: int = 600) -> dict:
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
                       cwd=repo, capture_output=True, text=True, timeout=timeout)
    m = re.search(r"Ran (\d+) tests?", p.stderr + p.stdout)
    return {"passed": p.returncode == 0, "count": int(m.group(1)) if m else 0, "tail": (p.stderr + p.stdout)[-400:]}


class Evolution:
    def __init__(self, cfg: Config, store: Store, repo: Path = ROOT):
        self.cfg, self.store, self.repo = cfg, store, Path(repo)
        self.base_dir = cfg.path("experiments", "~/experiments")

    def _exp(self, name: str) -> dict:
        rows = self.store.rows("SELECT * FROM experiments WHERE name=?", (name,))
        if not rows:
            raise KeyError(f"expérience inconnue: {name}")
        return rows[0]

    def dir(self, name: str) -> Path:
        return self.base_dir / name

    def propose(self, name: str, hypothesis: str) -> Path:
        if not NAME_RE.match(name):
            raise ValueError("nom d'expérience invalide (minuscules, chiffres, tirets)")
        d = self.dir(name)
        if d.exists():
            raise FileExistsError(d)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        _git(["clone", "--quiet", "--no-hardlinks", str(self.repo), str(d)], self.repo)
        _git(["checkout", "-q", "-b", f"exp/{name}"], d)
        for key in ("user.name", "user.email"):  # l'identité locale du dépôt n'est pas clonée
            value = _git(["config", key], self.repo, check=False)
            if value:
                _git(["config", key, value], d)
        self.store.execute("INSERT INTO experiments(name,ts,status,hypothesis) VALUES(?,?,?,?)",
                           (name, time.time(), "proposed", hypothesis))
        self.store.event("experiment", {"name": name, "action": "propose", "hypothesis": hypothesis}, actor="evolution")
        return d

    def sync(self, name: str) -> str:
        """Fusionne l'état actuel du dépôt principal dans la branche de l'expérience (mesure précédente caduque)."""
        self._exp(name)
        d = self.dir(name)
        if _git(["status", "--porcelain", "--untracked-files=no"], d):
            raise RuntimeError("l'expérience contient des modifications non commitées")
        branch = _git(["rev-parse", "--abbrev-ref", "HEAD"], self.repo)
        _git(["fetch", "-q", str(self.repo), branch], d)
        p = subprocess.run(["git", "merge", "--no-edit", "-q", "FETCH_HEAD"], cwd=d, capture_output=True, text=True)
        if p.returncode != 0:
            files = _git(["diff", "--name-only", "--diff-filter=U"], d, check=False)
            _git(["merge", "--abort"], d, check=False)
            raise RuntimeError(f"conflit avec {branch}, fusion annulée : {files or p.stderr.strip()[:200]}")
        head = _git(["rev-parse", "--short", "HEAD"], d)
        self.store.execute("UPDATE experiments SET status='proposed', verdict=NULL WHERE name=?", (name,))
        self.store.event("experiment", {"name": name, "action": "sync", "commit": head}, actor="evolution")
        return head

    def measure(self, name: str, metric_cmd: list[str] | None = None, timeout: int = 3600) -> dict:
        """Mesure base et candidat. `metric_cmd` (facultatif) est exécuté dans chaque arbre et
        doit afficher en dernière ligne un JSON {"score": nombre} (plus grand = meilleur)."""
        self._exp(name)
        d = self.dir(name)
        if _git(["status", "--porcelain"], d):
            raise RuntimeError("l'expérience contient des modifications non commitées")

        env = dict(os.environ)
        for ep in (self.cfg.get("endpoints", {}) or {}):   # la métrique d'un clone interroge le service du dépôt principal
            f = self.cfg.key_file(ep)
            if f and f.exists():
                env[f"FYGO_KEY_FILE_{ep.upper()}"] = str(f)

        def one(tree: Path) -> dict:
            out = {"commit": _git(["rev-parse", "--short", "HEAD"], tree), "tests": run_tests(tree)}
            if metric_cmd:
                p = subprocess.run(metric_cmd, cwd=tree, capture_output=True, text=True, timeout=timeout, env=env)
                try:
                    out["score"] = float(json.loads(p.stdout.strip().splitlines()[-1])["score"])
                except Exception:
                    out["score"], out["metric_error"] = None, (p.stderr or p.stdout)[-300:]
            return out

        base, cand = one(self.repo), one(d)
        reasons = []
        if not cand["tests"]["passed"]:
            reasons.append("les tests du candidat échouent")
        if cand["tests"]["count"] < base["tests"]["count"]:
            reasons.append("le candidat a moins de tests que la base")
        if metric_cmd:
            if cand.get("score") is None or base.get("score") is None:
                reasons.append("métrique indisponible")
            elif cand["score"] < base["score"]:
                reasons.append(f"régression de la métrique ({base['score']} -> {cand['score']})")
        full = _git(["rev-parse", "HEAD"], self.repo)
        if subprocess.run(["git", "merge-base", "--is-ancestor", full, "HEAD"], cwd=d, capture_output=True).returncode != 0:
            reasons.append("le candidat ne contient pas l'état actuel du dépôt principal (evolve sync)")
        if base["commit"] == cand["commit"]:
            reasons.append("aucun changement par rapport à la base")
        verdict = "eligible" if not reasons else "rejected: " + "; ".join(reasons)
        self.store.execute("UPDATE experiments SET status='measured', baseline=?, candidate=?, verdict=? WHERE name=?",
                           (json.dumps(base), json.dumps(cand), verdict, name))
        self.store.event("experiment", {"name": name, "action": "measure", "verdict": verdict}, actor="evolution")
        return {"baseline": base, "candidate": cand, "verdict": verdict}

    def promote(self, name: str, human_approved: bool = False) -> str:
        e = self._exp(name)
        if not human_approved:
            raise PermissionError("promotion refusée : accord humain explicite requis (--approve)")
        if e["verdict"] != "eligible":
            raise PermissionError(f"promotion refusée : verdict « {e['verdict']} »")
        cand = json.loads(e["candidate"])
        if _git(["rev-parse", "--short", "HEAD"], self.dir(name)) != cand["commit"]:
            raise PermissionError("promotion refusée : le candidat a changé depuis la mesure")
        if _git(["status", "--porcelain", "--untracked-files=no"], self.repo):
            raise RuntimeError("le dépôt principal contient des modifications non commitées")
        _git(["fetch", "-q", str(self.dir(name)), f"exp/{name}"], self.repo)
        _git(["merge", "--no-ff", "-q", "-m", f"evolution: promotion de exp/{name}\n\n{e['hypothesis']}", "FETCH_HEAD"], self.repo)
        merge = _git(["rev-parse", "--short", "HEAD"], self.repo)
        self.store.execute("UPDATE experiments SET status=? WHERE name=?", (f"promoted:{merge}", name))
        self.store.event("experiment", {"name": name, "action": "promote", "merge": merge}, actor="evolution")
        return merge

    def rollback(self, name: str) -> str:
        e = self._exp(name)
        if not e["status"].startswith("promoted:"):
            raise RuntimeError("cette expérience n'a pas été promue")
        _git(["revert", "--no-edit", "-m", "1", e["status"].split(":", 1)[1]], self.repo)
        head = _git(["rev-parse", "--short", "HEAD"], self.repo)
        self.store.execute("UPDATE experiments SET status=? WHERE name=?", (f"rolled_back:{head}", name))
        self.store.event("experiment", {"name": name, "action": "rollback", "commit": head}, actor="evolution")
        return head

    def list(self) -> list[dict]:
        return self.store.rows("SELECT name, ts, status, hypothesis, verdict FROM experiments ORDER BY id DESC")
