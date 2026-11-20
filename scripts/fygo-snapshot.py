#!/usr/bin/env python3
"""Sauvegarde complète et restaurable de FYGO OS, hors de Git → ~/backups/fygo-full-AAAAMMJJ-HHMMSS/ (droits 700 / 600).

Contenu : dépôt Git entier (`repo.bundle`, avec les étiquettes) ; base FYGO (`fygo.db` : bases RAG, journal, missions,
skills, MCP, budgets) et base d'Open WebUI (`webui.db` : comptes, conversations), copiées par l'API de sauvegarde de
SQLite (cohérentes, services en marche) ; reste de `var/` (`var.tar.gz` : images, Creative, espace de travail, réglages
SearXNG, **secrets locaux**) ; unités systemd de l'utilisateur (`systemd.tar.gz`) ; `MANIFEST.json` (version, empreintes,
comptes de lignes, noms — jamais le contenu — des fichiers secrets, liste des modèles non copiés).
Les secrets restent dans ce dossier local en 600 ; rien n'est ajouté à Git, rien n'est envoyé ailleurs.

  python3 -I scripts/fygo-snapshot.py                  créer
  python3 -I scripts/fygo-snapshot.py --verify DOSSIER restaurer dans un dossier temporaire et vérifier (services intacts)
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
DBS = {"fygo.db": "var/fygo.db", "webui.db": "var/openwebui/data/webui.db"}
SECRETS = ["var/chat-adapter-key", "var/llm-api-key", "var/openwebui/admin-credentials"]
SKIP = ("var/eval-ws", "var/openwebui/data/cache")          # brouillons d'évaluation et cache régénérable
COUNTS = {"fygo.db": ["kb", "kb_docs", "kb_chunks", "events", "missions", "memories", "skills_state", "mcp_tools"],
          "webui.db": ["user", "auth", "chat"]}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def counts(db: Path, tables: list[str]) -> dict:
    c = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True)
    try:
        return {t: c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    finally:
        c.close()


def keep(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    n = info.name
    if any(n == s or n.startswith(s + "/") for s in SKIP) or n.endswith((".log", "-wal", "-shm")):
        return None
    if n in ("var/fygo.db", DBS["webui.db"]):
        return None
    return info


def create() -> Path:
    os.umask(0o077)
    out = Path(os.environ.get("FYGO_BACKUPS", HOME / "backups")) / time.strftime("fygo-full-%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "bundle", "create", str(out / "repo.bundle"), "--all"], cwd=ROOT, check=True, capture_output=True)
    for name, rel in DBS.items():
        src = sqlite3.connect(f"file:{ROOT / rel}?mode=ro", uri=True)
        dst = sqlite3.connect(out / name)
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")              # copie autonome : pas de fichiers -wal / -shm à côté
        dst.close(); src.close()
    with tarfile.open(out / "var.tar.gz", "w:gz") as t:
        t.add(ROOT / "var", arcname="var", filter=keep)
    units = sorted((HOME / ".config/systemd/user").glob("fygo-*"))
    with tarfile.open(out / "systemd.tar.gz", "w:gz") as t:
        for u in units:
            t.add(u, arcname=u.name)
    sys.path.insert(0, str(ROOT))
    from fygo.version import info
    models = sorted(f"{p.relative_to(HOME / 'models')} ({p.stat().st_size // 2**20} Mio)"
                    for p in (HOME / "models").rglob("*") if p.is_file() and p.stat().st_size > 2**26)
    man = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "version": info(ROOT), "head": git("rev-parse", "HEAD"),
           "tags": git("tag").split(), "files": {p.name: {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(out.iterdir())},
           "counts": {n: counts(out / n, COUNTS[n]) for n in DBS}, "systemd_units": [u.name for u in units],
           "secrets_inclus_noms_seulement": [s for s in SECRETS if (ROOT / s).exists()], "exclus": list(SKIP) + ["*.log"],
           "modeles_non_copies": models}
    (out / "MANIFEST.json").write_text(json.dumps(man, ensure_ascii=False, indent=1))
    for p in out.iterdir():
        p.chmod(0o600)
    print(f"{out}\n{sum(f['bytes'] for f in man['files'].values()) / 2**20:.1f} Mio ; {man['version']['label']}")
    return out


def verify(src: Path) -> int:
    man = json.loads((src / "MANIFEST.json").read_text())
    checks: dict[str, bool] = {}
    for n, f in man["files"].items():
        checks[f"empreinte {n}"] = sha(src / n) == f["sha256"]
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
        dst = Path(tmp) / "fygo-os"
        subprocess.run(["git", "clone", "-q", str(src / "repo.bundle"), str(dst)], check=True)
        subprocess.run(["git", "checkout", "-q", man["head"]], cwd=dst, check=True)
        checks["dépôt : commit et étiquettes"] = set(man["tags"]) <= set(subprocess.run(["git", "tag"], cwd=dst, capture_output=True, text=True).stdout.split())
        with tarfile.open(src / "var.tar.gz") as t:
            t.extractall(dst, filter="data")
        (dst / "var/openwebui/data").mkdir(parents=True, exist_ok=True)
        for n, rel in DBS.items():
            (dst / rel).write_bytes((src / n).read_bytes())
            c = sqlite3.connect(dst / rel)
            checks[f"intégrité {n}"] = c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            c.close()
            checks[f"comptes {n}"] = counts(dst / rel, COUNTS[n]) == man["counts"][n]
        checks["secrets restaurés (droits 600)"] = all((dst / s).exists() and (dst / s).stat().st_mode & 0o077 == 0
                                                       for s in man["secrets_inclus_noms_seulement"])
        env = {**os.environ, "FYGO_PROFILE": "cpu"}
        kb = subprocess.run([sys.executable, "-m", "fygo", "kb", "list"], cwd=dst, capture_output=True, text=True, env=env)
        checks["instance restaurée : `fygo kb list`"] = kb.returncode == 0 and all(
            b in kb.stdout for b in ("python-docs", "ia-recherche"))
        q = subprocess.run([sys.executable, "-m", "fygo", "kb", "search", "python-docs", "functools lru_cache", "--mode", "lexical", "--no-rerank", "-k", "3"],
                           cwd=dst, capture_output=True, text=True, env=env)
        checks["instance restaurée : recherche RAG lexicale"] = q.returncode == 0 and "functools" in q.stdout
        with tarfile.open(src / "systemd.tar.gz") as t:
            checks["unités systemd présentes"] = sorted({n.split("/")[0] for n in t.getnames()}) == sorted(man["systemd_units"])
    for k, v in checks.items():
        print(("OK  " if v else "KO  ") + k)
    print(f"{sum(checks.values())}/{len(checks)} — {man['version']['label']}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    args = sys.argv[1:]
    if any(a in ("-h", "--help", "help") for a in args):
        print(__doc__)                     # 20/11 : « --help » créait une sauvegarde (doublon fygo-full-20261120-092101)
        sys.exit(0)
    if "--verify" in args:
        sys.exit(verify(Path(args[args.index("--verify") + 1]).expanduser()))
    if args:
        sys.exit(f"option inconnue : {' '.join(args)} (sans option : créer une sauvegarde ; --verify DOSSIER ; --help)")
    create()
