"""Données du dashboard architectural : tout est lu sur le système réel au moment de l'appel.

Sources : le code (`fygo/*.py`, analysé par `ast`), la configuration, la base (journal, scores,
mesures, expériences), systemd, /proc et /sys, les environnements d'outils (métadonnées des
paquets installés), Podman, Git et les documents de décision (DECISIONS, ROADMAP, V0.1, LICENSES).
Rien n'est écrit en dur sauf la disposition du schéma (rangées par nature de composant).
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from . import compute, llm
from .version import info as version_info
from .config import ROOT

UNITS = ("fygo-llm.service", "fygo-ui.service", "fygo-search.service", "fygo-backup.timer", "fygo-intel-collect.timer",
         "fygo-intel-synthesis.timer")
PACKAGES = ("trafilatura", "markitdown", "pypdf", "mcp", "docling", "torch", "lxml")


def _run(cmd: list[str], timeout: float = 8) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=ROOT).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


# --- architecture -----------------------------------------------------------------------
def modules() -> list[dict]:
    """Modules du noyau : rôle (première ligne de la docstring), taille, dépendances internes réelles."""
    out, tests = [], (ROOT / "tests" / "test_core.py").read_text() if (ROOT / "tests" / "test_core.py").exists() else ""
    for f in sorted((ROOT / "fygo").glob("*.py")):
        if f.name in ("__init__.py", "__main__.py"):
            continue
        src = f.read_text()
        tree = ast.parse(src)
        deps = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                deps |= {node.module.split(".")[0]} if node.module else {a.name for a in node.names}
        name = f.stem
        out.append({"name": name, "role": (ast.get_docstring(tree) or "").strip().split("\n")[0][:160],
                    "lines": src.count("\n") + 1, "deps": sorted(d for d in deps if (ROOT / "fygo" / f"{d}.py").exists() and d != name),
                    "tests": len(re.findall(rf"\bfygo\.{name}\b|\bfrom fygo import [^\n]*\b{name}\b", tests)),
                    "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime))})
    return out


def externals(cfg, units: dict) -> list[dict]:
    """Processus et ressources hors noyau, avec le module qui s'y adresse (tiré de la configuration)."""
    host, port = cfg.get("llm_server.host", "127.0.0.1"), cfg.get("llm_server.port", 8080)
    ext = [
        {"name": "llama-server", "kind": "service", "where": f"{host}:{port}", "used_by": ["llm", "compute"],
         "state": units.get("fygo-llm.service", {}).get("active", "")},
        {"name": "interface et passerelle", "kind": "service", "where": f"{cfg.get('ui.host', '127.0.0.1')}:{cfg.get('ui.port', 8090)}",
         "used_by": ["web"], "state": units.get("fygo-ui.service", {}).get("active", "")},
        {"name": "base SQLite", "kind": "data", "where": str(cfg.db_path.relative_to(ROOT)) if cfg.db_path.is_relative_to(ROOT) else str(cfg.db_path),
         "used_by": ["store"], "state": "ok" if cfg.db_path.exists() else "absente"},
        {"name": "bwrap (isolation)", "kind": "tool", "where": shutil.which("bwrap") or "absent", "used_by": ["guardian"],
         "state": "ok" if shutil.which("bwrap") else "absent"},
        {"name": "clones Git d'expérience", "kind": "data", "where": str(cfg.path("experiments", "~/experiments")), "used_by": ["evolution", "agents"], "state": "ok"},
    ]
    if cfg.get("search.url", ""):
        ext.append({"name": "SearXNG", "kind": "service", "where": str(cfg.get("search.url")).split("//")[-1], "used_by": ["guardian"],
                    "state": units.get("fygo-search.service", {}).get("active", "")})
    for key, label, user in (("search.extractor_python", "trafilatura", "guardian"), ("ingest.converter_python", "MarkItDown / pypdf", "ingest"),
                             ("ingest.docling_python", "Docling", "ingest")):
        py = os.path.expanduser(str(cfg.get(key, "") or ""))
        if py:
            ext.append({"name": label, "kind": "tool", "where": str(Path(py).parent.parent).replace(str(Path.home()), "~"), "used_by": [user],
                        "state": "ok" if os.path.exists(py) else "absent"})
    ext.append({"name": "GitHub / Hugging Face (veille)", "kind": "internet", "where": "api.github.com, huggingface.co", "used_by": ["discovery"], "state": "sortant"})
    return ext


# --- composants open source ---------------------------------------------------------------
def _licenses_doc() -> dict[str, str]:
    """Licences consignées dans docs/LICENSES.md (première colonne -> licence)."""
    out = {}
    f = ROOT / "docs" / "LICENSES.md"
    for line in f.read_text().splitlines() if f.exists() else []:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and not set(cells[0]) <= set("-: ") and cells[0] != "Composant":
            out[cells[0].lower()] = cells[1]
    return out


def _dist(venv: Path, name: str) -> dict | None:
    for meta in venv.glob(f"lib/python*/site-packages/{name.replace('-', '_')}-*.dist-info/METADATA"):
        head = meta.read_text(errors="replace").split("\n\n", 1)[0]
        get = lambda k: next((l.split(":", 1)[1].strip() for l in head.splitlines() if l.startswith(k + ":")), "")
        lic = get("License-Expression") or get("License").split("\n")[0][:40] or \
            "; ".join(l.split("::")[-1].strip() for l in head.splitlines() if l.startswith("Classifier: License"))
        return {"version": get("Version"), "license": lic}
    return None


