#!/usr/bin/env python3
"""Audit (19/11) : quelles fonctions récentes sont réellement utilisables depuis FYGO Chat, et lesquelles seulement en CLI.

Preuves collectées, sans rien exécuter ni modifier :
  - CLI : l'option ou la sous-commande existe dans l'analyseur de `python3 -m fygo` (code actuel) ;
  - Chat : l'outil figure dans la liste réellement proposée au modèle par FYGO Assistant pour le compte propriétaire
    (chat/assistant.Assistant.tools(), code actuel) ;
  - En service : le processus de production a-t-il démarré APRÈS le commit qui introduit la fonction ? (sinon le code
    n'est actif qu'au prochain redémarrage) — heure de démarrage lue dans /proc, date du commit lue dans Git.
Usage : python3 evals/chat_cli_audit.py > var/reports/jour19-chat-cli-audit.json
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# fonction → (option ou sous-commande CLI, outil(s) du chat, commit d'introduction, service qui l'exécute en production)
FEATURES = [
    ("Mission : lancer", ("mission", None), ["mission_propose"], "9498e5a", "fygo-chat-adapter"),
    ("Mission : suivre l'état", ("mission", None), ["mission_status"], "9498e5a", "fygo-chat-adapter"),
    ("Mission : historique (transitions, points de reprise)", ("mission", "--history"), [], "f797ef4", None),
    ("Mission : reprise après arrêt (proposée, puis confirmée par « oui »)", ("mission", "--resume"), ["mission_resume"], "b901288", "fygo-chat-adapter"),
    ("Mission : message « suspendue, vérification requise » dans le chat", (None, None), ["mission_resume"], "8bc5c61", "fygo-chat-adapter"),
    ("Missions persistantes : états, points de reprise, garde (moteur)", ("mission", "--resume"), ["mission_propose"], "f797ef4", "fygo-chat-adapter"),
    ("Mission : reprise confirmée (actions déjà faites)", ("mission", "--confirm"), [], "f797ef4", None),
    ("Mission : annulation", ("mission", "--cancel"), [], "f797ef4", None),
    ("Mission : missions actives et état du processus", ("mission", "--active"), [], "WORKTREE", None),
    ("Mission : jeu de données d'entrée (--data)", ("mission", "--data"), [], "WORKTREE", None),
    ("Garde de reprise (intentions, verrou)", ("mission", "--resume"), ["mission_resume"], "WORKTREE", "fygo-chat-adapter"),
    ("Routage explicable (profils, chargement, file)", ("route", None), [], "92e2c69", None),
    ("Routage expliqué (ancien, ADR-056)", ("plan", None), ["fygo_plan"], "90c92b8", "fygo-chat-adapter"),
    ("Espace documentaire : inventaire / analyse isolée", ("docspace", None), [], "713ccad", None),
    ("Tableau de bord : section Exploitation", (None, None), [], "282028f", "fygo-ui"),
    ("Corrections P1–P4 de l'Assistant", (None, None), [], "bf1d0b8", "fygo-chat-adapter (expérimental, désactivé)"),
    ("Renvois non ambigus (libellés)", (None, None), ["kb_search"], "WORKTREE", "fygo-chat-adapter (option désactivée)"),
    ("Recherche documentaire", ("kb", None), ["kb_search"], "9498e5a", "fygo-chat-adapter"),
    ("Skills / pipelines", ("skills", None), ["skill_run", "pipeline_run"], "9498e5a", "fygo-chat-adapter"),
]


def cli_has(cmd, opt):
    if cmd is None:
        return None
    r = subprocess.run([sys.executable, "-m", "fygo", cmd, "--help"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    return r.returncode == 0 and (opt is None or opt in r.stdout)


def chat_tools():
    from fygo.system import System
    from chat.adapter import Adapter
    ad = Adapter(System(), "http://127.0.0.1:8091")
    return sorted(t["function"]["name"] for t in ad.assistant.tools())


def started(unit):
    r = subprocess.run(["systemctl", "--user", "show", unit, "-p", "MainPID"], capture_output=True, text=True)
    pid = r.stdout.strip().split("=")[-1]
    if not pid or pid == "0":
        return None
    ticks = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
    boot = next(float(x.split()[1]) for x in Path("/proc/stat").read_text().splitlines() if x.startswith("btime"))
    return boot + ticks / os.sysconf("SC_CLK_TCK")


def commit_ts(ref):
    if ref == "WORKTREE":
        return None                                     # non commité au moment de l'audit : jamais actif en service
    return int(subprocess.run(["git", "log", "-1", "--format=%ct", ref], cwd=ROOT, capture_output=True, text=True).stdout.strip())


def main():
    tools = chat_tools()
    starts = {u: started(u) for u in ("fygo-chat-adapter", "fygo-ui")}
    rows = []
    for name, (cmd, opt), ctools, ref, unit in FEATURES:
        has_chat = all(t in tools for t in ctools) if ctools else False
        u = (unit or "").split(" ")[0] or None
        c = commit_ts(ref)
        live = None if u is None else (starts.get(u) is not None and c is not None and starts[u] > c)
        rows.append({"fonction": name, "cli": cli_has(cmd, opt), "chat": has_chat, "outils_chat": ctools,
                     "service": unit, "actif_en_service": live,
                     "acces": ("chat + CLI" if has_chat and cli_has(cmd, opt) else "chat seul" if has_chat else
                               "CLI seulement" if cmd else "web / option")})
    json.dump({"date": time.strftime("%Y-%m-%d %H:%M"), "outils_chat_proprietaire": tools,
               "demarrage_services": {u: time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else None for u, t in starts.items()},
               "fonctions": rows}, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
