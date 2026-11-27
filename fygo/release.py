"""Critères objectifs de fin de la V0.1 (docs/V0.1.md) : chacun est vérifié sur le système réel."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import ROOT
from .dashboard import UNITS

DOCS = ("README.md", "AGENTS.md", "CLAUDE.md", "HANDOVER.md", "ETAT.md", "docs/V0.1.md", "docs/ROADMAP.md", "docs/SECURITY.md",
        "docs/ROLLBACK.md", "docs/DECISIONS.md", "docs/BENCHMARKS.md", "docs/INSTALLATIONS.md", "docs/LICENSES.md")


ETAT_MAX_LIGNES = 150
ETAT_SECTIONS = ("## Production", "## Fonctions", "## Mission en cours", "## En attente du propriétaire",
                 "## Prochaine action autorisée")


def etat_ok(path: Path, now: float | None = None, max_age_h: float = 24) -> tuple[bool, str]:
    """Critère 10 : ETAT.md présent, modifié depuis moins de 24 h, au plus 150 lignes, sections obligatoires présentes."""
    if not path.exists():
        return False, "ETAT.md absent"
    age = ((time.time() if now is None else now) - path.stat().st_mtime) / 3600
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
    missing = [h for h in ETAT_SECTIONS if not any(l.startswith(h) for l in text.splitlines())]
    if not text.strip():
        return False, "ETAT.md vide"
    if lines > ETAT_MAX_LIGNES:
        return False, f"ETAT.md invalide : {lines} lignes (max {ETAT_MAX_LIGNES})"
    if missing:
        return False, "ETAT.md invalide : sections absentes : " + ", ".join(missing)
    if age >= max_age_h:
        return False, f"ETAT.md périmé : {age:.1f} h"
    return True, f"ETAT.md : {age:.1f} h, {lines} lignes"


def _run(cmd: list[str], timeout: float = 300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=ROOT)


def _get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except OSError:
        return 0, b""


def tests_ignores(sortie: str) -> list[str]:
    """Motifs des tests ignorés dans la sortie verbeuse d'unittest (un motif par test ignoré)."""
    return re.findall(r"\.\.\. skipped '(.*)'$", sortie, re.M)