def components(cfg) -> list[dict]:
    doc = _licenses_doc()

    def lic(*keys: str) -> str:
        return next((v for k, v in doc.items() if any(x in k for x in keys)), "")
    out = []
    plan = compute.load_plan(cfg) or {}
    bin_dir = Path(plan.get("llama_bin") or cfg.path("llama_bin", ""))
    ver = _run([str(bin_dir / "llama-server"), "--version"]) or subprocess.run(
        [str(bin_dir / "llama-server"), "--version"], capture_output=True, text=True).stderr if (bin_dir / "llama-server").exists() else ""
    m = re.search(r"build (\d+)", ver or "")
    out.append({"name": "llama.cpp", "kind": "moteur d'inférence", "version": (f"b{m.group(1)}" if m else bin_dir.name.replace("llama-", "")),
                "license": lic("llama.cpp"), "where": str(bin_dir).replace(str(Path.home()), "~"), "source": "binaire" if m else "nom du dossier"})
    mdir = cfg.path("models", "~/models")
    for name, mod in cfg.models().items():
        f = mdir / mod.file if mod.file else None
        out.append({"name": name, "kind": "modèle", "version": mod.file or "distant", "license": mod.license or lic(name.split("-")[0]),
                    "where": f"{f.stat().st_size / 2**30:.1f} Gio" if f and f.exists() else "absent", "source": "registre + fichier"})
    for label, key in (("outils", "search.extractor_python"), ("docling", "ingest.docling_python")):
        py = os.path.expanduser(str(cfg.get(key, "") or ""))
        venv = Path(py).parent.parent if py else None
        for pkg in PACKAGES if venv and venv.exists() else ():
            d = _dist(venv, pkg)
            if d:
                out.append({"name": pkg, "kind": f"paquet ({venv.name})", "version": d["version"], "license": d["license"],
                            "where": str(venv).replace(str(Path.home()), "~"), "source": "métadonnées du paquet"})
    img = _run(["podman", "images", "--format", "{{.Repository}}:{{.Tag}}\t{{.Size}}"])
    for line in img.splitlines():
        repo, _, size = line.partition("\t")
        key = "searxng" if "searxng" in repo else "kyuz0" if "kyuz0" in repo else repo
        out.append({"name": repo.split("/")[-1], "kind": "image de conteneur", "version": repo.split(":")[-1], "license": lic(key),
                    "where": size, "source": "podman images"})
    out.append({"name": "Python", "kind": "socle", "version": sys.version.split()[0], "license": "PSF", "where": sys.executable, "source": "interpréteur"})
    out.append({"name": "SQLite", "kind": "socle", "version": sqlite3.sqlite_version, "license": "domaine public", "where": "bibliothèque standard", "source": "interpréteur"})
    for tool in ("git", "podman", "bwrap"):
        v = _run([tool, "--version"]).split("\n")[0]
        if v:
            out.append({"name": tool, "kind": "socle", "version": re.sub(r"^\D+", "", v), "license": "", "where": shutil.which(tool) or "", "source": f"{tool} --version"})
    return out


# --- services, ressources -----------------------------------------------------------------
def units() -> dict:
    out = {}
    for u in UNITS:
        show = _run(["systemctl", "--user", "show", u, "-p", "ActiveState,UnitFileState,ActiveEnterTimestamp,NRestarts,MemoryCurrent"])
        kv = dict(l.split("=", 1) for l in show.splitlines() if "=" in l)
        out[u] = {"active": kv.get("ActiveState", "inconnu"), "enabled": kv.get("UnitFileState", ""), "since": kv.get("ActiveEnterTimestamp", ""),
                  "restarts": kv.get("NRestarts", ""), "memory_mib": round(int(kv["MemoryCurrent"]) / 2**20) if kv.get("MemoryCurrent", "").isdigit() else None}
    timers = _run(["systemctl", "--user", "list-timers", "--no-pager", "--all"])
    for line in timers.splitlines():
        for u in UNITS:
            if u.endswith(".timer") and u in line:
                out[u]["next"] = " ".join(line.split()[:4])
    return out


def resources(cfg) -> dict:
    mem = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines() if l.split()[1].isdigit()}
    gpu = {}
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        try:
            g = lambda n: int((card / "device" / n).read_text())
            gpu = {"vram_used_gib": round(g("mem_info_vram_used") / 2**30, 1), "vram_total_gib": round(g("mem_info_vram_total") / 2**30, 1),
                   "gtt_used_gib": round(g("mem_info_gtt_used") / 2**30, 1), "busy_percent": g("gpu_busy_percent")}
            break
        except (OSError, ValueError):
            continue
    disk = shutil.disk_usage(Path.home())
    size = lambda p: sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file()) if Path(p).exists() else 0
    return {"ram_total_gib": round(mem["MemTotal"] / 2**20, 1), "ram_available_gib": round(mem["MemAvailable"] / 2**20, 1),
            "swap_used_gib": round((mem["SwapTotal"] - mem["SwapFree"]) / 2**20, 1), "swap_total_gib": round(mem["SwapTotal"] / 2**20, 1),
            "load": [round(x, 2) for x in os.getloadavg()], "cpus": os.cpu_count(), "gpu": gpu,
            "disk_free_gib": round(disk.free / 2**30), "disk_total_gib": round(disk.total / 2**30),
            "models_gib": round(size(cfg.path("models", "~/models")) / 2**30, 1), "db_mib": round(cfg.db_path.stat().st_size / 2**20, 1)}


# --- fonctionnement, performances ---------------------------------------------------------
def performance(store) -> dict:
    now = time.time()
    per: dict = {}
    days: dict = {}
    for r in store.rows("SELECT ts, actor, data FROM events WHERE kind='llm' AND ts > ?", (now - 7 * 86400,)):
        d = json.loads(r["data"])
        u = d.get("usage") or {}
        m = per.setdefault(d.get("model", "?"), {"calls": 0, "prompt": 0, "completion": 0, "seconds": 0.0, "tps": [], "calls_24h": 0, "tokens_24h": 0, "roles": {}})
        tok = (u.get("prompt_tokens") or 0) + (u.get("completion_tokens") or 0)
        m["calls"] += 1; m["prompt"] += u.get("prompt_tokens") or 0; m["completion"] += u.get("completion_tokens") or 0
        m["seconds"] += d.get("seconds") or 0
        if d.get("tps"):
            m["tps"].append(d["tps"])
        if r["ts"] > now - 86400:
            m["calls_24h"] += 1; m["tokens_24h"] += tok
        m["roles"][r["actor"] or "?"] = m["roles"].get(r["actor"] or "?", 0) + 1
        day = time.strftime("%m-%d", time.localtime(r["ts"]))
        days[day] = days.get(day, 0) + tok
    for m in per.values():
        m["mean_tps"] = round(sum(m["tps"]) / len(m["tps"]), 1) if m["tps"] else None
        m["seconds"] = round(m["seconds"]); del m["tps"]
    tools = {r["tool"]: {"n": r["n"], "denied": r["denied"], "errors": r["errors"]} for r in store.rows(
        "SELECT json_extract(data,'$.tool') AS tool, COUNT(*) AS n, SUM(json_extract(data,'$.verdict')='denied') AS denied, "
        "SUM(json_extract(data,'$.verdict')='error') AS errors FROM events WHERE kind='tool' GROUP BY 1 ORDER BY n DESC")}
    missions = store.rows(
        "SELECT m.id, m.status, substr(m.goal,1,90) AS goal, m.ts, ROUND(MAX(e.ts)-MIN(e.ts)) AS seconds, "
        "SUM(e.kind='llm') AS llm_calls, SUM(e.kind='tool') AS tool_calls FROM missions m LEFT JOIN events e ON e.mission_id=m.id "
        "GROUP BY m.id ORDER BY m.id DESC LIMIT 15")
    for m in missions:          # contrôles indépendants (ADR-054) et verdict du relecteur, derniers enregistrés
        ev = {r["kind"]: json.loads(r["data"]) for r in store.rows(
            "SELECT kind, data FROM events WHERE mission_id=? AND kind IN ('checks','review','chat_mission') ORDER BY id", (m["id"],))}
        ck, rv = ev.get("checks"), ev.get("review")
        m["checks"] = None if ck is None else {"ok": ck["ok"], "failed": [f"{c['check']} : {c['detail']}" for c in ck["checks"] if c.get("blocking")],
                                                "n": len(ck["checks"]), "a_posteriori": bool(ck.get("a_posteriori"))}
        m["reviewer_ok"] = None if rv is None else rv.get("reviewer_ok", rv.get("ok"))
        m["from_chat"] = "chat_mission" in ev
    return {"models": per, "tokens_by_day": dict(sorted(days.items())), "tools": tools, "missions": missions,
            "mission_status": {r["status"]: r["n"] for r in store.rows("SELECT status, COUNT(*) AS n FROM missions GROUP BY 1")},
            "bench": store.rows("SELECT model, backend, test, ROUND(value,1) AS value, unit FROM bench WHERE id IN "
                                "(SELECT MAX(id) FROM bench GROUP BY model, backend, test) ORDER BY model, backend, test")}


