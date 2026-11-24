"""FYGO Compute : pilotage de llama-server (mode routeur) et mesures llama-bench."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import threading
import time
from pathlib import Path

from .config import Config


def llama_env(cfg: Config, bin_dir: Path | None = None) -> dict:
    env = dict(os.environ)
    b = str(bin_dir or cfg.path("llama_bin", "~/upstream/llama.cpp"))
    env["LD_LIBRARY_PATH"] = b + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    return env


def local_models(cfg: Config, profile: str | None = None) -> dict:
    """Modèles locaux dont le fichier existe et qui sont admis par le profil courant."""
    profile = profile or effective_profile(cfg)
    plan = (load_plan(cfg) or {}).get("models", {}) if cfg.profile == "auto" else {}
    out = {}
    for name, m in cfg.models().items():
        if not m.file:
            continue
        if name in plan:
            pass  # le plan mesuré fait foi : ce modèle a une configuration validée sur cette machine
        elif m.profiles and profile not in m.profiles:
            continue
        if (cfg.path("models", "~/models") / m.file).exists():
            out[name] = m
    return out


def write_preset(cfg: Config, profile: str | None = None) -> Path:
    """Génère le fichier INI de préréglages du routeur llama-server à partir du registre."""
    auto = (profile or cfg.profile) == "auto"
    profile = effective_profile(cfg) if auto else (profile or cfg.profile)
    prof = cfg.get(f"profiles.{profile}", {}) or {}
    plan = (load_plan(cfg) or {}).get("models", {}) if auto else {}
    lines = ["; généré par fygo.compute — ne pas modifier à la main", "version = 1", ""]
    for name, m in local_models(cfg, profile).items():
        lines.append(f"[{name}]")
        lines.append(f"model = {cfg.path('models', '~/models') / m.file}")
        lines.append(f"ctx-size = {m.ctx}")
        if "embeddings" not in m.extra:
            # mesuré : avec plusieurs emplacements, le contexte (KV unifié) est partagé et les caches des
            # conversations précédentes le saturent (« Context size has been exceeded ») ; un seul
            # emplacement garantit tout le contexte à chaque requête, les autres attendent leur tour
            lines.append(f"parallel = {int(cfg.get('llm_server.parallel', 1))}")
            # V0.19 (candidat, désactivé par défaut) : micro-lot de lecture d'invite ; mesuré le 23/11 sur gpt-oss-20b,
            # invite RAG de 5 187 jetons : premier jeton 2 503 → 2 258 ms (−9,8 %) avec 2 048 (docs/V019-PERFORMANCES.md)
            ub = int(cfg.get("llm_server.ubatch", 0) or 0)
            if ub > 0 and profile != "cpu":
                lines.append(f"ubatch-size = {ub}")
                lines.append(f"batch-size = {max(ub, 2048)}")
            per_model = cfg.get("llm_server.reasoning_budgets", {}) or {}      # réglage par modèle, prioritaire
            budget = int(per_model.get(name, cfg.get("llm_server.reasoning_budget", -1)))
            if budget >= 0:
                # mesuré (suite longue, 16/11) : Qwen3.6 épuise 8 192 jetons en réflexion sans jamais agir ;
                # un budget borne la réflexion et le message invite le modèle à passer à l'action
                lines.append(f"reasoning-budget = {budget}")
                lines.append("reasoning-budget-message = Budget de réflexion épuisé : passe à l'action maintenant, par étapes courtes.")
        tuned = {"n-gpu-layers": plan[name]["ngl"], "threads": plan[name]["threads"]} if name in plan else {}
        if tuned.get("n-gpu-layers") == 0 or (not tuned and prof.get("n-gpu-layers") == 0):
            tuned["device"] = "none"  # CPU pur, y compris dans un serveur compilé pour le GPU
        for k, v in {**prof, **tuned, **m.extra}.items():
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
    plan = load_plan(cfg) if (profile or cfg.profile) == "auto" else None
    bin_dir = Path(plan["llama_bin"]) if plan and plan.get("llama_bin") and not os.environ.get("FYGO_LLAMA_BIN") else cfg.path("llama_bin", "")
    return [
        str(bin_dir / "llama-server"),
        "--host", str(s.get("host", "127.0.0.1")), "--port", str(s.get("port", 8080)),
        "--models-preset", str(write_preset(cfg, profile)),
        "--models-max", str(s.get("models_max", 2)),
        "--models-memory-margin", str(s.get("memory_margin_mib", 0)),
        "--sleep-idle-seconds", str(s.get("sleep_idle_seconds", 900)),
        "--no-webui", "--jinja", *auth,
    ]


def serve(cfg: Config, profile: str | None = None, log: Path | None = None) -> subprocess.Popen:
    out = open(log or (cfg.data_dir / "llama-server.log"), "ab")
    return subprocess.Popen(server_cmd(cfg, profile), env=llama_env(cfg), stdout=out, stderr=subprocess.STDOUT)


def backends(cfg: Config) -> dict[str, Path]:
    """Builds llama.cpp déclarés dans [backends] (nom -> dossier) ; à défaut, le build par défaut."""
    decl = cfg.get("backends", {}) or {"default": str(cfg.path("llama_bin", ""))}
    return {k: Path(os.path.expanduser(v)) for k, v in decl.items()}


def devices(bin_dir: Path) -> list[str]:
    """Périphériques d'accélération vus par un build (vide = CPU seulement ou build inutilisable)."""
    env = dict(os.environ, LD_LIBRARY_PATH=str(bin_dir))
    try:
        p = subprocess.run([str(bin_dir / "llama-server"), "--list-devices"], env=env, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if p.returncode != 0 or "Available devices:" not in p.stdout + p.stderr:
        return []
    tail = (p.stdout + p.stderr).split("Available devices:")[-1]
    return [l.strip() for l in tail.splitlines() if l.strip() and "(none)" not in l]


def _vram_used() -> int:
    """Mémoire GPU utilisée (VRAM dédiée + GTT, c.-à-d. mémoire système prêtée au GPU), en octets."""
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        try:
            return sum(int((card / f"device/mem_info_{k}_used").read_text()) for k in ("vram", "gtt"))
        except Exception:
            continue
    return 0


def bench(cfg: Config, model_file: Path, *, ngl: int = 0, threads: int = 16, prompt: int | str = 512,
          gen: int = 128, reps: int = 2, timeout: int = 3600, bin_dir: Path | None = None) -> list[dict]:
    """Exécute llama-bench ; retourne [{test, tps, stddev, peak_rss_gb, peak_vram_gb, seconds, ...}].
    `prompt` accepte une liste « 512,4096 » pour mesurer aussi le contexte long."""
    bin_dir = bin_dir or cfg.path("llama_bin", "")
    cmd = [str(bin_dir / "llama-bench"), "-m", str(model_file), "-ngl", str(ngl),
           "-t", str(threads), "-p", str(prompt), "-n", str(gen), "-r", str(reps), "-o", "json"]
    if ngl == 0:
        # sans cela, un build GPU délègue encore des opérations au périphérique : la « base CPU » serait fausse
        cmd += ["-dev", "none"]
    env = dict(os.environ, LD_LIBRARY_PATH=str(bin_dir))
    vram0, peak, rss_peak, stop = _vram_used(), [0], [0], threading.Event()
    t0 = time.time()
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def sample():  # pics de VRAM (sysfs) et de mémoire résidente du processus (/proc), échantillonnés
        while not stop.wait(0.5):
            peak[0] = max(peak[0], _vram_used() - vram0)
            try:
                with open(f"/proc/{proc.pid}/status") as f:
                    rss_peak[0] = max(rss_peak[0], next(int(l.split()[1]) for l in f if l.startswith("VmRSS")))
            except (OSError, StopIteration):
                pass

    threading.Thread(target=sample, daemon=True).start()
    try:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise RuntimeError(f"llama-bench : délai dépassé ({timeout}s)")
    finally:
        stop.set()
    if proc.returncode != 0:
        raise RuntimeError(f"llama-bench a échoué ({proc.returncode}): {stderr[-800:]}")
    rss = rss_peak[0] / 2**20
    results = []
    for r in json.loads(stdout[stdout.find("["):]):
        kind = "prompt" if r.get("n_gen", 0) == 0 else "generation"
        results.append({"test": f"{kind}_p{r.get('n_prompt')}_n{r.get('n_gen')}", "kind": kind,
                        "n_prompt": r.get("n_prompt"), "tps": r.get("avg_ts"), "stddev": r.get("stddev_ts"),
                        "backend": "cpu" if ngl == 0 else str(r.get("backends", "")).lower(),
                        "ngl": ngl, "threads": threads, "build": r.get("build_commit"),
                        "peak_rss_gb": round(rss, 1), "peak_vram_gb": round(peak[0] / 2**30, 1),
                        "seconds": round(time.time() - t0, 1)})
    return results


PLAN = "compute-plan.json"


def load_plan(cfg: Config) -> dict | None:
    f = cfg.data_dir / PLAN
    try:
        return json.loads(f.read_text()) if f.exists() else None
    except json.JSONDecodeError:
        return None


def choose(measures: list[dict]) -> dict:
    """Choisit la configuration d'un modèle parmi des mesures {backend, ngl, threads, gen_tps,
    prompt_tps, long_prompt_tps, ok, ...}. Critère : latence estimée d'un échange type
    (4 000 jetons d'invite + 400 générés) ; une configuration instable au contexte long est écartée."""
    def latency(m):
        return 4000 / m["long_prompt_tps"] + 400 / m["gen_tps"]
    stable = [m for m in measures if m.get("ok") and m.get("gen_tps") and m.get("long_prompt_tps")]
    if not stable:
        return {}
    best = min(stable, key=latency)
    return {**best, "latency_s": round(latency(best), 1)}


def autotune(cfg: Config, store=None, models: list[str] | None = None, log=print) -> dict:
    """Mesure chaque modèle local sur chaque backend utilisable, choisit la meilleure
    configuration par modèle et le build du serveur, écrit var/compute-plan.json."""
    all_models = {n: m for n, m in cfg.models().items()
                  if m.file and "chat" in m.capabilities and (cfg.path("models", "~/models") / m.file).exists()
                  and (not models or n in models)}
    cpu_threads = int((cfg.get("profiles.cpu", {}) or {}).get("threads", 16))
    gpu_threads = int((cfg.get("profiles.gpu", {}) or {}).get("threads", 8))
    builds = backends(cfg)
    configs = [("cpu", next(iter(builds.values())), 0, cpu_threads)]
    skipped = {}
    for name, d in builds.items():
        devs = devices(d)
        if devs:
            configs.append((name, d, 999, gpu_threads))
        else:
            skipped[name] = "aucun périphérique d'accélération visible (ou build inutilisable)"
    ram_gb = system_status().get("ram_total_gb", 0)
    plan = {"measured_at": time.strftime("%Y-%m-%d %H:%M:%S"), "skipped_backends": skipped, "models": {}, "measures": []}
    for mname, m in all_models.items():
        f = cfg.path("models", "~/models") / m.file
        cands = []
        for bname, bdir, ngl, threads in configs:
            entry = {"model": mname, "backend": bname if ngl else "cpu", "bin": str(bdir), "ngl": ngl, "threads": threads}
            if ngl == 0 and f.stat().st_size / 2**30 > 0.6 * ram_gb:
                entry.update(ok=False, error="modèle trop volumineux pour la mémoire système (risque de swap)")
            else:
                try:
                    res = bench(cfg, f, ngl=ngl, threads=threads, prompt="512,4096", gen=128, bin_dir=bdir)
                    by = {(r["kind"], r["n_prompt"]): r for r in res}
                    entry.update(ok=True, gen_tps=by[("generation", 0)]["tps"], prompt_tps=by[("prompt", 512)]["tps"],
                                 long_prompt_tps=by[("prompt", 4096)]["tps"], gen_stddev=by[("generation", 0)]["stddev"],
                                 peak_rss_gb=res[0]["peak_rss_gb"], peak_vram_gb=res[0]["peak_vram_gb"], seconds=res[0]["seconds"])
                    if store:
                        for r in res:
                            store.bench_add(mname, entry["backend"], r["test"], r["tps"], "t/s", r)
                except Exception as e:  # un backend qui plante est une mesure de stabilité, pas une erreur fatale
                    entry.update(ok=False, error=str(e)[-300:])
            log(json.dumps(entry, ensure_ascii=False))
            cands.append(entry)
            plan["measures"].append(entry)
        best = choose(cands)
        if best:
            plan["models"][mname] = best
    # un seul serveur = un seul build : celui qui sert le mieux l'ensemble des modèles retenus
    gpu_builds = [v["bin"] for v in plan["models"].values() if v["ngl"]]
    plan["llama_bin"] = max(set(gpu_builds), key=gpu_builds.count) if gpu_builds else str(next(iter(builds.values())))
    for mname, v in plan["models"].items():  # un modèle dont le meilleur build n'est pas celui du serveur retombe sur sa mesure avec ce build, sinon CPU
        if v["ngl"] and v["bin"] != plan["llama_bin"]:
            alt = choose([c for c in plan["measures"] if c["model"] == mname and (c["bin"] == plan["llama_bin"] or c["ngl"] == 0)])
            if alt:
                plan["models"][mname] = alt
    (cfg.data_dir / PLAN).write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    return plan


def effective_profile(cfg: Config) -> str:
    """Profil effectif : cpu, gpu, ou — en mode auto — déduit du plan mesuré puis du matériel visible."""
    prof = cfg.profile
    if prof != "auto":
        return prof
    plan = load_plan(cfg)
    if plan and plan.get("models"):
        return "gpu" if any(v["ngl"] for v in plan["models"].values()) else "cpu"
    return "gpu" if Path("/dev/dri").exists() else "cpu"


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
