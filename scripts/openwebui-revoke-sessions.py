#!/usr/bin/env python3
"""Révoque toutes les sessions (jetons) du compte administrateur de FYGO Chat (Open WebUI), puis le vérifie.

Méthode d'Open WebUI 0.13 : `POST /api/v1/users/{id}/sessions/revoke` renouvelle le `session_stamp` du compte ;
tout jeton qui porte l'ancien tampon est refusé (401), avec ou sans Redis. La simple déconnexion (`/auths/signout`)
n'invalide rien sans Redis (constaté le 17/11). Aucun jeton ni mot de passe n'est affiché ni écrit.
Usage (hors bac à sable, service lancé) : python3 -I scripts/openwebui-revoke-sessions.py [--check JETON_COMPROMIS_DANS_UN_FICHIER]
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "http://127.0.0.1:8092"


def call(path: str, tok: str | None = None, body: dict | None = None, method: str | None = None) -> tuple[int, dict | None]:
    h = {"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})}
    try:
        r = urllib.request.urlopen(urllib.request.Request(URL + path, json.dumps(body).encode() if body is not None else None, h, method=method), timeout=30)
        return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, None


def main(argv: list[str]) -> int:
    # Mot de passe saisi sans écho, jamais enregistré (17/11 : le propriétaire ne le stocke plus en clair) ; seul le courriel
    # est repris de var/openwebui/admin-credentials s'il existe.
    import getpass
    f = ROOT / "var" / "openwebui" / "admin-credentials"
    known = re.search(r"courriel : (\S+)", f.read_text()).group(1) if f.exists() else ""
    email = input(f"Courriel administrateur [{known}] : ").strip() or known
    cred = {"email": email, "password": getpass.getpass("Mot de passe administrateur (non affiché, non enregistré) : ")}
    old = Path(argv[argv.index("--check") + 1]).read_text().strip() if "--check" in argv else None
    code, s = call("/api/v1/auths/signin", body=cred)
    if code != 200:
        print(f"connexion impossible ({code})")
        return 1
    tok, uid = s["token"], s["id"]
    code, ok = call(f"/api/v1/users/{uid}/sessions/revoke", tok, body={}, method="POST")
    checks = {"révocation": code == 200 and ok is True, "jeton de la session de révocation refusé": call("/api/v1/auths/", tok)[0] == 401}
    if old:
        checks["jeton compromis refusé"] = call("/api/v1/auths/", old)[0] == 401
    for k, v in checks.items():
        print(("OK  " if v else "KO  ") + k)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