def incidents(store) -> list[dict]:
    rows = store.rows("SELECT ts, kind, actor, mission_id, data FROM events WHERE kind IN "
                      "('llm_error','step_retry','repair','reasoning_exhausted','tool_call_cut','tool_args_invalid','context_compacted','budget_refused','remote_fallback','mcp_error','budget_alert') "
                      "OR (kind='tool' AND json_extract(data,'$.verdict')='denied') "
                      "OR (kind='mission_end' AND json_extract(data,'$.status')!='done') ORDER BY id DESC LIMIT 60")
    out = []
    for r in rows:
        d = json.loads(r["data"])
        what = d.get("error") or d.get("output") or d.get("status") or d.get("model") or ""
        out.append({"when": time.strftime("%m-%d %H:%M", time.localtime(r["ts"])), "kind": r["kind"] if r["kind"] != "tool" else "refus Guardian",
                    "actor": r["actor"], "mission": r["mission_id"], "detail": str(what)[:160]})
    return out


# --- historique, maturité, évolutions ----------------------------------------------------
def decisions() -> list[dict]:
    f = ROOT / "docs" / "DECISIONS.md"
    text = f.read_text() if f.exists() else ""
    default = (re.search(r"datées du (\d{4}-\d{2}-\d{2})", text) or [None, ""])[1]
    out = []
    for m in re.finditer(r"^(?:\*\*|## )(ADR-(\d+)) — (.+?)(?:\*\*|$)", text, re.M):
        title = m.group(3).strip().rstrip(".")
        date = re.search(r"\((\d{4}-\d{2}-\d{2})\)\s*$", title)
        out.append({"id": m.group(1), "n": int(m.group(2)), "title": re.sub(r"\s*\(\d{4}-\d{2}-\d{2}\)\s*$", "", title), "date": date.group(1) if date else default})
    return sorted(out, key=lambda d: -d["n"])


def commits(n: int = 25) -> list[dict]:
    log = _run(["git", "log", f"-{n}", "--date=format:%m-%d %H:%M", "--format=%h\t%ad\t%s"])
    return [dict(zip(("hash", "when", "subject"), l.split("\t", 2))) for l in log.splitlines() if l.count("\t") >= 2]


def _table(path: Path, first: str) -> list[list[str]]:
    rows, on = [], False
    for line in path.read_text().splitlines() if path.exists() else []:
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else None
        if cells and cells[0] == first:
            on = True
        elif cells and on and not set(cells[0]) <= set("-: "):
            rows.append(cells)
        elif not cells:
            on = False
    return rows


def _intel_runs() -> int:
    """Exécutions terminées de la veille FYGO Intelligence (var/intel.db, lecture seule) ; 0 si la base n'existe pas."""
    import sqlite3
    p = ROOT / "var" / "intel.db"
    if not p.exists():
        return 0
    try:
        c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            return c.execute("SELECT COUNT(*) FROM runs WHERE status='terminé'").fetchone()[0]
        finally:
            c.close()
    except sqlite3.Error:
        return 0


def maturity(store) -> list[dict]:
    """Maturité déclarée dans docs/V0.1.md, à côté de l'usage réellement constaté dans le journal."""
    count = lambda sql: store.rows(sql)[0]["n"]
    usage = {
        "inférence": count("SELECT COUNT(*) AS n FROM events WHERE kind='llm'"),
        "passerelle": count("SELECT COUNT(*) AS n FROM events WHERE kind='llm' AND actor='gateway'"),
        "missions": count("SELECT COUNT(*) AS n FROM missions WHERE status='done'"),
        "guardian": count("SELECT COUNT(*) AS n FROM events WHERE kind='tool'"),
        "mémoire": count("SELECT COUNT(*) AS n FROM memories"),
        "recherche web": count("SELECT COUNT(*) AS n FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='web_search' AND json_extract(data,'$.verdict')='ok'"),
        "ingestion": count("SELECT COUNT(*) AS n FROM memories WHERE kind='doc'"),
        "dépôt git": count("SELECT COUNT(*) AS n FROM events WHERE kind='patch'"),
        "evolution": count("SELECT COUNT(*) AS n FROM experiments"),
        "mcp": count("SELECT COUNT(*) AS n FROM events WHERE kind='mcp'"),
        "veille": count("SELECT COUNT(*) AS n FROM events WHERE kind='watch'") + _intel_runs(),
        "évaluations": count("SELECT COUNT(*) AS n FROM events WHERE kind='eval'"),
        "reprise": count("SELECT COUNT(*) AS n FROM events WHERE kind='mission_resume'"),
    }
    words = (("agents outillés", "missions"), ("dépôt git", "dépôt git"), ("guardian", "guardian"), ("reprise", "reprise"), ("recherche web", "recherche web"),
             ("ingestion", "ingestion"), ("evolution", "evolution"), ("mcp", "mcp"), ("veille", "veille"), ("évaluation", "évaluations"),
             ("mémoire", "mémoire"), ("routage", "passerelle"), ("inférence", "inférence"))
    out = []
    for cells in _table(ROOT / "docs" / "V0.1.md", "Fonction"):
        key = next((k for w, k in words if w in cells[0].lower()), None)
        out.append({"feature": cells[0], "maturity": cells[1].replace("**", ""), "evidence": cells[2] if len(cells) > 2 else "",
                    "journal_count": usage.get(key) if key else None, "journal_key": key})
    return out


