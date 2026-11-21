"""FYGO Creative : génération multimédia locale derrière une interface unique (docs/CREATIVE.md).

Un moteur est un programme local lancé isolé (bwrap, sans réseau, GPU visible) ; un modèle est déclaré dans
`[creative.models.<nom>]` avec ses tâches, sa licence et ses fichiers. `generate()` choisit le modèle, prend le verrou
des charges lourdes du GPU, lance le moteur et journalise la provenance (modèle, licence, consigne, graine, empreinte).
Aucun fournisseur distant : rien ne sort de la machine.
"""
from __future__ import annotations

import fcntl
import hashlib
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

TASKS = ("txt2img", "img2img", "inpaint", "outpaint", "upscale", "txt2vid", "img2vid")
EDIT_TASKS = ("img2img", "inpaint", "outpaint", "upscale")       # partent d'une image existante (fygo/creative_edit.py)


class CreativeError(Exception):
    pass


class Creative:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store

    # --- registre -----------------------------------------------------------------
    def _x(self, p: str) -> Path:
        return Path(os.path.expanduser(str(p)))

    def enabled(self) -> bool:
        return bool(self.cfg.get("creative.enabled", False))

    def engine(self, name: str) -> dict:
        e = dict(self.cfg.get(f"creative.engines.{name}", {}) or {})
        e["ready"] = bool(e.get("bin")) and self._x(e["bin"]).is_file()
        return e

    def models(self) -> dict[str, dict]:
        out = {}
        for name, m in (self.cfg.get("creative.models", {}) or {}).items():
            files = {k: str(self._x(v)) for k, v in (m.get("files", {}) or {}).items()}
            missing = [k for k, v in files.items() if not Path(v).is_file()]
            out[name] = {**m, "name": name, "files": files, "missing": missing,
                         "ready": not missing and self.engine(m.get("engine", "")).get("ready", False)}
        return out

    def pick(self, task: str, model: str | None = None) -> dict:
        """Modèle prêt pour cette tâche : celui demandé, sinon le moins gourmand en mémoire."""
        ms = self.models()
        if model:
            if model not in ms:
                raise CreativeError(f"modèle multimédia inconnu : {model}")
            cands = [ms[model]]
        else:
            cands = sorted(ms.values(), key=lambda m: float(m.get("memory_gb", 99)))
        for m in cands:
            if task in (m.get("tasks") or []) and m["ready"]:
                return m
        raise CreativeError(f"aucun modèle prêt pour la tâche « {task} » (fichiers ou moteur absents, ou tâche non prise en charge)")

    def check_size(self, w: int, h: int) -> None:
        cap = int(self.cfg.get("creative.max_pixels", 1536 * 1536))
        if w % 16 or h % 16 or w * h > cap or min(w, h) < 256:
            raise CreativeError(f"dimensions refusées ({w} × {h}) : multiples de 16, 256 au moins, {cap} pixels au plus")

    def admission(self, task: str = "txt2img", model: str | None = None) -> dict:
        """Peut-on générer maintenant, sans gêner le LLM ni une mesure en cours ? Lecture seule, rien n'est réservé.
        Mémoire GPU libre et RAM disponible (le modèle déborde sur la RAM avec --offload-to-cpu) ≥ besoin déclaré du modèle
        (`memory_gb`) + marge ; aucune évaluation ni autoréglage en cours ; aucune autre génération (verrou)."""
        from . import compute
        reasons, info = [], {}
        try:
            m = self.pick(task, model)
            need = float(m.get("memory_gb", 8))
            info.update(model=m["name"], need_gb=need)
        except CreativeError as e:
            return {"ok": False, "reasons": [str(e)]}
        if not self.enabled():
            reasons.append("FYGO Creative est désactivé")
        margin = float(self.cfg.get("creative.gpu_margin_gb", 4))
        st = compute.system_status()
        if st.get("vram_total_gb") is not None:
            free = round(st["vram_total_gb"] - st["vram_used_gb"], 1)
            info.update(vram_free_gb=free, vram_total_gb=st["vram_total_gb"])
            if free < need + margin:
                reasons.append(f"mémoire GPU libre insuffisante : {free} Gio pour {need + margin:g} nécessaires ({need:g} + marge {margin:g})")
        else:
            reasons.append("mémoire GPU illisible : génération refusée par prudence")
        ram = st.get("ram_available_gb")
        info["ram_available_gb"] = ram
        if ram is not None and ram < need + margin:
            reasons.append(f"RAM disponible insuffisante : {ram} Gio pour {need + margin:g} nécessaires")
        busy = []
        for pat in self.cfg.get("creative.busy_units", ["fygo-eval*", "fygo-autotune*", "fygo-bench*"]) or []:
            try:
                r = subprocess.run(["systemctl", "--user", "list-units", "--state=active", "--no-legend", "--plain", pat],
                                   capture_output=True, text=True, timeout=10)
                busy += [l.split()[0] for l in r.stdout.splitlines() if l.strip()]
            except (OSError, subprocess.SubprocessError):
                pass
        if busy:
            reasons.append("mesure en cours sur le GPU : " + ", ".join(busy))
        lock = self.cfg.data_dir / "gpu-heavy.lock"
        if lock.exists():
            with open(lock) as fh:
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(fh, fcntl.LOCK_UN)
                except OSError:
                    reasons.append("une génération multimédia est déjà en cours")
        out = {"ok": not reasons, "reasons": reasons, "margin_gb": margin, **info}
        if any(r.startswith("mémoire GPU libre insuffisante") for r in reasons) and self.cfg.get("resources.propose_on_refusal", True):
            # V0.12 : au lieu d'un refus sec, ce que le gestionnaire de ressources PROPOSERAIT (décharger un modèle inactif,
            # ou attendre). Lecture seule : rien n'est déchargé, la décision reste humaine (docs/V012-RESSOURCES.md).
            try:
                from .resources import propose
                p = propose(self.cfg, "video" if task in ("txt2vid", "img2vid") else "image")
                out["proposition"] = {k: p.get(k) for k in ("decision", "raisons", "actions", "mode", "execute")}
            except Exception as e:                       # noqa: BLE001 — la proposition ne doit jamais casser l'admission
                out["proposition"] = {"erreur": f"{type(e).__name__}: {str(e)[:120]}"}
        return out

    def catalog(self) -> dict:
        runs = self.store.rows("SELECT json_extract(data,'$.model') AS model, COUNT(*) AS n, ROUND(AVG(json_extract(data,'$.seconds')),1) AS seconds "
                               "FROM events WHERE kind='media_generated' GROUP BY 1")
        return {"enabled": self.enabled(), "engines": {n: self.engine(n) for n in (self.cfg.get("creative.engines", {}) or {})},
                "models": [{k: m.get(k) for k in ("name", "engine", "tasks", "license", "memory_gb", "ready", "missing")} for m in self.models().values()],
                "runs": runs, "tasks": list(TASKS)}

    # --- exécution ----------------------------------------------------------------
    def _sandbox(self, engine_dir: Path, model_dirs: set[Path], out_dir: Path, protect: tuple = ()) -> list[str]:
        """bwrap : système en lecture seule, comptes utilisateurs masqués, GPU visible, pas de réseau, écriture dans le seul dossier de sortie.
        `protect` : fichiers du dossier de sortie remontés en lecture seule par-dessus (versions précédentes d'une image éditée)."""
        if not shutil.which("bwrap"):
            raise CreativeError("exécution isolée indisponible (bwrap)")
        cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/", "/", "--dev-bind", "/dev", "/dev", "--proc", "/proc",
               "--tmpfs", "/tmp", "--tmpfs", "/home", "--tmpfs", "/mnt", "--tmpfs", "/media", "--ro-bind", str(engine_dir), str(engine_dir)]
        for d in sorted(model_dirs):
            cmd += ["--ro-bind", str(d), str(d)]
        cmd += ["--bind", str(out_dir), str(out_dir)]
        for f in protect:
            cmd += ["--ro-bind", str(f), str(f)]
        return cmd + ["--chdir", str(out_dir)]

    def generate(self, task: str, prompt: str, out_dir: Path, *, name: str = "image.png", width: int = 0, height: int = 0, steps: int = 0,
                 seed: int = 42, model: str | None = None, negative: str = "", frames: int = 0, mission_id: int | None = None, actor: str = "",
                 init_img: Path | None = None, mask: Path | None = None, strength: float | None = None, preprocess: tuple = (),
                 protect: tuple = ()) -> dict:
        """`init_img`, `mask`, `strength`, `preprocess` : tâches d'édition (EDIT_TASKS) ; l'image d'entrée et le masque doivent être
        dans `out_dir` (seul dossier visible du moteur), la sortie ne doit pas exister (jamais d'écrasement)."""
        if not self.enabled():
            raise CreativeError("FYGO Creative est désactivé ([creative] enabled = false)")
        if task not in TASKS:
            raise CreativeError(f"tâche inconnue : {task}")
        if not prompt.strip():
            raise CreativeError("consigne vide")
        m = self.pick(task, model)
        eng = self.engine(m["engine"])
        w, h = int(width or m.get("width", 768)), int(height or m.get("height", 768))
        self.check_size(w, h)
        out_dir = Path(out_dir).resolve()
        out = out_dir / Path(name).name                      # jamais de sous-chemin fourni par l'appelant
        video = task in ("txt2vid", "img2vid")
        if out.suffix.lower() not in ((".webm", ".webp", ".avi") if video else (".png", ".jpg", ".webp")):
            raise CreativeError("extension de sortie refusée")
        frames = max(5, min(int(frames or m.get("frames", 33)), int(self.cfg.get("creative.max_frames", 81)))) if video else 0
        edit_args, edit_info = [], {}
        if task in EDIT_TASKS:
            if init_img is None:
                raise CreativeError(f"la tâche « {task} » exige une image d'entrée")
            if out.exists():
                raise CreativeError(f"{out.name} existe déjà : une édition n'écrase jamais une version")
            inputs = {"-i": Path(init_img).resolve(), **({"--mask": Path(mask).resolve()} if mask else {})}
            for flag, f in inputs.items():
                if f.parent != out_dir or not f.is_file():
                    raise CreativeError("image d'entrée ou masque hors du dossier de travail")
                edit_args += [flag, str(f)]
            s_ = 0.75 if strength is None else float(strength)
            if not 0.05 <= s_ <= 1.0:
                raise CreativeError("force hors de [0,05 ; 1]")
            edit_args += ["--strength", f"{s_:.2f}"]
            for rule in preprocess:
                if not re.fullmatch(r"[a-z_=,#0-9A-Fa-f-]+", rule):
                    raise CreativeError("règle de prétraitement refusée")
                edit_args += ["--image-preprocess", rule]
            edit_info = {"strength": round(s_, 2), "init_sha256": hashlib.sha256(inputs["-i"].read_bytes()).hexdigest(),
                         **({"mask_sha256": hashlib.sha256(inputs["--mask"].read_bytes()).hexdigest()} if mask else {})}
        elif init_img or mask:
            raise CreativeError(f"la tâche « {task} » ne prend pas d'image d'entrée")
        binp = self._x(eng["bin"]).resolve()
        args = [str(binp)]
        for k, v in m["files"].items():
            args += [f"--{k}", v]
        args += ["-p", prompt, "-o", str(out), "-W", str(w), "-H", str(h), "--steps", str(int(steps or m.get("steps", 20))),
                 "--cfg-scale", str(m.get("cfg_scale", 1.0)), "-s", str(int(seed)), *[str(a) for a in (m.get("extra_args") or [])]]
        if negative or m.get("negative"):
            args += ["-n", negative or str(m["negative"])]
        if video:
            args += ["-M", "vid_gen", "--video-frames", str(frames), "--fps", str(int(m.get("fps", 16)))]
        args += edit_args
        cmd = self._sandbox(binp.parent, {Path(v).parent for v in m["files"].values()}, out_dir, tuple(protect)) + args
        lock = self.cfg.data_dir / "gpu-heavy.lock"      # une seule charge lourde multimédia à la fois
        lock.parent.mkdir(parents=True, exist_ok=True)
        with open(lock, "w") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise CreativeError("le GPU est déjà pris par une génération multimédia") from None
            t0 = time.time()
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=float(self.cfg.get("creative.timeout", 900)),
                               env={"PATH": "/usr/bin:/bin", "LD_LIBRARY_PATH": str(binp.parent), "HOME": "/tmp"})
            dt = time.time() - t0
        if p.returncode != 0 or not out.is_file():
            tail = (p.stderr or p.stdout or "")[-600:]
            self.store.event("media_error", {"model": m["name"], "task": task, "code": p.returncode, "tail": tail}, mission_id, actor)
            raise CreativeError(f"le moteur a échoué (code {p.returncode}) : {tail[-300:]}")
        info = {"task": task, "model": m["name"], "engine": m["engine"], "license": m.get("license", ""), "prompt": prompt[:500], "seed": int(seed),
                "width": w, "height": h, "steps": int(steps or m.get("steps", 20)), "frames": frames, "seconds": round(dt, 1), "file": out.name,
                "bytes": out.stat().st_size, "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), **edit_info}
        self.store.event("media_generated", info, mission_id, actor)
        return {**info, "path": str(out), "log_tail": (p.stderr or p.stdout or "")[-1500:]}
