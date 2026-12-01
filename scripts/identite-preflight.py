#!/usr/bin/env python3
"""Contrôle préalable à l'activation de l'identification par compte (lot G) — LECTURE SEULE (V0.8, 19/11).

N'écrit rien, ne redémarre rien, ne crée aucun secret. Dit si l'activation peut se faire maintenant, et sinon ce qui
bloque ; avec `--email COURRIEL`, affiche la modification exacte de fygo.toml (diff) que l'activation appliquerait, sans
l'appliquer. Procédure complète : docs/PROTOCOLE-TEST-OPENWEBUI.md, § 0 bis. L'activation se fait en présence du
propriétaire, qui vérifie lui-même son accès.

Usage (hors bac à sable : services locaux) : python3 scripts/identite-preflight.py [--email COURRIEL]
Code de sortie : 0 prêt, 1 bloqué.
"""
import argparse
import difflib
import json
import re
import subprocess
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
EMAIL = re.compile(r"^[^@\s\"'\]\[]+@[^@\s\"'\]\[]+\.[a-z]{2,}$", re.I)


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True, cwd=ROOT).stdout.strip()


def proposed_toml(text: str, email: str) -> str:
    """Le fygo.toml que l'activation écrirait (rôle minimal chat-essai par défaut, propriétaire par courriel).
    Seules les valeurs changent ; les commentaires et l'ordre des lignes existantes sont conservés."""
    t = re.sub(r'(?m)^identity = "off"', 'identity = "jwt"', text, count=1)
    t = re.sub(r'(?m)^default_role = ""', 'default_role = "chat-essai"', t, count=1)

    def after_header(t, header, line):
        m = re.search(rf"(?m)^\[{re.escape(header)}\][^\n]*\n", t)
        if not m:
            return t.rstrip("\n") + f"\n\n[{header}]\n{line}\n"
        section = t[m.end():].split("\n[", 1)[0]
        if line.split(" = ")[0] in section:
            return t
        return t[:m.end()] + line + "\n" + t[m.end():]
    t = after_header(t, "guardian.roles", 'chat-essai = ["kb"]')
    t = after_header(t, "knowledge.access", 'chat-essai = ["python-docs"]')
    return after_header(t, "chat.users", f'"{email}" = "chat"')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    a = ap.parse_args()
    checks = []
    ok = lambda name, cond, detail="", blocking=True: checks.append({"controle": name, "ok": bool(cond), "bloquant": blocking,
                                                                     "detail": str(detail)[:300]})
    text = (ROOT / "fygo.toml").read_text()
    cfg = tomllib.loads(text)
    chat = cfg.get("chat", {})
    ok("identité actuellement désactivée (rien n'est encore activé)", chat.get("identity", "off") == "off", chat.get("identity"), False)
    ok("secret d'identité absent (créé seulement à l'activation)", not (ROOT / "var" / "chat-identity-key").exists(), "", False)
    dropin = Path.home() / ".config/systemd/user/fygo-chat.service.d/identite.conf"
    ok("transmission d'identité par Open WebUI pas encore configurée", not dropin.exists(), str(dropin), False)
    owui = sh("podman", "ps", "--format", "{{.Image}}", "--filter", "name=fygo-openwebui")
    ok("Open WebUI en version vérifiée (0.13.3 : jeton signé HS256, iss open-webui)", "v0.13.3" in owui, owui or "conteneur introuvable")
    from chat.identity import check_role
    from fygo.config import Config
    c = Config()
    try:
        roles = cfg.get("guardian", {}).get("roles", {})
        check_role(c, "chat-essai") if "chat-essai" in roles else None
        ok("rôle minimal chat-essai valide (ou ajouté par l'activation)", True, roles.get("chat-essai", "ajouté : [\"kb\"]"))
    except Exception as e:
        ok("rôle minimal chat-essai valide", False, e)
    if a.email:
        good = bool(EMAIL.match(a.email))
        ok("courriel du propriétaire bien formé", good, "" if good else "format refusé")
    else:
        ok("courriel Open WebUI du propriétaire fourni", False, "à fournir par le propriétaire (--email) ; il ne se lit dans aucun fichier")
    from fygo.system import System
    s = System()
    act = s.orchestrator.active()
    ok("aucune mission active", not act, [m["id"] for m in act])
    pend = s.store.rows("SELECT json_extract(data,'$.id') AS id FROM events WHERE kind='chat_proposal' AND ts > ? AND "
                        "json_extract(data,'$.id') NOT IN (SELECT json_extract(data,'$.proposal') FROM events WHERE kind='chat_mission')",
                        (time.time() - 86400,))
    ok("aucune proposition récente en attente (elle deviendrait non confirmable)", not pend, [p["id"] for p in pend][:10], False)
    backups = sorted(Path.home().glob("backups/fygo-*.db"), key=lambda p: p.stat().st_mtime)
    age = (time.time() - backups[-1].stat().st_mtime) / 3600 if backups else None
    ok("sauvegarde de moins de 24 h", age is not None and age < 24, f"{age:.1f} h" if age is not None else "aucune")
    try:
        with urllib.request.urlopen("http://127.0.0.1:8091/health", timeout=5) as r:
            ok("adaptateur de chat joignable", r.status == 200)
    except Exception as e:
        ok("adaptateur de chat joignable", False, type(e).__name__)
    r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_chat_security", "tests.test_chat_identity"], cwd=ROOT,
                       capture_output=True, text=True, timeout=900)
    ok("tests de sécurité de l'identité (16 + identité) verts sur le code du disque", r.returncode == 0, r.stderr.strip().splitlines()[-1:] )
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "controles": checks,
           "pret": all(c["ok"] for c in checks if c["bloquant"]),
           "rappel": "Lecture seule : rien n'a été modifié. Activation : en présence du propriétaire, procédure § 0 bis."}
    if a.email and EMAIL.match(a.email):
        new = proposed_toml(text, a.email)
        out["modification_fygo_toml"] = "".join(difflib.unified_diff(text.splitlines(True), new.splitlines(True), "fygo.toml", "fygo.toml (activation)"))
        out["ensuite"] = ["python3 -m chat.cle provisionner identite   # crée var/chat-identity-key (600), refuse si elle existe",
                          "systemctl --user restart fygo-chat-adapter",
                          f"printf '[Service]\\nEnvironment=FYGO_CHAT_IDENTITY=1\\n' > {dropin}",
                          "systemctl --user daemon-reload && systemctl --user restart fygo-chat",
                          "python3 scripts/health-check.py && python3 -m chat.validate_assistant",
                          "propriétaire : se connecter à Open WebUI, poser une question, demander une proposition de mission"]
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0 if out["pret"] else 1


if __name__ == "__main__":
    sys.exit(main())