def roadmap() -> list[dict]:
    f = ROOT / "docs" / "ROADMAP.md"
    out, cur = [], None
    for line in f.read_text().splitlines() if f.exists() else []:
        if line.startswith("## "):
            cur = {"milestone": line[3:].strip(), "items": []}
            out.append(cur)
        elif cur is not None and line[:1] and line[:1] in "✅🧪⏳":
            for part in re.split(r"(?<=[.;]) (?=[✅🧪⏳])", line):
                cur["items"].append({"status": {"✅": "fait", "🧪": "tests seulement", "⏳": "à faire"}.get(part[:1], "?"), "text": part[1:].strip()})
        elif cur is not None and cur["items"] and line.strip() and not line.startswith("#"):
            cur["items"][-1]["text"] += " " + line.strip()
    return [m for m in out if m["items"]]


def features() -> list[dict]:
    """État déclaré de chaque fonction de la V0.2 (docs/V0.2.md) : opérationnel, expérimental, simulé ou planifié."""
    return [{"feature": c[0].replace("`", ""), "state": c[1].replace("**", "").lower(), "evidence": (c[2] if len(c) > 2 else "").replace("**", "").replace("`", "")} for c in _table(ROOT / "docs" / "V0.2.md", "Fonction")]


def v02(system) -> dict:
    """Modules de la V0.2, lus sur le système : skills, MCP, bases de connaissances, pipelines, adaptateurs, budgets, mode d'orchestration."""
    s, store = system, system.store
    count = lambda sql, a=(): store.rows(sql, a)[0]["n"]
    skills = [dict(c, runs=count("SELECT COUNT(*) AS n FROM events WHERE kind='skill_run' AND json_extract(data,'$.skill')=?", (c["name"],)),
                   selected=count("SELECT COUNT(*) AS n FROM events WHERE kind='skills_selected' AND data LIKE ?", (f'%"{c["name"]}"%',)))
              for c in s.skills.catalog()]
    kbs = [dict(k, searches=count("SELECT COUNT(*) AS n FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='kb_search'")) for k in s.knowledge.list()]
    remote = [{"name": m.name, "provider": s.brain.provider(m), "simulated": s.brain.simulated(m), "price_in": m.price_in, "price_out": m.price_out,
               "reachable": llm.health(*s.cfg.endpoint(m.endpoint)[:1])} for m in s.brain.remote_models("chat")]
    roles = s.cfg.get("guardian.roles", {}) or {}
    agents = [{"role": r, "rights": sorted(v or []), "plannable": r in s.orchestrator.roles(),
               "model": (s.cfg.get("agents.models", {}) or {}).get(r, "routage mesuré"),
               "calls_7d": count("SELECT COUNT(*) AS n FROM events WHERE kind='llm' AND actor=? AND ts > ?", (r, time.time() - 7 * 86400)),
               "active": count("SELECT COUNT(*) AS n FROM events WHERE kind='llm' AND actor=? AND ts > ?", (r, time.time() - 300)) > 0} for r, v in roles.items()]
    return {"mode": s.brain.mode, "skills": skills, "mcp": s.mcp.catalog(), "knowledge": kbs, "pipelines": s.pipelines.catalog(),
            "pipeline_runs": store.rows("SELECT json_extract(data,'$.pipeline') AS pipeline, COUNT(*) AS n, SUM(json_extract(data,'$.ok')) AS ok FROM events WHERE kind='pipeline_run' GROUP BY 1"),
            "adapters": s.adapters.list(), "creative": {**s.creative.catalog(), "last": store.rows(
                "SELECT ts, json_extract(data,'$.model') AS model, json_extract(data,'$.task') AS task, json_extract(data,'$.width') AS width, "
                "json_extract(data,'$.height') AS height, json_extract(data,'$.seconds') AS seconds, json_extract(data,'$.file') AS file "
                "FROM events WHERE kind='media_generated' ORDER BY id DESC LIMIT 8")}, "budget": s.brain.budget.status(), "remote_models": remote, "agent_roles": agents,
            "panels": count("SELECT COUNT(*) AS n FROM events WHERE kind='panel'"), "parallel_groups": count("SELECT COUNT(*) AS n FROM events WHERE kind='parallel'"),
            "features": features()}


# --- sous-système RAG ------------------------------------------------------------------------
def _funcs(path: Path) -> dict[str, ast.AST]:
    """Fonctions et méthodes d'un fichier source, par nom qualifié (`Classe.méthode` ou `fonction`)."""
    out = {}
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return out
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            out[node.name] = node
        elif isinstance(node, ast.ClassDef):
            out.update({f"{node.name}.{f.name}": f for f in node.body if isinstance(f, ast.FunctionDef)})
    return out


def _calls(fn: ast.AST) -> set[str]:
    """Appels écrits dans le corps d'une fonction, sous forme pointée (`self.brain.embed`, `_ingest.convert`)."""
    out = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            parts, f = [], n.func
            while isinstance(f, ast.Attribute):
                parts.append(f.attr)
                f = f.value
            if isinstance(f, ast.Name):
                parts.append(f.id)
                out.add(".".join(reversed(parts)))
    return out


def _default(fn: ast.AST, arg: str):
    a = fn.args
    named = a.args[len(a.args) - len(a.defaults):]
    for x, d in zip(named, a.defaults):
        if x.arg == arg and isinstance(d, ast.Constant):
            return d.value
    return None


