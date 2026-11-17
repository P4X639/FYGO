"""Lot A — inventaire de référence, daté et comparable : matériel, modèles (lus dans l'en-tête GGUF), moteurs, services,
conteneurs, dépendances, composants FYGO, capacités déclarées, mesures disponibles.

Lecture seule : /proc, /sys, en-têtes de fichiers, `--version` des binaires déjà installés, `systemctl --user`, `podman`.
Les valeurs instantanées (mémoire libre, disque libre) sont rangées sous « mesures » et ignorées par la comparaison.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import time
from pathlib import Path

from ..config import ROOT

VOLATILE = ("mesures",)
GGUF_TYPES = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
# general.file_type (llama.cpp, enum llama_ftype) : seulement les valeurs établies ; sinon le nom de fichier fait foi
FTYPE = {0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 7: "Q8_0", 8: "Q5_0", 9: "Q5_1", 10: "Q2_K", 11: "Q3_K_S", 12: "Q3_K_M",
         13: "Q3_K_L", 14: "Q4_K_S", 15: "Q4_K_M", 16: "Q5_K_S", 17: "Q5_K_M", 18: "Q6_K", 32: "BF16"}
QUANT_RX = re.compile(r"(?i)(?:^|[-_.])((?:UD-)?(?:I?Q\d(?:_[0-9A-Z]+)*|MXFP4|BF16|F16|F32|FP8))(?=[-_.]|\.gguf$)")


def _run(cmd: list[str], timeout: int = 20, env: dict | None = None) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def gguf_header(path: Path, wanted: tuple = ("general.", "context_length", "expert_count", "block_count")) -> dict:
    """Métadonnées utiles de l'en-tête GGUF (lecture seule, s'arrête avant le vocabulaire)."""
    out: dict = {}
    with open(path, "rb") as f:
        if f.read(4) != b"GGUF":
            return {"erreur": "pas un fichier GGUF"}
        version, = struct.unpack("<I", f.read(4))
        n_tensors, n_kv = struct.unpack("<QQ", f.read(16))
        out["gguf_version"], out["tensors"] = version, n_tensors

        def s() -> str:
            n, = struct.unpack("<Q", f.read(8))
            return f.read(n).decode("utf-8", "replace")

        def val(t: int):
            if t == 8:
                return s()
            if t == 9:
                et, n = struct.unpack("<IQ", f.read(12))
                if et in GGUF_TYPES:
                    f.seek(struct.calcsize(GGUF_TYPES[et]) * n, 1)
                elif et == 8:                                 # vocabulaire : chaînes sautées sans les décoder
                    for _ in range(n):
                        k, = struct.unpack("<Q", f.read(8))
                        f.seek(k, 1)
                else:
                    for _ in range(n):
                        val(et)
                return f"[{n}]"
            fmt = GGUF_TYPES[t]
            return struct.unpack(fmt, f.read(struct.calcsize(fmt)))[0]

        for _ in range(min(n_kv, 4096)):
            key = s()
            t, = struct.unpack("<I", f.read(4))
            v = val(t)                                        # le vocabulaire est sauté ; general.file_type vient souvent après
            if any(w in key for w in wanted) and not str(v).startswith("["):
                out[key] = v
    return out


def model_entry(name: str, m, models_dir: Path) -> dict:
    e = {"nom": name, "endpoint": m.endpoint, "fichier": m.file or None, "capacites": list(m.capabilities or []),
         "contexte_configure": getattr(m, "ctx", None), "licence": getattr(m, "license", None) or None}
    if not m.file:
        e["nature"] = "simulé" if "sim" in (m.endpoint or "") else "distant"
        return e
    f = models_dir / m.file
    e["nature"] = "local"
    if not f.exists():
        e["present"] = False
        return e
    st = f.stat()
    e.update(present=True, taille_gio=round(st.st_size / 2**30, 2), modifie=time.strftime("%Y-%m-%d", time.localtime(st.st_mtime)))
    q = QUANT_RX.search(f.name)
    e["quantification_nom"] = q.group(1).upper() if q else None
    try:
        h = gguf_header(f)
        e["architecture"] = h.get("general.architecture")
        e["nom_interne"] = h.get("general.name")
        e["taille_annoncee"] = h.get("general.size_label")
        ft = h.get("general.file_type")
        e["file_type"] = ft
        e["quantification_entete"] = FTYPE.get(ft) if ft is not None else None
        arch = h.get("general.architecture") or ""
        e["contexte_entraine"] = h.get(f"{arch}.context_length")
        e["experts"] = h.get(f"{arch}.expert_count")
        e["couches"] = h.get(f"{arch}.block_count")
        e["gguf_version"] = h.get("gguf_version")
    except Exception as ex:                                  # fichier tronqué, format inattendu : noté, jamais bloquant
        e["erreur_entete"] = f"{type(ex).__name__}: {ex}"[:160]
    return e


def hardware() -> dict:
    hw: dict = {"noyau": platform.release(), "systeme": _os_name()}
    try:
        cpu = Path("/proc/cpuinfo").read_text()
        hw["cpu"] = re.search(r"model name\s*:\s*(.+)", cpu).group(1).strip()
        hw["coeurs_logiques"] = os.cpu_count()
    except Exception:
        pass
    try:
        mem = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l}
        hw["ram_systeme_gio"] = round(mem["MemTotal"] / 2**20, 1)
        hw["swap_gio"] = round(mem.get("SwapTotal", 0) / 2**20, 1)
    except Exception:
        pass
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        d = card / "device"
        try:
            hw["gpu_pci"] = (d / "vendor").read_text().strip() + ":" + (d / "device").read_text().strip()
            hw["gpu_vram_dediee_gio"] = round(int((d / "mem_info_vram_total").read_text()) / 2**30, 1)
            hw["gpu_gtt_gio"] = round(int((d / "mem_info_gtt_total").read_text()) / 2**30, 1)
            hw["gpu_pilote"] = Path(os.path.realpath(d / "driver")).name
            break
        except Exception:
            continue
    disks = []
    for mount in sorted({"/", str(Path.home()), str(Path.home() / "models")}):
        try:
            st = os.statvfs(mount)
            disks.append({"chemin": mount, "taille_gio": round(st.f_blocks * st.f_frsize / 2**30)})
        except OSError:
            pass
    hw["stockage"] = disks
    return hw


def _os_name() -> str:
    try:
        return re.search(r'PRETTY_NAME="([^"]+)"', Path("/etc/os-release").read_text()).group(1)
    except Exception:
        return platform.platform()


def engines(cfg) -> list[dict]:
    from .. import compute
    out = []
    for name, bin_dir in compute.backends(cfg).items():
        exe = bin_dir / "llama-server"
        e = {"nom": f"llama.cpp ({name})", "chemin": str(bin_dir).replace(str(Path.home()), "~"), "present": exe.exists()}
        if exe.exists():
            txt = _run([str(exe), "--version"], env=compute.llama_env(cfg, bin_dir))
            m = re.search(r"build (\d+), commit ([0-9a-f]+)", txt) or re.search(r"version: (\d+) \(([0-9a-f]+)\)", txt)
            e["version"] = f"b{m.group(1)}" if m else (txt.splitlines()[0][:80] if txt else None)
            e["commit"] = m.group(2) if m else None
            e["peripheriques"] = compute.devices(bin_dir)
        out.append(e)
    for name, eng in (cfg.get("creative.engines", {}) or {}).items():
        b = Path(os.path.expanduser(eng.get("bin", "")))
        out.append({"nom": f"{name} (images)", "chemin": str(b).replace(str(Path.home()), "~"), "present": b.exists(),
                    "version": eng.get("version"), "licence": eng.get("license")})
    return out


def services() -> list[dict]:
    txt = _run(["systemctl", "--user", "list-units", "--all", "--plain", "--no-legend", "fygo-*"])
    out = []
    for line in txt.splitlines():
        p = line.split(None, 4)
        if len(p) >= 4 and not p[0].startswith(("fygo-bench", "fygo-mission", "fygo-media")):
            out.append({"unite": p[0], "etat": p[2], "sous_etat": p[3]})
    timers = _run(["systemctl", "--user", "list-timers", "--all", "--plain", "--no-legend", "fygo-*"])
    out += [{"unite": t, "etat": "minuterie"} for t in re.findall(r"(fygo-[\w-]+\.timer)", timers)]
    return out


def containers() -> list[dict]:
    if not shutil.which("podman"):
        return []
    try:
        rows = json.loads(_run(["podman", "ps", "-a", "--format", "json"]) or "[]")
    except ValueError:
        return []
    return [{"nom": (r.get("Names") or ["?"])[0], "image": r.get("Image"), "etat": r.get("State")} for r in rows]


def python_envs(cfg) -> list[dict]:
    """Paquets des environnements Python déclarés dans fygo.toml (versions lues par importlib.metadata)."""
    seen, out = set(), []
    keys = ("ingest.converter_python", "ingest.docling_python", "search.extractor_python")
    for k in keys:
        py = os.path.expanduser(cfg.get(k, "") or "")
        if not py or py in seen or not Path(py).exists():
            continue
        seen.add(py)
        txt = _run([py, "-I", "-c", "import importlib.metadata as m, json; print(json.dumps(sorted({d.metadata['Name']: d.version for d in m.distributions()}.items())))"], timeout=60)
        try:
            pk = dict(json.loads(txt.splitlines()[-1]))
        except (ValueError, IndexError):
            pk = {}
        out.append({"python": py.replace(str(Path.home()), "~"), "cle": k, "paquets": len(pk),
                    "principaux": {n: v for n, v in pk.items() if n.lower() in ("torch", "transformers", "docling", "markitdown", "trafilatura", "selenium", "numpy")}})
    return out


def capabilities() -> list[dict]:
    """Registre des capacités déclarées (docs/V0.2.md) : opérationnel / expérimental / simulé / planifié."""
    p = ROOT / "docs" / "V0.2.md"
    rx = re.compile(r"^\| (.+?) \| (opérationnel|expérimental|simulé|planifié)[^|]*\| (.*?) \|$")
    return [{"capacite": m.group(1), "statut": m.group(2), "preuve": m.group(3)[:200]}
            for m in map(rx.match, p.read_text().splitlines()) if m] if p.exists() else []


def benchmarks(s) -> dict:
    st = s.store
    rows = st.rows("SELECT model, test, value, unit, backend, MAX(ts) AS ts FROM bench GROUP BY model, test, backend ORDER BY ts DESC LIMIT 40")
    scores = st.rows("SELECT model, category, score, n, tps, suite, ts FROM model_scores ORDER BY ts DESC LIMIT 40")
    files = {}
    for name in ("autobase-eval", "fygo-docs-eval", "v08-ui-validation", "chat-validation-v08", "choice-validation"):
        f = s.cfg.data_dir / f"{name}.json"
        if f.exists():
            files[name] = time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime))
    return {"bench": [dict(r, ts=round(r["ts"])) for r in rows], "scores": [dict(r, ts=round(r["ts"])) for r in scores], "validations": files}


def fygo_components(s) -> dict:
    from ..version import info
    v = info()
    kb = s.store.rows("SELECT k.name, COUNT(DISTINCT d.id) AS documents, (SELECT COUNT(*) FROM kb_chunks c WHERE c.kb=k.name) AS extraits "
                      "FROM kb k LEFT JOIN kb_docs d ON d.kb=k.name GROUP BY k.name ORDER BY k.name")
    try:
        skills = [{"nom": x.get("name"), "version": x.get("version"), "actif": x.get("enabled")} for x in s.skills.catalog()]
    except Exception:
        skills = []
    try:
        pipes = [x.get("name") for x in s.pipelines.catalog()]
    except Exception:
        pipes = []
    return {"version": {k: v.get(k) for k in ("stable", "development", "channel", "commit", "stable_tag")},
            "modules": sorted(p.stem for p in (ROOT / "fygo").glob("*.py") if p.stem != "__init__"),
            "bases": kb, "skills": skills, "pipelines": pipes,
            "mcp_clients": sorted((s.cfg.get("mcp.servers", {}) or {}).keys()),
            "fournisseurs_distants": sorted(n for n, m in s.cfg.models().items() if not m.file)}


def snapshot(s) -> dict:
    from .. import compute
    cfg = s.cfg
    models_dir = cfg.path("models", "~/models")
    data = {"materiel": hardware(),
            "modeles": [model_entry(n, m, models_dir) for n, m in cfg.models().items()],
            "modeles_images": [{"nom": n, "fichier": Path(str((m.get("files") or {}).get("diffusion-model") or "")).name or None, "licence": m.get("license")}
                               for n, m in (cfg.get("creative.models", {}) or {}).items()],
            "moteurs": engines(cfg), "services": services(), "conteneurs": containers(), "python": python_envs(cfg),
            "fygo": fygo_components(s), "capacites": capabilities(), "mesures_disponibles": benchmarks(s),
            "mesures": {k: v for k, v in compute.system_status().items()} | {"ts": time.strftime("%Y-%m-%d %H:%M:%S")}}
    return data


def stable_part(data: dict) -> dict:
    d = {k: v for k, v in data.items() if k not in VOLATILE}
    d["mesures_disponibles"] = {k: v for k, v in (d.get("mesures_disponibles") or {}).items() if k != "validations"}
    return d


def digest(data: dict) -> str:
    return hashlib.sha256(json.dumps(stable_part(data), sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def flatten(x, prefix: str = "") -> dict:
    out = {}
    if isinstance(x, dict):
        for k, v in x.items():
            out.update(flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            key = v.get("nom") or v.get("unite") or v.get("name") or v.get("capacite") if isinstance(v, dict) else None
            out.update(flatten(v, f"{prefix}[{key if key is not None else i}]"))
    else:
        out[prefix] = x
    return out


def diff(old: dict, new: dict) -> list[dict]:
    """Changements entre deux inventaires (hors mesures instantanées) : ajouté / retiré / modifié."""
    a, b = flatten(stable_part(old)), flatten(stable_part(new))
    ch = [{"chemin": k, "type": "ajouté", "apres": b[k]} for k in b.keys() - a.keys()]
    ch += [{"chemin": k, "type": "retiré", "avant": a[k]} for k in a.keys() - b.keys()]
    ch += [{"chemin": k, "type": "modifié", "avant": a[k], "apres": b[k]} for k in a.keys() & b.keys() if a[k] != b[k]]
    return sorted(ch, key=lambda c: c["chemin"])


def take(s, db) -> dict:
    """Instantané daté ; enregistré avec la liste des changements depuis le précédent (rien si identique)."""
    data = snapshot(s)
    sha = digest(data)
    prev = db.one("SELECT id, sha, data FROM inventory ORDER BY id DESC LIMIT 1")
    changes = diff(prev["data"], data) if prev else []
    db.execute("INSERT INTO inventory(ts, sha, data, changes) VALUES(?,?,?,?)",
               (time.time(), sha, json.dumps(data, ensure_ascii=False, default=str), json.dumps(changes, ensure_ascii=False, default=str)))
    db.log("inventaire", {"sha": sha, "changements": len(changes), "premier": prev is None})
    return {"sha": sha, "changements": changes, "premier": prev is None, "identique": bool(prev) and prev["sha"] == sha}
