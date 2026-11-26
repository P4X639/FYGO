#!/usr/bin/env python3
"""Exécute les blocs ```sh de docs/ADMINISTRATION.md, tels quels, dans l'ordre → var/admin-guide-check.json.

Les blocs ```bash (redémarrages, modifications de configuration) ne sont pas exécutés : ils sont comptés comme tels.
Une commande en échec (code ≠ 0) fait échouer la vérification. Hors bac à sable (services), depuis le dossier du projet.
Usage : python3 -I scripts/check-admin-guide.py [docs/AUTRE.md]   (par défaut docs/ADMINISTRATION.md ; résultat
var/<nom>-check.json, par exemple var/guide-check.json pour docs/GUIDE.md)

V0.20 — contrôle STATIQUE, sans rien exécuter ni écrire (utilisable sur la production comme sur un clone) :
  python3 -I scripts/check-admin-guide.py --statique docs/GUIDE.md docs/FAQ.md docs/ADMINISTRATION.md
Pour chaque document, partout (blocs `sh` et `bash`, texte courant) : chaque `python3 -m fygo SOUS-COMMANDE` existe, ses
options `--x` et son premier argument à choix ({a,b,…}) figurent dans `--help` ; chaque route http://127.0.0.1:8090/… est
servie par fygo/web.py ; chaque `scripts/….py`, `docs/….md` et `deploy/…` cité existe. Code 1 s'il y a un écart.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


_HELP: dict[tuple, str] = {}


def aide(*args: str) -> str:
    if args not in _HELP:
        _HELP[args] = subprocess.run([sys.executable, "-m", "fygo", *args, "--help"], cwd=ROOT, capture_output=True,
                                     text=True, timeout=60).stdout
    return _HELP[args]


def routes() -> set[str]:
    src = (ROOT / "fygo" / "web.py").read_text()
    return set(re.findall(r'"(/[a-z0-9/_-]*)"', src))


CMD = re.compile(r"python3 (?:-I )?-m fygo ([a-z][a-z-]*)([^`\n|]*)")
ROUTE = re.compile(r"http://127\.0\.0\.1:8090(/[A-Za-z0-9/_-]*)")
OPTION = re.compile(r"`\[([a-z][a-z0-9_.\"-]*)\] ([a-z_]+)")                 # `[section] cle` cité dans le texte
FICHIER = re.compile(r"(?<![\w/.~-])((?:scripts|docs|deploy)/[A-Za-z0-9_.-]+\.(?:py|md|json|service|timer|toml|sh))")


def statique(text: str) -> list[str]:
    """Écarts entre un document et le code réel (liste vide = cohérent). Ne lance que des `--help`."""
    ecarts = []
    top = aide()
    m = re.search(r"\{([a-z,-]+)\}", top)
    cmds = set(m.group(1).split(",")) if m else set()
    for sub, reste in CMD.findall(text):
        reste = re.split(r"&&|;|\s#|\|\|", reste)[0]                       # fin de la commande citée
        if sub not in cmds:
            ecarts.append(f"commande inconnue : fygo {sub}")
            continue
        h = aide(sub)
        for opt in re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", reste):
            if opt not in h:
                ecarts.append(f"option inconnue : fygo {sub} {opt}")
        pos = h.split("positional arguments:")[1].split("options:")[0] if "positional arguments:" in h else ""
        choix = re.search(r"^\s+\{([^}]*)\}", pos, re.M)
        valeurs = re.sub(r"\s+", "", choix.group(1)).split(",") if choix else []
        mots = reste.split()
        if valeurs and mots and re.fullmatch(r"[a-z][a-z0-9_-]*", mots[0]) and mots[0] not in valeurs:
            ecarts.append(f"sous-commande inconnue : fygo {sub} {mots[0]}")
    rts = routes()
    for r in ROUTE.findall(text):
        r = r.rstrip("/") or "/"
        if r not in rts and not any(x.startswith(r + "/") for x in rts):     # préfixe d'API (/v1) accepté
            ecarts.append(f"route absente de fygo/web.py : {r}")
    for f in FICHIER.findall(text):
        if not (ROOT / f).exists():
            ecarts.append(f"fichier cité absent : {f}")
    code = "\n".join(f.read_text(errors="replace") for d in ("fygo", "chat") for f in (ROOT / d).rglob("*.py"))
    code += (ROOT / "fygo.toml").read_text()
    for section, cle in OPTION.findall(text):
        if cle not in code:
            ecarts.append(f"option de configuration inconnue du code : [{section}] {cle}")
    return sorted(set(ecarts))


def main_statique(docs: list[str]) -> int:
    total = 0
    for d in docs:
        e = statique((ROOT / d).read_text())
        total += len(e)
        print(f"{d} : {'cohérent' if not e else str(len(e)) + ' écart(s)'}")
        for x in e:
            print("  - " + x)
    return 1 if total else 0


def main() -> int:
    if sys.argv[1:2] == ["--statique"]:
        return main_statique(sys.argv[2:] or ["docs/ADMINISTRATION.md"])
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