# Parcours du RAG. Seuls l'ordre des étapes et leur intitulé sont écrits ici ; chaque étape nomme les fonctions qui la
# réalisent et les appels qui la relient à la suivante : rag() vérifie dans le code que les uns et les autres existent.
RAG_STAGES = [
    {"id": "sources", "label": "Sources", "does": "documents publics déposés dans une base, avec origine et licence",
     "code": [], "calls": {}},
    {"id": "ingestion", "label": "Ingestion", "does": "conversion en texte (PDF, DOCX, HTML…), structure, découpage en extraits",
     "code": ["ingest.convert", "knowledge.structure", "ingest.chunks"],
     "calls": {"knowledge.Knowledge.add": ["_ingest.convert", "structure", "_ingest.chunks"]}},
    {"id": "indexation", "label": "Indexation", "does": "doublons écartés, plein texte FTS5, vecteurs d'embedding, SQLite",
     "code": ["knowledge.Knowledge.add", "knowledge.Knowledge._embed", "brain.Brain.embed"],
     "calls": {"knowledge.Knowledge.add": ["self._embed"], "knowledge.Knowledge._embed": ["self.brain.embed"], "brain.Brain.embed": ["llm.embed"]}},
    {"id": "recherche", "label": "Recherche", "does": "lexicale (BM25) + sémantique (cosinus), fusion des rangs (RRF)",
     "code": ["knowledge.Knowledge.search", "knowledge.Knowledge._vectors"],
     "calls": {"knowledge.Knowledge.search": ["self.brain.embed", "self._vectors"]}},
    {"id": "reranking", "label": "Reranking", "does": "réordonne les meilleurs candidats avec un modèle de reranking local",
     "code": ["brain.Brain.rerank", "llm.rerank"],
     "calls": {"knowledge.Knowledge.search": ["self.brain.rerank"], "brain.Brain.rerank": ["llm.rerank"]}},
    {"id": "contexte", "label": "Contexte", "does": "extraits numérotés, dans la limite d'un budget de caractères",
     "code": ["knowledge.Knowledge.context"], "calls": {"knowledge.Knowledge.answer": ["self.context"]}},
    {"id": "llm", "label": "LLM", "does": "modèle local choisi par le routeur (ou imposé), sur llama-server",
     "code": ["brain.Brain.chat", "llm.chat"], "calls": {"knowledge.Knowledge.answer": ["self.brain.chat"]}},
    {"id": "reponse", "label": "Réponse sourcée", "does": "renvois [n] contrôlés : chaque renvoi doit désigner un extrait fourni",
     "code": ["knowledge.Knowledge.answer"], "calls": {"knowledge.Knowledge.answer": ["self.search"]}},
]
# Fonctions de la V0.2 (docs/V0.2.md) qui donnent l'état déclaré de chaque étape (recherche par mots du libellé).
RAG_FEATURES = {"sources": "Bases de connaissances multiples", "ingestion": "Bases de connaissances multiples",
                "indexation": "Bases de connaissances multiples", "recherche": "Recherche hybride", "reranking": "Recherche hybride",
                "contexte": "Réponses citées", "llm": "Réponses citées", "reponse": "Réponses citées"}
RAG_PLANNED = ("GraphRAG", "FYGO Chat : ajout de documents", "Anonymisation")


