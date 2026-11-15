"""FYGO Compute : pilotage de llama-server (mode routeur) et mesures llama-bench."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
from pathlib import Path

from .config import Config


def llama_env(cfg: Config) -> dict:
    env = dict(os.environ)
    b = str(cfg.path("llama_bin", "~/upstream/llama.cpp"))
    env["LD_LIBRARY_PATH"] = b + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    return env


def local_models(cfg: Config, profile: str | None = None) -> dict:
    """Modèles locaux dont le fichier existe et qui sont admis par le profil courant."""
    profile = profile or cfg.profile
    out = {}
    for name, m in cfg.models().items():
        if not m.file or (m.profiles and profile not in m.profiles):
            continue
        if (cfg.path("models", "~/models") / m.file).exists():
            out[name] = m
    return out


def write_preset(cfg: Config, profile: str | None = None) -> Path:
    """Génère le fichier INI de préréglages du routeur llama-server à partir du registre."""
    profile = profile or cfg.profile
    prof = cfg.get(f"profiles.{profile}", {}) or {}
    lines = ["; généré par fygo.compute — ne pas modifier à la main", "version = 1", ""]
    for name, m in local_models(cfg, profile).items():
        lines.append(f"[{name}]")
        lines.append(f"model = {cfg.path('models', '~/models') / m.file}")
        lines.append(f"ctx-size = {m.ctx}")
        for k, v in {**prof, **m.extra}.items():
            lines.append(f"{k} = {v}")
        lines.append("")
    path = cfg.data_dir / f"llama-preset-{profile}.ini"
    path.write_text("\n".join(lines))
    return path


def server_cmd(cfg: Config, profile: str | None = None) -> list[str]:
    s = cfg.get("llm_server", {}) or {}
    auth = []
    key_file = cfg.key_file("local")
    if key_file:  # clé locale aléatoire : empêche une page web ouverte sur la machine d'appeler le serveur
        if not key_file.exists():
            key_file.parent.mkdir(parents=True, exist_ok=True)
            key_file.touch(mode=0o600)
            key_file.write_text(secrets.token_urlsafe(32) + "\n")
        auth = ["--api-key-file", str(key_file)]
    return [
        str(cfg.path("llama_bin", "") / "llama-server"),
        "--host", str(s.get("host", "127.0.0.1")), "--port", str(s.get("port", 8080)),
        "--models-preset", str(write_preset(cfg, profile)),
        "--models-max", str(s.get("models_max", 2)),
        "--sleep-idle-seconds", str(s.get("sleep_idle_seconds", 900)),
        "--no-webui", "--jinja", *auth,
    ]


def serve(cfg: Config, profile: str | None = None, log: Path | None = None) -> subprocess.Popen:
    out = open(log or (cfg.data_dir / "llama-server.log"), "ab")
    return subprocess.Popen(server_cmd(cfg, profile), env=llama_env(cfg), stdout=out, stderr=subprocess.STDOUT)


def bench(cfg: Config, model_file: Path, *, ngl: int = 0, threads: int = 16, prompt: int = 512,
          gen: int = 128, reps: int = 2, timeout: int = 1800) -> list[dict]:
    """Exécute llama-bench et retourne [{test, tps, stddev, backend, ...}]."""
    cmd = [str(cfg.path("llama_bin", "") / "llama-bench"), "-m", str(model_file), "-ngl", str(ngl),
           "-t", str(threads), "-p", str(prompt), "-n", str(gen), "-r", str(reps), "-o", "json"]
    p = subprocess.run(cmd, env=llama_env(cfg), capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"llama-bench a échoué ({p.returncode}): {p.stderr[-800:]}")
    start = p.stdout.find("[")
    results = []
    for r in json.loads(p.stdout[start:]):
        test = "prompt" if r.get("n_gen", 0) == 0 else "generation"
        results.append({"test": f"{test}_p{r.get('n_prompt')}_n{r.get('n_gen')}", "tps": r.get("avg_ts"),
                        "stddev": r.get("stddev_ts"), "backend": r.get("backends", ""),
                        "ngl": r.get("n_gpu_layers"), "threads": r.get("n_threads"),
                        "build": r.get("build_commit")})
    return results


def system_status() -> dict:
    """Mémoire système et VRAM (si visible) en Gio — lecture seule de /proc et /sys."""
    out: dict = {}
    try:
        with open("/proc/meminfo") as f:
            mem = {l.split(":")[0]: int(l.split()[1]) for l in f if ":" in l}
        out["ram_total_gb"] = round(mem["MemTotal"] / 2**20, 1)
        out["ram_available_gb"] = round(mem["MemAvailable"] / 2**20, 1)
    except Exception:
        pass
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        try:
            total = int((card / "device/mem_info_vram_total").read_text())
            used = int((card / "device/mem_info_vram_used").read_text())
            out["vram_total_gb"] = round(total / 2**30, 1)
            out["vram_used_gb"] = round(used / 2**30, 1)
        except Exception:
            continue
    out["gpu_device_visible"] = Path("/dev/dri").exists()
    try:
        st = os.statvfs(os.path.expanduser("~"))
        out["disk_free_gb"] = round(st.f_bavail * st.f_frsize / 2**30, 1)
    except Exception:
        pass
    return out
