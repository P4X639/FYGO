#!/usr/bin/env python3
"""Génère docs/REFERENCE-CLI.md à partir de l'aide réelle de chaque commande (`python3 -m fygo CMD --help`).

Rien n'est écrit à la main : la référence ne peut pas diverger du code. À relancer après tout changement de commande.
Usage : python3 -I scripts/cli-reference.py
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def help_of(*args: str) -> str:
    return subprocess.run([sys.executable, "-m", "fygo", *args, "--help"], cwd=ROOT, capture_output=True, text=True, timeout=60).stdout.strip()


def main() -> int:
    top = help_of()
    cmds = re.search(r"\{([a-z,-]+)\}", top).group(1).split(",")
    lines = ["# Référence des commandes `fygo`", "",
             "Générée par `python3 -I scripts/cli-reference.py` à partir de l'aide réelle de chaque commande ; ne pas modifier à la main.",
             "Toutes les commandes se lancent depuis le dossier du projet : `python3 -m fygo COMMANDE …`. Procédures pas à pas :",
             "docs/ADMINISTRATION.md.", "", "## Vue d'ensemble", "", "```text", top, "```"]
    for c in cmds:
        lines += ["", f"## `fygo {c}`", "", "```text", help_of(c), "```"]
    (ROOT / "docs" / "REFERENCE-CLI.md").write_text("\n".join(lines) + "\n")
    print(f"docs/REFERENCE-CLI.md : {len(cmds)} commandes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