def _median(xs):
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    return round(xs[len(xs) // 2], 1) if xs else None


def rag(system) -> dict:
    """Sous-système RAG lu sur le système réel : étapes vérifiées dans le code, composants, bases, usage, évaluations."""
    cfg, store = system.cfg, system.store
    src = {m: _funcs(ROOT / "fygo" / f"{m}.py") for m in ("knowledge", "ingest", "brain", "llm")}

    def find(qual: str):
        mod, name = qual.split(".", 1)
        return src.get(mod, {}).get(name)

    feats = features()
    stages = []
    for s in RAG_STAGES:
        missing = [q for q in s["code"] if find(q) is None]
        absent = [f"{fn} → {c}" for fn, cs in s["calls"].items() for c in cs if find(fn) is None or c not in _calls(find(fn))]
        feat = next((f for f in feats if f["feature"].startswith(RAG_FEATURES[s["id"]])), None)
        stages.append({**{k: s[k] for k in ("id", "label", "does", "code")},
                       "links": [f"{fn} → {c}" for fn, cs in s["calls"].items() for c in cs],
                       "verified": not missing and not absent, "missing": missing + absent,
                       "state": feat["state"] if feat else "non déclaré", "feature": feat["feature"] if feat else ""})

    # composants réellement configurés ou écrits dans le code
    emb = system.brain.available("embedding")
    rer = system.brain.available("rerank")
    ksrc = (ROOT / "fygo" / "knowledge.py").read_text()
    tok = re.search(r"USING fts5\([^)]*tokenize='([^']+)'", ksrc)
    rrf = re.search(r"1 / \((\d+) \+ rank\)", ksrc)
    ans = find("knowledge.Knowledge.answer")
    mt = next((k.value.value for n in ast.walk(ans) if isinstance(n, ast.Call) for k in n.keywords
               if k.arg == "max_tokens" and isinstance(k.value, ast.Constant)), None) if ans else None
    conv = [(label, os.path.expanduser(str(cfg.get(key, "") or ""))) for key, label in
            (("ingest.converter_python", "MarkItDown / pypdf"), ("ingest.docling_python", "Docling (PDF à tableaux)"))]
    components = {
        "sources": [f"{store.rows('SELECT COUNT(*) AS n FROM kb_docs')[0]['n']} documents dans {len(system.knowledge.names())} bases"],
        "ingestion": [f"{label} ({'présent' if py and os.path.exists(py) else 'absent'})" for label, py in conv if py]
                     + [f"extraits de {cfg.get('knowledge.chunk_chars', 1200)} caractères"],
        "indexation": [f"SQLite {cfg.db_path.name} : tables kb_docs, kb_chunks", f"FTS5, tokeniseur « {tok.group(1) if tok else '?'} »",
                       f"embedding : {emb[0].name} ({emb[0].file or 'distant'})" if emb else "embedding : aucun modèle disponible"],
        "recherche": ["BM25 (FTS5)", "cosinus sur vecteurs normalisés (balayage Python)", f"fusion RRF, k = {rrf.group(1) if rrf else '?'}"],
        "reranking": ([f"{rer[0].name} ({rer[0].file})" if rer else "aucun modèle de reranking disponible"]
                      + [f"{'activé' if cfg.get('knowledge.rerank', True) else 'désactivé'}, {cfg.get('knowledge.rerank_pool', 24)} candidats"]),
        "contexte": [f"budget {_default(find('knowledge.Knowledge.context'), 'budget') or '?'} caractères, extraits numérotés [1]…[k]",
                     f"k = {_default(ans, 'k') if ans else '?'} extraits par question"],
        "llm": [f"llama-server {cfg.get('llm_server.host', '127.0.0.1')}:{cfg.get('llm_server.port', 8080)}",
                f"plafond {mt} jetons" if mt else "plafond non lu", f"mode d'orchestration : {system.brain.mode}"],
        "reponse": ["renvois [n] vérifiés contre les extraits fournis", "abstention imposée sans extrait pertinent"],
    }
    for s in stages:
        s["components"] = components.get(s["id"], [])

    # usage réel (journal)
    since = time.time() - 30 * 86400
    chat = [json.loads(r["data"]) for r in store.rows("SELECT data FROM events WHERE kind='chat_rag' AND ts > ? ORDER BY id DESC LIMIT 500", (since,))]
    tim = lambda k: str(_median([(c.get("timings") or {}).get(k) for c in chat])).replace(".", ",")
    adds = store.rows("SELECT COUNT(*) AS n, MAX(ts) AS last, SUM(json_extract(data,'$.duplicates')) AS dup, "
                      "SUM(json_extract(data,'$.embedded')) AS emb, SUM(json_extract(data,'$.chunks')) AS chunks FROM events WHERE kind='kb_add'")[0]
    tools = store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='kb_search'")[0]["n"]
    rag_llm = store.rows("SELECT json_extract(data,'$.model') AS model, COUNT(*) AS n, AVG(json_extract(data,'$.seconds')) AS s "
                         "FROM events WHERE kind='llm' AND actor='rag' GROUP BY 1 ORDER BY 2 DESC")
    models = {}
    for c in chat:
        models[c.get("model")] = models.get(c.get("model"), 0) + 1
    usage = {
        "sources": f"dernier ajout : {time.strftime('%d/%m %H:%M', time.localtime(adds['last']))}" if adds["last"] else "aucun ajout journalisé",
        "ingestion": f"{adds['n']} documents ajoutés ou remplacés (journal)",
        "indexation": f"{adds['chunks'] or 0} extraits indexés, {adds['emb'] or 0} vecteurs, {adds['dup'] or 0} doublons écartés",
        "recherche": f"{len(chat)} questions du chat (30 j) · médiane {tim('total_ms')} ms (lexical {tim('lexical_ms')}, embedding {tim('embed_ms')}, balayage {tim('scan_ms')}) · {tools} recherches d'agents",
        "reranking": f"médiane {tim('rerank_ms')} ms, appliqué à {sum(bool((c.get('timings') or {}).get('reranked')) for c in chat)} questions sur {len(chat)}",
        "contexte": f"{_median([len(c.get('hits') or []) for c in chat])} extraits fournis par question (médiane)",
        "llm": ", ".join(f"{m} : {n}" for m, n in sorted(models.items(), key=lambda x: -x[1])) + " (chat, 30 j)" if models else "aucun appel du chat",
        "reponse": (f"{sum(bool(c.get('cited')) for c in chat)} réponses sur {len(chat)} avec au moins un renvoi valide, "
                    f"{sum(bool(c.get('invalid')) for c in chat)} avec un renvoi inventé" if chat else "aucune réponse journalisée"),
    }
    for s in stages:
        s["usage"] = usage.get(s["id"], "")

    # qui appelle le RAG (lecture du code : appels à knowledge.search / answer / add / context)
    callers = []
    pat = re.compile(r"\b(?:knowledge|kb)\.(search|answer|add|context)\(")
    for f in sorted([*(ROOT / "fygo").glob("*.py"), *(ROOT / "chat").glob("*.py")]):
        if f.name in ("knowledge.py", "dashboard.py"):
            continue
        found = sorted(set(pat.findall(f.read_text())))
        if found:
            rel = str(f.relative_to(ROOT))
            callers.append({"file": rel, "calls": found, "core": rel.startswith("fygo/"),
                            "what": {"fygo/guardian.py": "outil kb_search des agents (droits par rôle)", "fygo/mcp.py": "serveur MCP : fygo_kb_search, fygo_kb_ask",
                                     "fygo/pipeline.py": "pipelines déclaratifs (étape rag)", "fygo/__main__.py": "ligne de commande fygo kb",
                                     "chat/adapter.py": "FYGO Chat (Open WebUI), hors noyau", "chat/validate.py": "validation du chat (comparaison)"}.get(rel, "")})

    # bases : volumes, types de documents, licences, usage
    kbs = []
    for k in system.knowledge.list():
        docs = store.rows("SELECT name, license FROM kb_docs WHERE kb=?", (k["name"],))
        types, lic = {}, {}
        for d in docs:
            ext = (Path(d["name"]).suffix.lstrip(".") or "?").lower()
            types[ext] = types.get(ext, 0) + 1
            lic[d["license"] or "non indiquée"] = lic.get(d["license"] or "non indiquée", 0) + 1
        kbs.append({**k, "types": types, "licenses": lic, "access": "chat" if k["name"] in system.guardian.kb_allowed("chat") else "",
                    "asked_30d": sum(k["name"] in (c.get("kbs") or []) for c in chat),
                    "agent_searches": store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='kb_search' "
                                                 "AND json_extract(data,'$.args.kb')=?", (k["name"],))[0]["n"]})

    # évaluations enregistrées (fichiers produits par evals/rag_eval.py et chat/validate.py)
    evals = {}
    for key, rel in (("rag_eval", "rag-eval.json"), ("chat", "chat-validation.json")):
        f = cfg.path("data", "var") / rel
        try:
            d = json.loads(f.read_text())
            evals[key] = {"file": f"var/{rel}", "date": d.get("date") or (d.get("summary") or {}).get("date"),
                          "retrieval": d.get("retrieval"), "summary": d.get("summary")}
        except (OSError, ValueError):
            evals[key] = None

    # liens d'exécution : le noyau injecte brain, store et guardian dans Knowledge et passe par system.knowledge ; ces
    # liens n'apparaissent donc pas dans les imports. Ils sont lus ici dans le code (attributs appelés, appelants).
    kcalls = set().union(*(_calls(f) for q, f in src["knowledge"].items() if q.startswith("Knowledge.")))
    runtime = [["knowledge", m, f"self.{m}.*"] for m in ("brain", "store", "guardian") if any(c.startswith(f"self.{m}.") for c in kcalls)]
    runtime += [[Path(c["file"]).stem, "knowledge", ", ".join(c["calls"])] for c in callers if c["core"] and Path(c["file"]).stem != "__main__"]
    planned = [f for f in feats if any(f["feature"].startswith(p) for p in RAG_PLANNED) or "RAG" in f["feature"] and f["state"] not in ("opérationnel",)]
    return {"stages": stages, "verified": all(s["verified"] for s in stages), "callers": callers, "runtime": runtime, "knowledge": kbs, "evals": evals,
            "planned": planned, "modules": {"core": ["knowledge", "ingest"], "support": ["brain", "llm", "store"],
                                            "callers": sorted({Path(c["file"]).stem for c in callers if c["core"]})}}


def chat(system) -> dict:
    """FYGO Chat et FYGO Assistant : usage réel (journal) et dernières validations enregistrées."""
    store, since = system.store, time.time() - 30 * 86400
    acts = {}
    for r in store.rows("SELECT data FROM events WHERE kind='chat_assistant' AND ts > ?", (since,)):
        for a in json.loads(r["data"])["actions"]:
            k = acts.setdefault(a["tool"], {"ok": 0, "other": 0})
            k["ok" if a["verdict"] == "ok" or a["verdict"].startswith("proposée") else "other"] += 1
    count = lambda kind: store.rows("SELECT COUNT(*) AS n FROM events WHERE kind=? AND ts > ?", (kind, since))[0]["n"]
    val = {}
    for key, rel in (("rag", "chat-validation.json"), ("assistant", "assistant-validation.json")):
        try:
            d = json.loads((system.cfg.path("data", "var") / rel).read_text())
            val[key] = {"file": f"var/{rel}", "date": d.get("date") or (d.get("summary") or {}).get("date"),
                        **({"passed": d["passed"], "total": d["total"], "rows": [{k: r.get(k) for k in ("scenario", "ok", "tools", "seconds")} for r in d["rows"]]}
                           if key == "assistant" else {"ui_exact": d["summary"]["ui_exact"], "with_answer": d["summary"]["with_answer"]})}
        except (OSError, ValueError, KeyError):
            val[key] = None
    return {"rag_questions": count("chat_rag"), "assistant_turns": count("chat_assistant"), "actions": acts,
            "proposals": count("chat_proposal"), "launched": count("chat_mission"), "validation": val,
            "chat_tools": [t["function"]["name"] for t in system.guardian.tools_for("chat")]}


def _pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, round(q * (len(xs) - 1)))], 2) if xs else None


