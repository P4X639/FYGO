#!/usr/bin/env python3
"""Essai réel du chemin Guardian de l'édition (docs/CREATIVE-EDITION.md, § 5) — dans le clone, jamais en production.

Copie une image dans un espace de travail d'essai (`var/media-essai/`), puis appelle `Guardian.call("chat", "media_edit", …)`
exactement comme l'adaptateur de chat après « oui » : droit « media » vérifié par Guardian, moteur réel sous bwrap, journal.
Vérifie ensuite : source intacte (empreinte), v0 en lecture seule, sortie nouvelle, événement « tool » journalisé.

    flock ~/experiments/.gpu-bench.lock python3 scripts/creative-edit-guardian-trial.py var/creative/mouton.png
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.system import System  # noqa: E402


def main():
    src = Path(sys.argv[1]).resolve()
    s = System()
    ws = s.cfg.data_dir / "media-essai" / time.strftime("%Y%m%d-%H%M%S")
    ws.mkdir(parents=True)
    shutil.copyfile(src, ws / "P-000000000001.png")
    before = hashlib.sha256((ws / "P-000000000001.png").read_bytes()).hexdigest()
    g = s.guardian.child(ws)
    out = g.call("chat", "media_edit", {"source": "P-000000000001.png", "project": "p-000000000001", "op": "inpaint",
                                         "prompt": "a white fluffy sheep standing in a green meadow full of colorful wildflowers, red poppies, "
                                                   "yellow buttercups and white daisies in the foreground grass, photorealistic",
                                         "zone": "bas", "part": 0.3, "seed": 51, "out": "P-000000000002.png"})
    after = hashlib.sha256((ws / "P-000000000001.png").read_bytes()).hexdigest()
    proj = ws / "edits" / "p-000000000001"
    ev = s.store.rows("SELECT data FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='media_edit' ORDER BY id DESC LIMIT 1")
    res = {"sortie_outil": json.loads(out) if out.startswith("{") else out, "source_intacte": before == after,
           "v0_lecture_seule": oct((proj / "v0.png").stat().st_mode & 0o777), "fichiers_projet": sorted(p.name for p in proj.iterdir()),
           "copie_servie": (ws / "P-000000000002.png").is_file(), "journal_guardian": json.loads(ev[0]["data"])["verdict"] if ev else None,
           "espace": str(ws)}
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