def criteria(s) -> list[tuple[str, bool, str]]:
    out = []
    add = lambda name, ok, detail="": out.append((name, bool(ok), detail))
    store, cfg = s.store, s.cfg

    t = _run([sys.executable, "-m", "unittest", "discover", "-v", "-s", "tests", "-t", "."], timeout=900)   # 20/11 : 631 tests ≈ 310 s
    m = re.search(r"Ran (\d+) tests", t.stderr)
    ign = tests_ignores(t.stderr)                   # M1-C (M1-R4) : tests ignorés publiés ; un test « [production] » ignoré = échec
    prod_ign = [r for r in ign if "[production]" in r]
    add("1. Tests unitaires", t.returncode == 0 and not prod_ign,
        (f"{m.group(1)} tests" if m else t.stderr[-120:]) + (f" ; {len(ign)} ignoré(s) : " + " · ".join(sorted(set(ign))) if ign else " ; 0 ignoré")
        + (f" ; IGNORÉS DE PRODUCTION : {len(prod_ign)}" if prod_ign else "")
        + ("" if t.returncode == 0 else " ; en échec : " + " · ".join(re.findall(r"^(?:FAIL|ERROR): (\S+)", t.stderr, re.M)[:8])))

    from .doctor import checks
    ko = [n for n, ok, _ in checks(s) if ok is False]
    add("2. Diagnostic (doctor)", not ko, ", ".join(ko))

    bad = [u for u in UNITS if _run(["systemctl", "--user", "is-active", u]).stdout.strip() != "active"
           or _run(["systemctl", "--user", "is-enabled", u]).stdout.strip() != "enabled"]
    linger = "Linger=yes" in _run(["loginctl", "show-user", os.environ.get("USER", ""), "-p", "Linger"]).stdout
    from chat.profil import ecarts, environnement_unite    # M1-C (M1-R2) : l'unité de l'adaptateur suit le profil versionné
    try:
        derive = ecarts(environnement_unite())
    except Exception as e:                                     # systemctl indisponible : dit, pas masqué
        derive = [f"profil non vérifiable : {type(e).__name__}"]
    add("3. Services, minuteries, persistance", not bad and linger and not derive,
        ", ".join(bad) + ("" if linger else " linger absent") + (" ; dérive du profil rc5 : " + " · ".join(derive) if derive else " ; profil rc5 conforme"))

    # « réelle » = menée par un modèle : une mission sans appel de modèle (essai technique) ne compte pas
    done = {r["id"] for r in store.rows("SELECT id FROM missions WHERE status='done' AND id IN (SELECT mission_id FROM events WHERE kind='llm')")}
    has = lambda sql: {r["mission_id"] for r in store.rows(sql)} & done
    web = has("SELECT DISTINCT mission_id FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='web_search' AND json_extract(data,'$.verdict')='ok'")
    repo = has("SELECT DISTINCT mission_id FROM events WHERE kind='patch'")
    doc = has("SELECT DISTINCT mission_id FROM events WHERE kind IN ('step','review') AND data LIKE '%[doc ·%'")
    simple = done - web - repo - doc
    kinds = {"simple": simple, "recherche web": web, "dépôt Git": repo, "document cité": doc}
    add("4. Une mission réelle réussie de chaque type", all(kinds.values()),
        " ; ".join(f"{k} : n°{min(v)}" if v else f"{k} : aucune" for k, v in kinds.items()))

    scores = store.scores()
    missing = [f"{n}/{c}" for n, mod in cfg.models().items() if "chat" in mod.capabilities and mod.file for c in ("agent", "agent_long") if c not in scores.get(n, {})]
    add("5. Scores agent et agent_long par modèle", not missing, ", ".join(missing))

    backups = sorted(cfg.path("backups", "~/backups").glob("fygo-*.db"))
    ok, detail = False, "aucune sauvegarde"
    if backups:
        age = (time.time() - backups[-1].stat().st_mtime) / 3600
        with sqlite3.connect(f"file:{backups[-1]}?mode=ro", uri=True) as db:
            integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        ok, detail = age < 24 and integrity == "ok", f"{backups[-1].name}, {age:.1f} h, intégrité {integrity}"
    add("6. Sauvegarde récente et intègre", ok, detail)

    remotes, dirty = _run(["git", "remote"]).stdout.strip(), _run(["git", "status", "--porcelain"]).stdout.strip()
    add("7. Aucun dépôt distant, arbre propre", not remotes and not dirty, ("distant : " + remotes if remotes else "") + (f" {len(dirty.splitlines())} fichier(s) non commité(s)" if dirty else ""))

    ports = {str(cfg.get("llm_server.port", 8080)), str(cfg.get("ui.port", 8090))}
    if cfg.get("search.url", ""):
        ports.add(str(cfg.get("search.url")).rsplit(":", 1)[-1].strip("/"))
    exposed = [l.split()[3] for l in _run(["ss", "-ltnH"]).stdout.splitlines()
               if len(l.split()) > 3 and l.split()[3].rsplit(":", 1)[-1] in ports and not l.split()[3].startswith(("127.", "[::1]"))]
    base = f"http://{cfg.get('ui.host', '127.0.0.1')}:{cfg.get('ui.port', 8090)}"
    code, _ = _get(base + "/v1/models")
    add("8. Écoute locale seulement, passerelle fermée sans clé", not exposed and code == 401, f"exposé : {exposed} " if exposed else f"sans clé : HTTP {code}")

    code, body = _get(base + "/api/dashboard")
    if code == 401:                                     # identité web activée ([ui] auth = "session") : lecture locale
        from .dashboard import snapshot
        from .system import System
        code, body = 200, json.dumps(snapshot(System(cfg)), default=str)
    empty = ["injoignable"]
    if code == 200:
        d = json.loads(body)
        empty = [k for k in ("modules", "externals", "components", "units", "models", "resources", "performance", "decisions", "commits", "maturity", "roadmap", "agents")
                 if not d.get(k)] + ([] if d.get("performance", {}).get("models") else ["performance.models"])
        page, _ = _get(base + "/dashboard")
        empty += [] if page == 200 else ["page /dashboard"]
    add("9. Dashboard alimenté par des données réelles", not empty, ", ".join(empty))

    absent = [f for f in DOCS if not (ROOT / f).exists()]
    etat, detail = etat_ok(ROOT / "ETAT.md")              # L0 (ADR-082) : la fraîcheur porte sur ETAT.md, plus sur HANDOVER.md
    add("10. Documentation de reprise à jour", not absent and etat, ", ".join(absent) or detail)
    from .version import info
    v = info()
    log = (ROOT / "docs" / "CHANGELOG.md").read_text()
    miss = list(v["problems"]) + [f"CHANGELOG sans section {x}" for x in [v["stable"]] + [x for x in (v.get("production"), v["development"]) if x]
                                  if not re.search(rf"^## {re.escape(x)}\b", log, re.M)]
    add("11. Version cohérente (source unique, étiquette Git, CHANGELOG)", not miss, "; ".join(miss) or v["label"])
    return out


def run(s) -> int:
    res = criteria(s)
    for name, ok, detail in res:
        print(("OK  " if ok else "KO  ") + name + (f" — {detail}" if detail else ""))
    ko = sum(not ok for _, ok, _ in res)
    print(f"\n{ko} critère(s) non satisfait(s)." if ko else "\nTous les critères de la V0.1 sont satisfaits.")
    return 1 if ko else 0