def operations(system) -> dict:
    """Exploitation (nuit du 18/11) : missions persistantes (états, points de reprise, actions à confirmer), état RÉEL des
    modèles dans le routeur (chargé / occupé, lecture seule), latences et conclusions du chat sur 24 h, erreurs récentes.
    Uniquement des lectures ; chaque bloc dit s'il est réel ou indisponible."""
    from .agents import STATUSES
    from .route import router_state
    store, orch, now = system.store, system.orchestrator, time.time()
    ms = []
    for m in store.rows("SELECT id, ts, goal, status FROM missions ORDER BY id DESC LIMIT 15"):
        mid = m["id"]
        ev = {r["kind"]: r["n"] for r in store.rows(
            "SELECT kind, COUNT(*) AS n FROM events WHERE mission_id=? AND kind IN ('step','step_begin','resume_blocked','mission_resume','cancel_requested') GROUP BY kind", (mid,))}
        plan = store.rows("SELECT data FROM events WHERE mission_id=? AND kind='plan' ORDER BY id DESC LIMIT 1", (mid,))
        planned = len(json.loads(plan[0]["data"]).get("steps") or []) if plan else None
        last = store.rows("SELECT MAX(ts) AS t FROM events WHERE mission_id=?", (mid,))[0]["t"]
        live = orch.liveness(mid) if m["status"] in ("running", "pending") else None
        # processus vivant : ses actions de l'étape en cours ne sont pas « à confirmer » (seulement après un arrêt)
        effects = orch.pending_side_effects(mid) if m["status"] in ("running", "suspended", "failed") and live != "vivante" else []
        ms.append({"id": mid, "goal": m["goal"][:140], "status": m["status"], "statut": STATUSES.get(m["status"], m["status"]),
                   "etapes_validees": ev.get("step", 0), "etapes_prevues": planned, "reprises": ev.get("mission_resume", 0),
                   "reprises_bloquees": ev.get("resume_blocked", 0), "annulation_demandee": bool(ev.get("cancel_requested")),
                   "actions_a_confirmer": len(effects), "inactive_depuis_s": round(now - last) if last else None,
                   "processus": live})
    counts = {r["status"]: r["n"] for r in store.rows("SELECT status, COUNT(*) AS n FROM missions GROUP BY status")}
    state = router_state(system.cfg)
    chat = {}
    for kind in ("chat_assistant", "chat_rag"):
        rows = [json.loads(r["data"]) for r in store.rows("SELECT data FROM events WHERE kind=? AND ts>?", (kind, now - 86400))]
        for exp in (False, True):
            sub = [d for d in rows if bool(d.get("experimental")) == exp]
            if not sub:
                continue
            secs = [d["seconds"] for d in sub if isinstance(d.get("seconds"), (int, float))]
            conc = {}
            for d in sub:
                conc[d.get("conclusion") or "—"] = conc.get(d.get("conclusion") or "—", 0) + 1
            chat[f"{kind}{'_exp' if exp else ''}"] = {"n": len(sub), "mediane_s": _pct(secs, 0.5), "p95_s": _pct(secs, 0.95),
                                                      "erreurs": sum(bool(d.get("error")) for d in sub), "conclusions": conc}
    errs = store.rows("SELECT id, ts, kind, actor, mission_id, data FROM events WHERE ts>? AND (kind IN ('llm_error','error') "
                      "OR (kind='tool' AND json_extract(data,'$.verdict') IN ('error','denied'))) ORDER BY id DESC LIMIT 12", (now - 86400,))
    nerr = store.rows("SELECT kind, COUNT(*) AS n FROM events WHERE ts>? AND (kind IN ('llm_error','error') "
                      "OR (kind='tool' AND json_extract(data,'$.verdict') IN ('error','denied'))) GROUP BY kind", (now - 86400,))
    return {"missions": ms, "missions_par_statut": counts,
            "routeur": {"etat": "indisponible" if "_erreur" in state else "réel", "detail": state.get("_erreur"),
                        "modeles": {k: v for k, v in state.items() if not k.startswith("_")}},
            "chat_24h": chat, "erreurs_24h": {r["kind"]: r["n"] for r in nerr},
            "dernieres_erreurs": [{"ts": e["ts"], "kind": e["kind"], "actor": e["actor"], "mission": e["mission_id"],
                                   "detail": (lambda d: (d.get("tool", "") + " " + str(d.get("error") or d.get("output") or ""))[:200])(json.loads(e["data"]))}
                                  for e in errs]}


