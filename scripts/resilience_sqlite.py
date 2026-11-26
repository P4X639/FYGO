#!/usr/bin/env python3
"""Arrêt brutal pendant une écriture SQLite — simulation sur COPIES uniquement (V0.20, docs/V020-RESILIENCE.md).

Pour chaque base (fygo.db, surveillance.db, intel.db de production, copiées par l'API de sauvegarde SQLite, en lecture seule) :
un processus fils ouvre la copie comme le fait FYGO (mode de journal de la base), écrit des transactions en boucle
(insertions de 2 Kio validées une par une), puis reçoit SIGKILL à un instant aléatoire. On rouvre ensuite la copie :
`PRAGMA quick_check`, nombre de lignes validées retrouvées (≥ dernier COMMIT annoncé par le fils), et l'écriture reprend.

Usage : python3 scripts/resilience_sqlite.py [--essais N] [--json]
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import os
import random
import signal
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

VAR = Path.home() / "workspace" / "fygo-os" / "var"
BASES = ["fygo.db", "surveillance.db", "intel.db"]

CHILD = r"""
import sqlite3, sys, os
db = sqlite3.connect(sys.argv[1], timeout=10, isolation_level=None)
db.execute("PRAGMA journal_mode=" + sys.argv[2])   # synchronous : valeur par défaut, comme fygo/store.py
fd = os.open(sys.argv[3], os.O_WRONLY | os.O_CREAT)
db.execute("CREATE TABLE IF NOT EXISTS zz_resilience(id INTEGER PRIMARY KEY, data BLOB)")
i = 0
while True:
    db.execute("BEGIN IMMEDIATE"); db.execute("INSERT INTO zz_resilience(data) VALUES(?)", (os.urandom(2048),)); db.execute("COMMIT")
    i += 1
    os.pwrite(fd, f"{i:012d}".encode(), 0)              # compteur dans un fichier : jamais bloqué (un tube plein bloquerait)
"""


def one(copy: Path, mode: str) -> dict:
    import subprocess
    cnt = copy.with_suffix(".compteur")
    cnt.unlink(missing_ok=True)
    p = subprocess.Popen([sys.executable, "-I", "-c", CHILD, str(copy), mode, str(cnt)])
    time.sleep(random.uniform(0.3, 1.5))
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    raw = cnt.read_bytes() if cnt.exists() else b""
    announced = int(raw) if raw.strip() else 0
    wal = copy.with_name(copy.name + "-wal")
    wal_size = wal.stat().st_size if wal.exists() else 0         # WAL laissé par le processus tué : rejoué à l'ouverture
    db = sqlite3.connect(copy)
    qc = db.execute("PRAGMA quick_check").fetchone()[0]
    n = db.execute("SELECT COUNT(*) FROM zz_resilience").fetchone()[0]
    db.execute("INSERT INTO zz_resilience(data) VALUES(x'00')")            # l'écriture reprend après l'arrêt brutal
    db.commit()
    db.execute("DELETE FROM zz_resilience")
    db.commit()
    db.close()
    return {"quick_check": qc, "commits_annonces": announced, "lignes_retrouvees": n, "perte": announced > n, "wal_octets": wal_size}


def main() -> int:
    n = int(sys.argv[sys.argv.index("--essais") + 1]) if "--essais" in sys.argv else 10
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name in BASES:
            src = VAR / name
            if not src.is_file():
                res[name] = {"absente": True}
                continue
            copy = Path(tmp) / name
            with sqlite3.connect(f"file:{src}?mode=ro", uri=True) as s, sqlite3.connect(copy) as t:
                s.backup(t)
                mode = s.execute("PRAGMA journal_mode").fetchone()[0]
            t0 = time.time()
            runs = [one(copy, mode) for _ in range(n)]
            res[name] = {"journal": mode, "synchronous": "défaut (FULL)", "essais": n,
                         "quick_check_ok": sum(r["quick_check"] == "ok" for r in runs),
                         "pertes_de_commit": sum(r["perte"] for r in runs),
                         "commits_par_essai_median": sorted(r["commits_annonces"] for r in runs)[n // 2],
                         "fin_de_wal_non_vide": sum(r["wal_octets"] > 0 for r in runs),
                         "duree_s": round(time.time() - t0, 1)}
    print(json.dumps(res, ensure_ascii=False, indent=None if "--json" in sys.argv else 1))
    return 0 if all(v.get("absente") or (v["quick_check_ok"] == v["essais"] and not v["pertes_de_commit"]) for v in res.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
