#!/usr/bin/env python3
"""Instances d'essai isolées de l'interface FYGO (fygo-ui) : une expérimentation = un dossier, une extraction de code figée,
une configuration, un port réservé, un processus identifiable, des journaux, un nettoyage.

Origine (19/11) : l'aperçu du portail tournait depuis un clone de développement ; le changement de branche de ce clone a
retiré `portal.html` au processus en marche, qui coupait alors chaque connexion. Ici, le code servi est une extraction
dédiée, jamais utilisée pour développer, figée sur un commit noté dans le manifeste ; `etat` signale toute dérive.

  python3 scripts/essai.py creer NOM --ref COMMIT|BRANCHE [--depot CHEMIN] [--port P] [--copie-base]
  python3 scripts/essai.py demarrer NOM      lance `python3 -m fygo ui` (FYGO_CONFIG et FYGO_ESSAI=NOM), attend l'écoute
  python3 scripts/essai.py arreter NOM       arrête le seul processus dont l'environnement porte FYGO_ESSAI=NOM
  python3 scripts/essai.py etat [NOM]        processus, port, réponse HTTP, commit servi, arbre modifié ou non
  python3 scripts/essai.py nettoyer NOM      arrête puis supprime ~/experiments/essais/NOM (et rien d'autre)

Ports réservés aux essais : 8096 à 8099. Jamais ceux de la production (8080, 8090, 8091, 8092, 8888), ni 8094 (palier 5),
ni 8095 (fournisseur simulé). Rien n'est exposé hors de la boucle locale (fygo-ui le refuse de toute façon).
Restaurer un essai : `nettoyer` puis `creer` avec la même référence (le manifeste la garde).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HOME = Path.home()
BASE = HOME / "experiments" / "essais"
REPO = HOME / "workspace" / "fygo-os"
PORTS = (8096, 8097, 8098, 8099)
PROD_PORTS = {8080, 8090, 8091, 8092, 8888, 8094, 8095}
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")


def die(msg: str) -> None:
    print(f"ERREUR : {msg}", file=sys.stderr)
    sys.exit(2)


def folder(name: str) -> Path:
    if not NAME.match(name):
        die("nom invalide (minuscules, chiffres, tirets ; 31 caractères au plus)")
    return BASE / name


def manifest(d: Path) -> dict:
    try:
        return json.loads((d / "essai.json").read_text())
    except (OSError, ValueError):
        die(f"essai inconnu : {d.name}")


def save(d: Path, m: dict) -> None:
    (d / "essai.json").write_text(json.dumps(m, ensure_ascii=False, indent=1))


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def used_ports() -> set[int]:
    out = set()
    for f in BASE.glob("*/essai.json"):
        try:
            out.add(json.loads(f.read_text())["port"])
        except (OSError, ValueError, KeyError):
            pass
    return out


def proc_of(name: str, pid: int | None) -> int | None:
    """PID vivant seulement s'il porte FYGO_ESSAI=NOM dans son environnement (jamais un autre processus au même numéro)."""
    if not pid:
        return None
    try:
        env = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
    except OSError:
        return None
    return pid if f"FYGO_ESSAI={name}".encode() in env else None


def config_for(src: Path, d: Path, port: int) -> str:
    text = (src / "fygo.toml").read_text()
    text, n1 = re.subn(r'(?m)^data = "[^"]*"', f'data = "{d / "var"}"', text, count=1)
    text, n2 = re.subn(r'(?ms)^(\[ui\]\s*\nhost = "127\.0\.0\.1"\s*\nport = )\d+', rf"\g<1>{port}", text, count=1)
    # la clé du serveur de modèles reste celle de la production (lecture seule, jamais copiée) : sans elle la passerelle
    # /v1 de l'essai répond 401, ce qui est sans effet sur le portail et les pages en lecture
    text = re.sub(r'(?m)^api_key_file = "[^"]*"', f'api_key_file = "{REPO / "var" / "llm-api-key"}"', text, count=1)
    if not (n1 and n2):
        die("fygo.toml de la référence : clés paths.data ou ui.port introuvables")
    return text


def creer(a) -> None:
    d = folder(a.nom)
    if d.exists():
        die(f"{d} existe déjà (nettoyer d'abord)")
    # V0.23 : --sans-ui — essai de missions (adaptateur de chat seulement), sans interface ni port réservé (ui.port = 0)
    port = 0 if getattr(a, "sans_ui", False) else a.port or next((p for p in PORTS if p not in used_ports() and not listening(p)), None)
    if port == 0:
        pass
    elif port is None:
        die("aucun port d'essai libre (8096-8099)")
    if port and (port in PROD_PORTS or port not in PORTS):
        die(f"port {port} refusé : ports d'essai 8096-8099 seulement")
    if port and (port in used_ports() or listening(port)):
        die(f"port {port} déjà réservé ou occupé")
    depot = Path(a.depot or REPO).expanduser()
    d.mkdir(parents=True)
    (d / "logs").mkdir()
    (d / "var").mkdir()
    src = d / "src"
    r = subprocess.run(["git", "clone", "-q", "--no-checkout", str(depot), str(src)], capture_output=True, text=True)
    if r.returncode:
        shutil.rmtree(d)
        die(r.stderr.strip())
    # une branche du dépôt d'origine n'existe dans le clone que sous origin/NOM : on résout la référence en commit
    rev = next((x for x in (a.ref, f"origin/{a.ref}") if subprocess.run(["git", "-C", str(src), "rev-parse", "-q", "--verify",
               f"{x}^{{commit}}"], capture_output=True).returncode == 0), None)
    r = subprocess.run(["git", "-C", str(src), "checkout", "-q", "--detach", rev or a.ref], capture_output=True, text=True)
    if r.returncode:
        shutil.rmtree(d)
        die(f"référence {a.ref!r} : {r.stderr.strip()}")
    commit = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (d / "fygo.toml").write_text(config_for(src, d, port))
    if a.copie_base:                                  # copie cohérente (API de sauvegarde SQLite), jamais la base elle-même
        prod = REPO / "var" / "fygo.db"
        with sqlite3.connect(f"file:{prod}?mode=ro", uri=True) as s, sqlite3.connect(d / "var" / "fygo.db") as t:
            s.backup(t)
            # sessions et codes web de la production : jamais valables dans un essai (et inversement)
            for table in ("web_sessions", "web_codes"):
                if t.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    t.execute(f"DELETE FROM {table}")
    m = {"nom": a.nom, "ref": a.ref, "depot": str(depot), "commit": commit, "port": port, "cree": time.strftime("%Y-%m-%d %H:%M:%S"),
         "copie_base": bool(a.copie_base), "pid": None}
    save(d, m)
    print(f"essai {a.nom} créé : {d} · commit {commit[:10]} · port {port}")