def _started(unit: str) -> float | None:
    pid = _run(["systemctl", "--user", "show", unit, "-p", "MainPID"]).split("=")[-1].strip()
    try:
        ticks = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
        boot = next(float(x.split()[1]) for x in Path("/proc/stat").read_text().splitlines() if x.startswith("btime"))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def attention(snap: dict) -> dict:
    """État général (V0.8, 19/11) : ce qui demande une action, avec la commande à lancer — calculé à partir des sections
    déjà mesurées (services, missions, ressources, erreurs) et de trois lectures de plus (code chargé par les services,
    dernière sauvegarde, résultat des minuteries). Lecture seule. Niveaux : crit (agir), warn (vérifier), info (à savoir)."""
    al = []
    add = lambda lvl, what, action="": al.append({"niveau": lvl, "constat": what, "action": action})
    for u, v in (snap.get("units") or {}).items():
        if v.get("active") not in ("active", "activating"):
            add("crit", f"{u} : {v.get('active')}", f"systemctl --user status {u} (redémarrage : décision du propriétaire)")
    for svc in ("fygo-ui", "fygo-chat-adapter"):
        t = _started(svc)
        if t:
            loaded = _run(["git", "log", "-1", f"--before=@{int(t)}", "--format=%h"])
            behind = _run(["git", "rev-list", "--count", f"{loaded}..HEAD", "--", "fygo", "chat"]) if loaded else ""
            if behind.isdigit() and int(behind):
                add("info", f"{svc} exécute {loaded} : {behind} commit(s) de fygo/ ou chat/ pas encore chargés",
                    f"activés au prochain redémarrage de {svc} (décision du propriétaire)")
    for m in (snap.get("operations") or {}).get("missions", []):
        if m["status"] == "suspended":
            add("warn", f"mission {m['id']} suspendue : {m['actions_a_confirmer']} action(s) à vérifier avant reprise",
                f"python3 -m fygo mission --history {m['id']} puis --resume {m['id']} --confirm, ou --cancel {m['id']}")
        elif m["status"] == "running" and m.get("processus") == "arrêtée":
            add("warn", f"mission {m['id']} « en cours » mais son processus est arrêté", f"python3 -m fygo mission --resume {m['id']}")
    backups = sorted(Path.home().glob("backups/fygo-*.db"), key=lambda p: p.stat().st_mtime)
    if not backups:
        add("crit", "aucune sauvegarde de la base trouvée", "python3 -m fygo backup")
    else:
        age = (time.time() - backups[-1].stat().st_mtime) / 3600
        if age > 30:
            add("crit", f"dernière sauvegarde vieille de {age:.0f} h ({backups[-1].name})", "systemctl --user status fygo-backup.timer")
    for job in ("fygo-backup", "fygo-intel-collect", "fygo-intel-synthesis"):
        res = _run(["systemctl", "--user", "show", f"{job}.service", "-p", "Result"]).split("=")[-1].strip()
        if res and res != "success":
            add("warn", f"dernière exécution de {job} : {res}", f"journalctl --user -u {job}.service -n 50")
    errs = (snap.get("operations") or {}).get("erreurs_24h") or {}
    if errs.get("llm_error"):
        add("warn", f"{errs['llm_error']} erreur(s) du serveur de modèles sur 24 h", "section Exploitation, « Erreurs et refus »")
    r = snap.get("resources") or {}
    if r.get("ram_available_gib") is not None and r["ram_available_gib"] < 6:
        add("warn", f"mémoire système disponible : {r['ram_available_gib']} Gio", "modèles chargés : section Exploitation")
    if r.get("swap_total_gib") and r["swap_used_gib"] / r["swap_total_gib"] > 0.8:
        add("warn", f"échange (swap) presque plein : {r['swap_used_gib']} / {r['swap_total_gib']} Gio", "")
    if r.get("disk_free_gib") is not None and r["disk_free_gib"] < 50:
        add("warn", f"disque : {r['disk_free_gib']} Gio libres", "")
    inbox = Path(__file__).resolve().parent.parent / "var" / "kb-inbox"
    if inbox.is_dir():
        for b in sorted(x for x in inbox.iterdir() if x.is_dir()):
            n = sum(1 for f in b.iterdir() if f.is_file())
            if n:
                add("info", f"{n} fichier(s) déposé(s) pour la base {b.name}, non indexé(s)", f"python3 -m fygo kb import {b.name}")
    if _run(["git", "status", "--porcelain"]):
        add("info", "modifications non commitées dans le dépôt", "git status")
    order = {"crit": 0, "warn": 1, "info": 2}
    al.sort(key=lambda x: order[x["niveau"]])
    verdict = "ROUGE" if any(a["niveau"] == "crit" for a in al) else "ORANGE" if any(a["niveau"] == "warn" for a in al) else "VERT"
    return {"verdict": verdict, "alertes": al, "controles": ["services", "code chargé", "missions", "sauvegarde", "minuteries",
                                                             "erreurs du serveur de modèles", "mémoire", "disque", "dépôt"]}


def snapshot(system) -> dict:
    """Toutes les sections du dashboard, mesurées maintenant."""
    cfg, store = system.cfg, system.store
    u = units()
    st = system.status()
    snap = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "version": version_info(), "head": _run(["git", "rev-parse", "--short", "HEAD"]),
            "modules": modules(), "externals": externals(cfg, u), "components": components(cfg), "units": u,
            "models": st["models"], "endpoints": st["endpoints"], "resources": resources(cfg), "performance": performance(store),
            "incidents": incidents(store), "experiments": system.evolution.list(), "decisions": decisions(), "commits": commits(),
            "maturity": maturity(store), "roadmap": roadmap(), "v02": v02(system), "rag": rag(system), "chat": chat(system),
            "agents": {role: sorted(cfg.get(f"guardian.roles.{role}", []) or []) for role in (cfg.get("guardian.roles", {}) or {})},
            "operations": operations(system)}
    snap["attention"] = attention(snap)
    return snap


# V0.28 (M2-R2) : un instantané coûte environ 0,7 s (unités systemd, Git, base). Plusieurs onglets ou un rafraîchissement
# rapproché partagent le même instantané pendant CACHE_S secondes ; un seul calcul à la fois (les autres attendent le résultat).
CACHE_S = 10.0
_cache = {"t": 0.0, "data": None}
_cache_lock = __import__("threading").Lock()


def cached_snapshot(system, ttl: float | None = None) -> dict:
    ttl = CACHE_S if ttl is None else ttl
    with _cache_lock:
        if _cache["data"] is None or time.time() - _cache["t"] > ttl:
            _cache["data"] = snapshot(system)
            _cache["t"] = time.time()
        return _cache["data"]
