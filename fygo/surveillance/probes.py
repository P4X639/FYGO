"""Lectures de la machine pour la surveillance (V0.18) — LECTURE SEULE.

Chaque accès passe par `Env`, que les tests et les scénarios remplacent : aucun appel au modèle, aucune requête qui
chargerait un modèle (le routeur n'est interrogé que par `GET /models` et `GET /health`), aucune écriture hors de
var/surveillance.db, aucun redémarrage. Les bases fygo.db et intel.db sont ouvertes en lecture seule (mode=ro).
"""
from __future__ import annotations

import json
import os
import resource
import shutil
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

SHOW_PROPS = ("LoadState", "ActiveState", "SubState", "MainPID", "ExecMainStartTimestamp", "ExecMainStartTimestampMonotonic", "NRestarts",
              "Result", "MemoryCurrent", "CPUUsageNSec", "UnitFileState", "LastTriggerUSec", "NextElapseUSecRealtime",
              "ExecMainStatus", "InactiveEnterTimestamp")


class Env:
    """Accès réels. Toutes les méthodes renvoient une valeur « absente » (None, {}, []) plutôt que de lever."""

    def __init__(self, home: Path | None = None):
        self.home = home or Path.home()

    def now(self) -> float:
        return time.time()

    def run(self, cmd: list[str], timeout: float = 10) -> str | None:
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
        except (OSError, subprocess.SubprocessError):
            return None
        return p.stdout if p.returncode == 0 else (p.stdout or None)

    def systemd(self, unit: str) -> dict:
        out = self.run(["systemctl", "--user", "show", unit, "-p", ",".join(SHOW_PROPS)], timeout=8)
        if out is None:
            return {}
        kv = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
        return kv if kv.get("ActiveState") else {}

    def http(self, url: str, timeout: float = 5.0, headers: dict | None = None) -> dict:
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read(262144)
                return {"code": r.status, "latence_s": round(time.perf_counter() - t0, 4), "corps": body}
        except urllib.error.HTTPError as e:
            return {"code": e.code, "latence_s": round(time.perf_counter() - t0, 4), "corps": b""}
        except Exception as e:                                              # noqa: BLE001 — injoignable, délai dépassé…
            return {"code": None, "latence_s": round(time.perf_counter() - t0, 4), "erreur": type(e).__name__}

    def read(self, path: str | Path) -> str | None:
        try:
            return Path(path).read_text(errors="replace")
        except OSError:
            return None

    def glob(self, base: str | Path, pattern: str) -> list[Path]:
        try:
            return sorted(Path(base).glob(pattern))
        except OSError:
            return []

    def stat(self, path: Path):
        try:
            return path.stat()
        except OSError:
            return None

    def disk(self, path: Path) -> dict:
        try:
            d = shutil.disk_usage(path)
            return {"total": d.total, "libre": d.free}
        except OSError:
            return {}

    def sqlite_ro(self, path: Path) -> sqlite3.Connection | None:
        if not path.exists():
            return None
        try:
            c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=3)
            c.row_factory = sqlite3.Row
            return c
        except sqlite3.Error:
            return None

    def journal(self, unit: str, after: float | None, since: str, grep: str, limit: int = 500) -> tuple[list[dict], float | None]:
        """Entrées du journal utilisateur d'une unité postérieures à l'horodatage `after` (ou depuis `since`), filtrées
        par motif. Reprise par horodatage : les curseurs de journald combinés à --grep se sont révélés non fiables (23/11).
        Lecture seule."""
        cmd = ["journalctl", "--user", "-u", unit, "--no-pager", "-o", "json", "--output-fields=MESSAGE,PRIORITY", "-n", str(limit),
               "--since", f"@{after:.6f}" if after else since]
        if grep:
            cmd += ["--grep", grep]
        out = self.run(cmd, timeout=20)
        if out is None:
            return [], after
        entries, top = [], after
        for line in out.splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            ts = int(e.get("__REALTIME_TIMESTAMP", 0)) / 1e6
            if after and ts <= after:
                continue
            msg = e.get("MESSAGE")
            if isinstance(msg, list):                                       # message binaire : octets
                msg = bytes(x & 255 for x in msg if isinstance(x, int)).decode(errors="replace")
            entries.append({"ts": ts, "message": str(msg or ""),
                            "priorite": int(e["PRIORITY"]) if str(e.get("PRIORITY", "")).isdigit() else None})
            top = max(top or 0, ts)
        return entries, top

    def git(self, root: Path, *args: str) -> str | None:
        out = self.run(["git", "-C", str(root), *args], timeout=10)
        return out.strip() if out is not None else None

    def process_start(self, pid: int) -> float | None:
        try:
            ticks = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
            boot = next(float(x.split()[1]) for x in Path("/proc/stat").read_text().splitlines() if x.startswith("btime"))
            return boot + ticks / os.sysconf("SC_CLK_TCK")
        except (OSError, ValueError, IndexError, StopIteration):
            return None

    def pid_alive(self, pid: int) -> bool:
        return Path(f"/proc/{pid}").exists()

    def router_models(self, cfg) -> dict:
        """États des modèles d'après le routeur : GET /models seulement (aucun chargement)."""
        from ..resources import router_models
        return router_models(cfg)

    def llm_processes(self, port: int) -> dict:
        from ..resources import processes
        return processes(port)

    def self_usage(self) -> dict:
        r = resource.getrusage(resource.RUSAGE_SELF)
        return {"cpu_s": r.ru_utime + r.ru_stime, "rss_kio": r.ru_maxrss}


# --- lecteurs purs (texte → valeurs), testables sans machine ----------------------------------------------------------
def meminfo(text: str | None) -> dict:
    if not text:
        return {}
    m = {l.split(":")[0]: int(l.split()[1]) for l in text.splitlines() if ":" in l and l.split()[1].isdigit()}
    if "MemTotal" not in m:
        return {}
    return {"ram_totale_gio": m["MemTotal"] / 2**20, "ram_disponible_gio": m.get("MemAvailable", 0) / 2**20,
            "swap_total_gio": m.get("SwapTotal", 0) / 2**20,
            "swap_utilise_gio": (m.get("SwapTotal", 0) - m.get("SwapFree", 0)) / 2**20}


def cpu_counters(text: str | None) -> tuple[int, int] | None:
    """(temps total, temps inactif) en tics depuis /proc/stat."""
    if not text or not text.startswith("cpu "):
        return None
    v = [int(x) for x in text.splitlines()[0].split()[1:]]
    idle = v[3] + (v[4] if len(v) > 4 else 0)
    return sum(v[:8]), idle


def cpu_percent(prev: list | None, cur: tuple | None) -> float | None:
    if not prev or not cur or cur[0] <= prev[0]:
        return None                                                         # première mesure ou compteur remis à zéro
    return round(100.0 * (1 - (cur[1] - prev[1]) / (cur[0] - prev[0])), 1)


def systemd_ts(value: str | None) -> float | None:
    """« Mon 2026-11-23 14:16:02 CET » → horodatage ; vide ou « n/a » → None."""
    if not value or value in ("n/a", "0"):
        return None
    parts = value.split()
    try:
        return time.mktime(time.strptime(" ".join(parts[1:3]), "%Y-%m-%d %H:%M:%S"))
    except (ValueError, IndexError):
        return None
