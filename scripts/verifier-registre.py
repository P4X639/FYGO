#!/usr/bin/env python3
"""Chaque action du portail correspond-elle à une capacité réelle ? Vérification du registre fygo/services.toml.

Pour chaque service : document de référence présent ; commande affichée existante (sous-commande de `fygo` reconnue par
`--help`, ou script présent) ; adresse de fygo-ui servie (HTTP 200 sur une instance, par défaut l'aperçu :8097) ;
unité systemd installée (`systemctl --user cat`, lecture seule) ; dépendances déclarées. Rien n'est démarré ni modifié.

  python3 scripts/verifier-registre.py [--base http://127.0.0.1:8097] [--sans-reseau]
Sortie : JSON ; code 1 si un écart est trouvé.
"""
import argparse
import json
import shlex
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo import portal  # noqa: E402


def fygo_sub_ok(argv: list[str]) -> tuple[bool, str]:
    """La sous-commande (et sa sous-sous-commande éventuelle) est-elle reconnue ? `--help` n'exécute rien."""
    sub = [a for a in argv if not a.startswith(("-", "\"", "'")) and a.isascii() and a.replace("-", "").isalnum() and a.upper() != a][:2]
    for depth in (2, 1):
        args = sub[:depth]
        if not args:
            continue
        r = subprocess.run([sys.executable, "-m", "fygo", *args, "--help"], cwd=ROOT, capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return True, "fygo " + " ".join(args)
    return False, "sous-commande inconnue : fygo " + " ".join(sub)


def check_command(cmd: str) -> list[dict]:
    out, prev = [], []
    # séparateurs de commandes : « · » et « | » entourés d'espaces ; « a|b » collé = alternatives dans un même argument
    for part in [p.strip() for p in cmd.replace(" · ", " | ").split(" | ") if p.strip()]:
        try:
            argv = shlex.split(part)
        except ValueError:
            argv = part.split()
        if argv and argv[0].startswith("-") and prev:            # « … | --cancel N » : options de la commande précédente
            argv = prev + argv
        argv = [x.split("|")[0] for x in argv]                    # première alternative de « creer|demarrer|… »
        prev = argv[:4] if argv[:2] == ["python3", "-m"] else argv[:2]
        if argv[:3] == ["python3", "-m", "fygo"] or argv[:4] == ["python3", "-I", "-m", "fygo"]:
            ok, why = fygo_sub_ok(argv[3:] if argv[1] == "-m" else argv[4:])
        elif argv and argv[0] == "python3":
            script = next((a for a in argv[1:] if a.endswith(".py")), None)
            ok, why = (script is not None and (ROOT / script).is_file()), f"script {script}"
        elif argv and argv[0] in ("ui-sessions", "ui-logout"):          # suite d'une commande précédente (« · »)
            ok, why = fygo_sub_ok(argv)
        else:
            ok, why = False, f"commande non vérifiable : {part[:60]}"
        out.append({"commande": part[:120], "ok": ok, "detail": why})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8097")
    ap.add_argument("--sans-reseau", action="store_true")
    a = ap.parse_args()
    services, rejets = portal.load()
    ids = {s["id"] for s in services}
    rep, ecarts = [], 0
    for s in services:
        r = {"id": s["id"], "verifs": []}
        if s.get("doc"):
            r["verifs"].append({"doc": s["doc"], "ok": (ROOT / s["doc"]).is_file()})
        if s.get("commande"):
            r["verifs"] += check_command(s["commande"])
        url = s.get("url", "")
        if url.startswith("/") and not a.sans_reseau:
            path = url.split("#")[0] or "/"
            try:
                code = urllib.request.urlopen(a.base + path, timeout=5).status
            except urllib.error.HTTPError as e:
                code = e.code
            except OSError as e:
                code = f"injoignable ({e})"[:60]
            ok = code == 200 or (path.startswith("/v1/") and code == 401)            # passerelle : clé exigée, c'est attendu
            r["verifs"].append({"route": path, "ok": ok, "http": code})
        if s.get("sonde", "").startswith("systemd:"):
            unit = s["sonde"][8:]
            p = subprocess.run(["systemctl", "--user", "cat", unit], capture_output=True, text=True, timeout=10)
            r["verifs"].append({"unite": unit, "ok": p.returncode == 0})
        for d in filter(None, (x.strip() for x in s.get("depend", "").split(","))):
            r["verifs"].append({"depend": d, "ok": d in ids})
        r["ok"] = all(v["ok"] for v in r["verifs"])
        ecarts += not r["ok"]
        rep.append(r)
    out = {"services": len(services), "rejets": rejets, "ecarts": ecarts, "base": None if a.sans_reseau else a.base,
           "details": rep}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print(f"\n{len(services)} services, {ecarts} écart(s)", file=sys.stderr)
    return 1 if ecarts or rejets else 0


if __name__ == "__main__":
    sys.exit(main())
