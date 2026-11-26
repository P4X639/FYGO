"""Sauvegarde cohérente de la base d'Open WebUI (comptes, conversations) à côté de celles de FYGO.

Usage : `python3 -m chat.backup` — appelé après `fygo backup` par la minuterie quotidienne quand FYGO Chat est en
service (deploy/fygo-backup.service.d/chat.conf). Sans interface installée, ne fait rien.
Rotation : `[backup] keep` de fygo.toml, comme pour la base FYGO.
"""
from __future__ import annotations

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)

import os
import sqlite3
import sys
import time
from pathlib import Path

from fygo.config import Config


def main() -> int:
    cfg = Config()
    src = Path(os.environ.get("FYGO_OPENWEBUI_DATA") or cfg.path("data", "var") / "openwebui" / "data") / "webui.db"
    if not src.exists():
        print(f"pas de base d'interface à sauvegarder ({src})")
        return 0
    dest_dir = cfg.path("backups", "~/backups")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dst = dest_dir / f"openwebui-{time.strftime('%Y%m%d-%H%M%S')}.db"
    with sqlite3.connect(f"file:{src}?mode=ro", uri=True) as s, sqlite3.connect(dst) as d:
        s.backup(d)
        ok = d.execute("PRAGMA integrity_check").fetchone()[0]
    os.chmod(dst, 0o600)                          # conversations en clair : lisibles par le seul compte compte-dev
    keep = int(cfg.get("backup.keep", 14))
    for old in sorted(dest_dir.glob("openwebui-*.db"))[:-keep]:
        old.unlink()
    print(f"{dst} (intégrité : {ok})")
    return 0 if ok == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
