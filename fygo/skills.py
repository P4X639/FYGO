"""FYGO Skills : compétences modulaires au format ouvert Agent Skills (dossier + SKILL.md).

Un skill est un dossier `nom/` contenant `SKILL.md` (en-tête YAML `name`, `description`, puis des
instructions en Markdown) et, au besoin, `scripts/run.py`, `references/`, `assets/`, `tests/cases.json`.
Deux natures, cumulables :
  - instructions : le corps de SKILL.md est ajouté aux consignes de l'agent quand le skill est retenu ;
  - script : `scripts/run.py` transforme un texte (JSON sur l'entrée standard -> JSON sur la sortie),
    exécuté isolé (bwrap, sans réseau, skill en lecture seule) ; sert au pré et au post-traitement.
Extensions FYGO, toutes dans `metadata` (chaînes, comme l'exige le format) : `version`, `fygo-stages`
(pre, post, validate), `fygo-roles`, `fygo-keywords`, `fygo-context`. Un skill n'élargit jamais les droits
d'un rôle : s'il réclame (`allowed-tools`) un outil que le Guardian n'accorde pas au rôle, il ne lui est pas proposé.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import time
from array import array
from dataclasses import dataclass, field
from pathlib import Path

from .config import ROOT
from .guardian import TOOLS

SCHEMA = """
CREATE TABLE IF NOT EXISTS skills_state(name TEXT PRIMARY KEY, enabled INTEGER NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS skills_vec(sha TEXT PRIMARY KEY, embedding BLOB NOT NULL);
"""
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class SkillError(Exception):
    pass


@dataclass
class Skill:
    name: str
    description: str
    path: Path
    body: str = ""
    license: str = ""
    compatibility: str = ""
    metadata: dict = field(default_factory=dict)
    allowed_tools: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    sha: str = ""

    @property
    def version(self) -> str:
        return str(self.metadata.get("version", "0"))

    @property
    def stages(self) -> list[str]:
        return str(self.metadata.get("fygo-stages", "")).split()

    @property
    def roles(self) -> list[str]:
        return str(self.metadata.get("fygo-roles", "")).split()

    @property
    def keywords(self) -> list[str]:
        return [k.strip().lower() for k in str(self.metadata.get("fygo-keywords", "")).split(",") if k.strip()]

    @property
    def script(self) -> Path | None:
        p = self.path / "scripts" / "run.py"
        return p if p.is_file() else None

    @property
    def kind(self) -> str:
        has_body = len(self.body.strip()) > 40 and self.metadata.get("fygo-inject", "true") != "false"
        return "instructions + script" if has_body and self.script else "script" if self.script else "instructions"

    def public(self) -> dict:
        return {"name": self.name, "description": self.description, "version": self.version, "license": self.license, "kind": self.kind,
                "stages": self.stages, "roles": self.roles, "allowed_tools": self.allowed_tools, "keywords": self.keywords,
                "tests": len(self.cases()), "path": str(self.path), "errors": self.errors, "sha": self.sha[:12],
                "resources": sorted(str(f.relative_to(self.path)) for f in self.path.rglob("*") if f.is_file() and f.name != "SKILL.md")}

    def cases(self) -> list[dict]:
        f = self.path / "tests" / "cases.json"
        try:
            return json.loads(f.read_text()) if f.is_file() else []
        except ValueError:
            return []


def frontmatter(text: str) -> tuple[dict, str]:
    """En-tête YAML réduit au nécessaire du format : `clé: valeur` et une table imbriquée d'un niveau (`metadata`)."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        raise SkillError("en-tête YAML absent (--- … ---)")
    data: dict = {}
    cur = None
    for raw in m.group(1).split("\n"):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if ":" not in raw:
            raise SkillError(f"ligne d'en-tête illisible : {raw.strip()[:60]}")
        key, val = raw.split(":", 1)
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        if raw[:1] in " \t":
            if not isinstance(cur, dict):
                raise SkillError(f"indentation inattendue : {raw.strip()[:60]}")
            cur[key.strip()] = val
        elif val == "":
            cur = data[key.strip()] = {}
        else:
            data[key.strip()] = val
            cur = None
    return data, m.group(2)


def load(path: Path) -> Skill:
    path = Path(path)
    raw = (path / "SKILL.md").read_text()
    sk = Skill(name=path.name, description="", path=path, sha=hashlib.sha256(
        b"".join(f.read_bytes() for f in sorted(path.rglob("*")) if f.is_file() and "__pycache__" not in f.parts)).hexdigest())
    try:
        fm, sk.body = frontmatter(raw)
    except SkillError as e:
        sk.errors.append(str(e))
        return sk
    name = str(fm.get("name", ""))
    sk.description = str(fm.get("description", ""))
    if not NAME.match(name) or len(name) > 64:
        sk.errors.append("name : 1 à 64 caractères, minuscules, chiffres et tirets simples")
    if name != path.name:
        sk.errors.append(f"name « {name} » différent du nom du dossier « {path.name} »")
    if not 1 <= len(sk.description) <= 1024:
        sk.errors.append("description : 1 à 1024 caractères")
    if len(str(fm.get("compatibility", ""))) > 500:
        sk.errors.append("compatibility : 500 caractères au plus")
    meta = fm.get("metadata", {})
    if not isinstance(meta, dict):
        sk.errors.append("metadata : table clé-valeur attendue")
        meta = {}
    sk.metadata, sk.license, sk.compatibility = meta, str(fm.get("license", "")), str(fm.get("compatibility", ""))
    sk.allowed_tools = str(fm.get("allowed-tools", "")).split()
    unknown = [t for t in sk.allowed_tools if t not in TOOLS and not t.startswith("mcp:") and t != "kb_search"]
    if unknown:
        sk.errors.append(f"allowed-tools inconnus : {', '.join(unknown)}")
    bad = [s for s in sk.stages if s not in ("pre", "post", "validate")]
    if bad:
        sk.errors.append(f"fygo-stages inconnus : {', '.join(bad)}")
    if sk.stages and not sk.script:
        sk.errors.append("fygo-stages déclaré sans scripts/run.py")
    return sk


class Skills:
    def __init__(self, cfg, store, brain=None, guardian=None):
        self.cfg, self.store, self.brain, self.guardian = cfg, store, brain, guardian
        with store.lock:
            store.db.executescript(SCHEMA)

    # --- catalogue -------------------------------------------------------------------
    def dirs(self) -> list[Path]:
        return [(ROOT / p if not os.path.isabs(os.path.expanduser(p)) else Path(os.path.expanduser(p))) for p in (self.cfg.get("skills.paths", ["skills"]) or [])]

    def all(self) -> dict[str, Skill]:
        out: dict[str, Skill] = {}
        for d in self.dirs():
            for f in sorted(d.glob("*/SKILL.md")) if d.is_dir() else []:
                out.setdefault(f.parent.name, load(f.parent))     # le premier dossier de la liste l'emporte
        return out

    def get(self, name: str) -> Skill:
        sk = self.all().get(name)
        if not sk:
            raise SkillError(f"skill inconnu : {name}")
        return sk

    def enabled(self, name: str) -> bool:
        r = self.store.rows("SELECT enabled FROM skills_state WHERE name=?", (name,))
        return bool(r[0]["enabled"]) if r else True

    def set_enabled(self, name: str, on: bool, actor: str = "propriétaire") -> None:
        self.get(name)
        self.store.execute("INSERT INTO skills_state(name, enabled, ts) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled, ts=excluded.ts",
                           (name, int(on), time.time()))
        self.store.event("skill_state", {"skill": name, "enabled": on}, actor=actor)

    def catalog(self) -> list[dict]:
        return [dict(s.public(), enabled=self.enabled(n), usable=self.enabled(n) and not s.errors) for n, s in self.all().items()]

    def usable(self) -> dict[str, Skill]:
        return {n: s for n, s in self.all().items() if not s.errors and self.enabled(n)}

    # --- sélection ---------------------------------------------------------------------
    def permitted(self, sk: Skill, role: str | None) -> bool:
        """Un skill n'est proposé à un rôle que si celui-ci possède déjà les droits de tous les outils que le skill réclame."""
        if role is None:
            return True
        if sk.roles and role not in sk.roles:
            return False
        if self.guardian is None:
            return True
        rights = self.guardian.allowed(role)
        return all(TOOLS[t][0] in rights for t in sk.allowed_tools if t in TOOLS)

    def _vec(self, sk: Skill) -> list[float] | None:
        r = self.store.rows("SELECT embedding FROM skills_vec WHERE sha=?", (sk.sha,))
        if r:
            a = array("f")
            a.frombytes(r[0]["embedding"])
            return a.tolist()
        got = self.brain.embed([f"{sk.name}: {sk.description}"]) if self.brain else None
        if not got:
            return None
        self.store.execute("INSERT OR REPLACE INTO skills_vec(sha, embedding) VALUES(?,?)", (sk.sha, array("f", got[0]).tobytes()))
        return got[0]

    def select(self, goal: str, role: str | None = None, k: int = 3, kind: str = "instructions") -> list[dict]:
        """Skills les plus adaptés à un objectif : proximité sémantique de la description, plus les mots-clés déclarés."""
        pool = {n: s for n, s in self.usable().items() if self.permitted(s, role) and (kind in s.kind)}
        if not pool:
            return []
        low = goal.lower()
        qv = (self.brain.embed([goal[:2000]]) or [None])[0] if self.brain else None
        scored = []
        for n, s in pool.items():
            kw = [w for w in s.keywords if w in low]
            sem = 0.0
            v = self._vec(s) if qv else None
            if v and len(v) == len(qv):
                den = math.sqrt(math.sumprod(qv, qv)) * math.sqrt(math.sumprod(v, v))
                sem = math.sumprod(qv, v) / den if den else 0.0
            score = sem + min(0.3, 0.15 * len(kw))
            scored.append({"name": n, "score": round(score, 3), "semantic": round(sem, 3), "keywords": kw})
        floor = float(self.cfg.get("skills.min_score", 0.5))
        return [x for x in sorted(scored, key=lambda x: -x["score"]) if x["score"] >= floor or x["keywords"]][:k]

    def instructions(self, names: list[str], budget: int = 6000) -> str:
        parts, used = [], 0
        for n in names:
            s = self.usable().get(n)
            if not s or "instructions" not in s.kind:
                continue
            block = f"### Compétence « {s.name} » (version {s.version})\n{s.body.strip()}"
            if used + len(block) > budget and parts:
                break
            parts.append(block)
            used += len(block)
        return "\n\n".join(parts)

    # --- exécution ---------------------------------------------------------------------
    def run(self, name: str, text: str, params: dict | None = None, context: dict | None = None, mission_id: int | None = None,
            timeout: float = 30) -> dict:
        """Exécute le script d'un skill sur un texte. Retourne {"text": …, "report": {…}}. Isolé : pas de réseau, skill en lecture seule."""
        sk = self.get(name)
        if sk.errors:
            raise SkillError(f"skill invalide : {'; '.join(sk.errors)}")
        if not self.enabled(name):
            raise SkillError(f"skill désactivé : {name}")
        if not sk.script:
            raise SkillError(f"le skill {name} n'a pas de script")
        argv = ["/usr/bin/python3", "-I"]
        if self.guardian is not None and self.guardian.bwrap_ok():
            cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                   "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                   "--ro-bind", str(sk.path), "/skill", "--chdir", "/tmp"] + argv + ["/skill/scripts/run.py"]
        elif self.cfg.get("guardian.allow_unsandboxed_exec", False) or os.environ.get("FYGO_ALLOW_UNSANDBOXED_EXEC") == "1":
            cmd = argv + [str(sk.script)]
        else:
            raise SkillError("exécution isolée indisponible (bwrap) et allow_unsandboxed_exec=false")
        t0 = time.time()
        payload = json.dumps({"text": text, "params": params or {}, "context": context or {}}, ensure_ascii=False)
        try:
            p = subprocess.run(cmd, input=payload, capture_output=True, text=True, timeout=timeout,
                               env={"PATH": "/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"})
            out = json.loads(p.stdout) if p.returncode == 0 else None
            err = "" if out is not None else (p.stderr.strip()[-300:] or f"code {p.returncode}")
        except subprocess.TimeoutExpired:
            out, err = None, f"délai dépassé ({timeout:.0f} s)"
        except ValueError:
            out, err = None, "sortie du script illisible (JSON attendu)"
        ok = isinstance(out, dict) and isinstance(out.get("text"), str)
        self.store.event("skill_run", {"skill": name, "version": sk.version, "ok": ok, "ms": round((time.time() - t0) * 1000),
                                       "chars_in": len(text), "chars_out": len(out["text"]) if ok else 0,
                                       "report": (out or {}).get("report") if ok else None, "error": err or None}, mission_id, "skills")
        if not ok:
            raise SkillError(f"échec du skill {name} : {err or 'champ « text » absent'}")
        out.setdefault("report", {})
        return out

    def test(self, name: str) -> dict:
        """Rejoue tests/cases.json du skill (entrée, attendus) et rend le détail."""
        sk, res = self.get(name), []
        for case in sk.cases():
            try:
                out = self.run(name, case.get("text", ""), case.get("params"), case.get("context"))
                exp, fails = case.get("expect", {}), []
                if "text" in exp and out["text"] != exp["text"]:
                    fails.append(f"texte obtenu : {out['text'][:120]!r}")
                fails += [f"absent : {s!r}" for s in exp.get("contains", []) if s not in out["text"]]
                fails += [f"présent : {s!r}" for s in exp.get("not_contains", []) if s in out["text"]]
                fails += [f"rapport.{k} = {out['report'].get(k)!r}, attendu {v!r}" for k, v in exp.get("report", {}).items() if out["report"].get(k) != v]
            except SkillError as e:
                fails = [str(e)]
            res.append({"case": case.get("name", "?"), "ok": not fails, "detail": fails})
        return {"skill": name, "version": sk.version, "cases": len(res), "passed": sum(r["ok"] for r in res), "results": res,
                "ok": bool(res) and all(r["ok"] for r in res) if sk.script else not sk.errors}
