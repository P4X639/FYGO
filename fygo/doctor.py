"""Diagnostic de l'environnement : à lancer après installation, et hors bac à sable pour
valider ce que l'agent constructeur n'a pas pu tester (GPU, isolation bwrap, Podman, systemd)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from . import compute
from .system import System


def _run(cmd: list[str], env=None, timeout: int = 30) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"{type(e).__name__}: {e}"


def checks(s: System) -> list[tuple[str, bool | None, str]]:
    """[(nom, ok | None si facultatif et absent, détail)]"""
    cfg, out = s.cfg, []
    server = cfg.path("llama_bin", "") / "llama-server"
    rc, txt = _run([str(server), "--version"], env=compute.llama_env(cfg))
    out.append(("moteur llama-server", rc == 0, txt.splitlines()[0] if txt else str(server)))
    rc, txt = _run([str(server), "--list-devices"], env=compute.llama_env(cfg))
    devices = [l.strip() for l in txt.split("Available devices:")[-1].splitlines() if l.strip() and "(none)" not in l]
    out.append(("périphérique GPU vu par llama.cpp", bool(devices), "; ".join(devices) or "aucun (inférence CPU seulement)"))
    out.append(("/dev/dri présent", Path("/dev/dri").exists(), ""))
    for name, m in cfg.models().items():
        if m.file:
            f = cfg.path("models", "~/models") / m.file
            out.append((f"modèle {name}", f.exists(), f"{f.stat().st_size / 1e9:.1f} Go" if f.exists() else f"absent: {f}"))
    st = compute.system_status()
    out.append(("mémoire système libre ≥ 8 Gio", st.get("ram_available_gb", 0) >= 8, f"{st.get('ram_available_gb')} Gio"))
    out.append(("disque libre ≥ 50 Gio", st.get("disk_free_gb", 0) >= 50, f"{st.get('disk_free_gb')} Gio"))
    out.append(("isolation bwrap du code des agents", s.guardian.bwrap_ok(),
                "" if s.guardian.bwrap_ok() else "indisponible : py_run sera refusé (normal dans le bac à sable Claude Code)"))
    ep = s.status()["endpoints"]
    out.append(("serveur d'inférence en ligne", ep.get("local", False), "" if ep.get("local") else "lancer: python3 -m fygo serve-llm"))
    key = cfg.key_file("local")
    out.append(("clé d'API locale protégée", bool(key and key.exists() and (key.stat().st_mode & 0o077) == 0) if key and key.exists() else None,
                str(key) if key else "non configurée"))
    if shutil.which("podman"):
        rc, txt = _run(["podman", "info", "--format", "{{.Host.Security.Rootless}}"])
        out.append(("podman rootless", rc == 0 and "true" in txt, txt.splitlines()[-1][:120] if txt else ""))
    else:
        out.append(("podman rootless", None, "podman absent"))
    rc, txt = _run(["systemctl", "--user", "is-active", "fygo-llm.service"])
    out.append(("service fygo-llm", True if txt == "active" else None, txt.splitlines()[-1][:80] if txt else ""))
    url = cfg.get("search.url", "")
    if url:
        import urllib.request
        try:
            with urllib.request.urlopen(url.rstrip("/") + "/healthz", timeout=5) as r:
                up = r.status == 200
        except OSError:
            up = False
        out.append(("recherche web locale (SearXNG)", True if up else None, url if up else f"{url} injoignable — scripts/searxng.sh start"))
    rc, txt = _run(["git", "remote"], )
    out.append(("aucun dépôt Git distant", rc == 0 and txt == "", txt or ""))
    return out


def run(s: System) -> int:
    failed = 0
    for name, ok, detail in checks(s):
        mark = "OK  " if ok else ("--  " if ok is None else "KO  ")
        failed += ok is False
        print(f"{mark}{name}" + (f" — {detail}" if detail else ""))
    print(f"\n{failed} point(s) en échec." if failed else "\nTout est en ordre.")
    return 1 if failed else 0
