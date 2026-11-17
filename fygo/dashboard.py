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

from . import __version__, compute, llm
from .config import ROOT

UNITS = ("fygo-llm.service", "fygo-ui.service", "fygo-search.service", "fygo-backup.timer", "fygo-watch.timer")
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
        "veille": count("SELECT COUNT(*) AS n FROM events WHERE kind='watch'"),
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


def snapshot(system) -> dict:
    """Toutes les sections du dashboard, mesurées maintenant."""
    cfg, store = system.cfg, system.store
    u = units()
    st = system.status()
    return {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "version": __version__, "head": _run(["git", "rev-parse", "--short", "HEAD"]),
            "modules": modules(), "externals": externals(cfg, u), "components": components(cfg), "units": u,
            "models": st["models"], "endpoints": st["endpoints"], "resources": resources(cfg), "performance": performance(store),
            "incidents": incidents(store), "experiments": system.evolution.list(), "decisions": decisions(), "commits": commits(),
            "maturity": maturity(store), "roadmap": roadmap(), "v02": v02(system),
            "agents": {role: sorted(cfg.get(f"guardian.roles.{role}", []) or []) for role in (cfg.get("guardian.roles", {}) or {})}}