def demarrer(a) -> None:
    d = folder(a.nom)
    m = manifest(d)
    if proc_of(a.nom, m.get("pid")):
        die(f"déjà en marche (PID {m['pid']})")
    if not m["port"]:
        die("essai créé --sans-ui : pas d'interface à démarrer")
    if listening(m["port"]):
        die(f"port {m['port']} occupé par un autre processus : rien lancé")
    env = {**os.environ, "FYGO_CONFIG": str(d / "fygo.toml"), "FYGO_ESSAI": a.nom}
    log = open(d / "logs" / "ui.log", "ab")
    p = subprocess.Popen([sys.executable, "-m", "fygo", "ui"], cwd=d / "src", env=env, stdout=log, stderr=log,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    m["pid"], m["demarre"] = p.pid, time.strftime("%Y-%m-%d %H:%M:%S")
    save(d, m)
    for _ in range(40):
        if listening(m["port"]):
            print(f"essai {a.nom} en marche : http://127.0.0.1:{m['port']}/ (PID {p.pid})")
            return
        if p.poll() is not None:
            die(f"le processus s'est arrêté (code {p.returncode}) : voir {d / 'logs' / 'ui.log'}")
        time.sleep(0.25)
    die("pas d'écoute après 10 s : voir les journaux")


def arreter(a, quiet: bool = False) -> None:
    d = folder(a.nom)
    m = manifest(d)
    pid = proc_of(a.nom, m.get("pid"))
    if not pid:
        if not quiet:
            print(f"essai {a.nom} : aucun processus à arrêter")
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(20):
        if not proc_of(a.nom, pid):
            break
        time.sleep(0.25)
    m["pid"] = None
    save(d, m)
    print(f"essai {a.nom} arrêté (PID {pid})")


def etat_un(d: Path) -> dict:
    m = manifest(d)
    pid = proc_of(m["nom"], m.get("pid"))
    head = subprocess.run(["git", "-C", str(d / "src"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(d / "src"), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    code = None
    if pid:
        try:
            code = urllib.request.urlopen(f"http://127.0.0.1:{m['port']}/", timeout=3).status
        except Exception as e:                          # noqa: BLE001 — l'état rapporte l'erreur telle quelle
            code = f"erreur : {str(e)[:80]}"
    alerts = []
    if head != m["commit"]:
        alerts.append(f"le code servi a changé ({head[:10]} au lieu de {m['commit'][:10]})")
    if dirty:
        alerts.append("extraction modifiée à la main")
    if pid and code != 200:
        alerts.append("processus vivant mais la page ne répond pas")
    if not pid and listening(m["port"]):
        alerts.append("port occupé par un autre processus")
    return {"nom": m["nom"], "port": m["port"], "pid": pid, "http": code, "ref": m["ref"], "commit": m["commit"][:10],
            "copie_base": m.get("copie_base"), "alertes": alerts}


def etat(a) -> None:
    dirs = [folder(a.nom)] if a.nom else sorted(p.parent for p in BASE.glob("*/essai.json"))
    rows = [etat_un(d) for d in dirs]
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    if any(r["alertes"] for r in rows):
        sys.exit(1)


def nettoyer(a) -> None:
    d = folder(a.nom)
    manifest(d)
    arreter(a, quiet=True)
    if d.resolve().parent != BASE.resolve():
        die("chemin hors de ~/experiments/essais : refusé")
    shutil.rmtree(d)
    print(f"essai {a.nom} supprimé ({d})")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("creer")
    c.add_argument("nom")
    c.add_argument("--ref", required=True)
    c.add_argument("--depot")
    c.add_argument("--port", type=int)
    c.add_argument("--sans-ui", action="store_true", help="essai de missions : ni interface ni port réservé (V0.23)")
    c.add_argument("--copie-base", action="store_true")
    for n in ("demarrer", "arreter", "nettoyer"):
        sub.add_parser(n).add_argument("nom")
    sub.add_parser("etat").add_argument("nom", nargs="?")
    a = p.parse_args(argv)
    BASE.mkdir(parents=True, exist_ok=True)
    {"creer": creer, "demarrer": demarrer, "arreter": arreter, "etat": etat, "nettoyer": nettoyer}[a.cmd](a)


if __name__ == "__main__":
    main()
