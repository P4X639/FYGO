"""Protocole de comparaison reproductible d'une nouvelle version de llama.cpp, **sans toucher au service en production**.

Principe (docs/PROTOCOLE-COMPARAISON.md) :
1. le binaire candidat est déjà présent sur le disque (le téléchargement relève d'un accord du propriétaire), dans
   ~/upstream ; son empreinte sha256 et sa version sont relevées ;
2. une instance **de référence** est lancée avec le binaire de production, puis une instance **candidate** avec le
   nouveau binaire — même commande que fygo-llm (même préréglage de modèles, mêmes options, même clé locale), sur un
   port d'essai (8085), boucle locale seulement ; fygo-llm (8080) n'est ni arrêté ni modifié ;
3. le même banc (profil, répétitions, jeux de questions) est passé sur chacune, dans ce processus seulement (les
   services FYGO continuent d'utiliser 8080) ;
4. `bench.compare` rend le verdict : gain ou perte **mesurés** seulement au-delà du bruit ; sinon « pas de différence
   mesurable ». Aucune bascule automatique : la décision revient au propriétaire.
"""
from __future__ import annotations

import hashlib
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from .. import compute
from .bench import compare, run_bench

PORT = 8085


def _free(port: int) -> bool:
    with socket.socket() as so:
        return so.connect_ex(("127.0.0.1", port)) != 0


def binary_info(bin_dir: Path) -> dict:
    exe = bin_dir / "llama-server"
    out = subprocess.run([str(exe), "--version"], env=dict(os.environ, LD_LIBRARY_PATH=str(bin_dir)), capture_output=True, text=True, timeout=60)
    ver = next((l.strip() for l in (out.stdout + out.stderr).splitlines() if l.startswith("version")), "inconnue")
    return {"dossier": str(bin_dir), "sha256": hashlib.sha256(exe.read_bytes()).hexdigest(), "version": ver}


def check_dir(cfg, bin_dir: Path) -> Path:
    bin_dir = Path(os.path.expanduser(str(bin_dir))).resolve()
    allowed = [Path("~/upstream").expanduser().resolve()]
    if not any(bin_dir == a or a in bin_dir.parents for a in allowed):
        raise ValueError(f"binaire hors de ~/upstream : {bin_dir}")
    if not (bin_dir / "llama-server").is_file():
        raise ValueError(f"llama-server absent de {bin_dir}")
    return bin_dir


def production_dir(cfg) -> Path:
    return Path(compute.server_cmd(cfg)[0]).parent


def instance(it, bin_dir: Path, model: str, profile: str, repeat: int, label: str, port: int = PORT, log=print) -> dict:
    """Lance une instance d'essai (même commande que fygo-llm, port d'essai), y passe le banc, l'arrête."""
    s = it.s
    if not _free(port):
        raise RuntimeError(f"port d'essai {port} déjà occupé")
    cmd = compute.server_cmd(s.cfg)
    cmd[0] = str(bin_dir / "llama-server")
    cmd[cmd.index("--port") + 1] = str(port)
    logf = Path("~/logs").expanduser() / f"candidat-{port}.log"
    logf.parent.mkdir(parents=True, exist_ok=True)
    info = binary_info(bin_dir)
    log(f"instance d'essai : {info['version']} sur 127.0.0.1:{port}")
    proc = subprocess.Popen(cmd, env=compute.llama_env(s.cfg, bin_dir), stdout=open(logf, "ab"), stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}/v1"
    orig = s.cfg.endpoint
    try:
        for _ in range(240):                                   # prêt : /health répond (au plus 2 min)
            if proc.poll() is not None:
                raise RuntimeError(f"l'instance d'essai s'est arrêtée (code {proc.returncode}) ; journal : {logf}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2):
                    break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError("instance d'essai non prête après 2 min")
        prod = orig("local")[0].rstrip("/")
        # dans ce processus seulement : les appels destinés au serveur de production vont à l'instance d'essai
        s.cfg.endpoint = lambda name: (base, orig(name)[1]) if orig(name)[0].rstrip("/") == prod else orig(name)
        return run_bench(it, model=model, repeat=repeat, label=label, profile=profile,
                         engine={"nom": "llama.cpp (instance d'essai)", "version": info["version"], "sha256": info["sha256"],
                                 "dossier": info["dossier"], "port": port})
    finally:
        s.cfg.endpoint = orig
        proc.terminate()
        try:
            proc.wait(30)
        except subprocess.TimeoutExpired:
            proc.kill()


def protocol(it, candidate_dir: str, model: str = "gpt-oss-20b", profile: str = "complet", repeat: int = 5, log=print) -> dict:
    s = it.s
    cand = check_dir(s.cfg, Path(candidate_dir))
    ref = production_dir(s.cfg)
    why = it.busy()
    if why:
        return {"etat": "refusé", "raisons": why}
    log(f"référence : {ref}\ncandidat : {cand}")
    a = instance(it, ref, model, profile, repeat, f"protocole · référence · {ref.name}", log=log)
    if "id" not in a:
        return {"etat": "refusé", "reference": a}
    b = instance(it, cand, model, profile, repeat, f"protocole · candidat · {cand.name}", log=log)
    if "id" not in b:
        return {"etat": "refusé", "reference": a, "candidat": b}
    c = compare(it, a["id"], b["id"])
    it.db.log("protocole_comparaison", {"reference": a["id"], "candidat": b["id"], "binaire": str(cand),
                                        "verdicts": {k: v["verdict"] for k, v in c["mesures"].items()},
                                        "qualite": c["qualite"]["verdict"], "rag": c["rag"]["verdict"]})
    return {"etat": "fait", "reference": a, "candidat": b, "comparaison": c}
