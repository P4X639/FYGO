#!/usr/bin/env python3
"""Exécute les blocs ```sh de docs/ADMINISTRATION.md, tels quels, dans l'ordre → var/admin-guide-check.json.

Les blocs ```bash (redémarrages, modifications de configuration) ne sont pas exécutés : ils sont comptés comme tels.
Une commande en échec (code ≠ 0) fait échouer la vérification. Hors bac à sable (services), depuis le dossier du projet.
Usage : python3 -I scripts/check-admin-guide.py [docs/AUTRE.md]   (par défaut docs/ADMINISTRATION.md ; résultat
var/<nom>-check.json, par exemple var/guide-check.json pour docs/GUIDE.md)
"""
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    doc = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "docs/ADMINISTRATION.md")
    if doc.resolve().parent != (ROOT / "docs").resolve() or doc.suffix != ".md":
        print("document hors de docs/ refusé")
        return 2
    text = doc.read_text()
    blocks = re.findall(r"```(sh|bash)\n(.*?)```", text, re.S)
    rows = []
    for kind, body in blocks:
        for line in [l for l in body.splitlines() if l.strip() and not l.strip().startswith("#")]:
            if kind == "bash":
                rows.append({"commande": line.split("#")[0].strip(), "executee": False})
                continue
            argv = shlex.split(line)
            if argv[:1] == ["python3"]:
                argv[0] = sys.executable
            t0 = time.time()
            p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=600)
            rows.append({"commande": line, "executee": True, "code": p.returncode, "s": round(time.time() - t0, 1),
                         "sortie": (p.stdout or p.stderr)[-400:]})
            print(("OK  " if p.returncode == 0 else "KO  ") + line, flush=True)
    done = [r for r in rows if r["executee"]]
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "executees": len(done), "ok": sum(r["code"] == 0 for r in done),
           "non_executees": [r["commande"] for r in rows if not r["executee"]], "rows": rows}
    name = "admin-guide" if doc.name == "ADMINISTRATION.md" else doc.stem.lower()
    (ROOT / "var" / f"{name}-check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{out['ok']}/{out['executees']} commandes exécutées sans erreur ; {len(out['non_executees'])} montrées sans exécution")
    return 0 if out["ok"] == out["executees"] else 1


if __name__ == "__main__":
    sys.exit(main())
