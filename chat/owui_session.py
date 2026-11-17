"""Session Open WebUI pour les validations réelles, sans le mot de passe du propriétaire.

Ordre : `OWUI_TOKEN` (jeton fourni explicitement), sinon le compte technique de test (var/openwebui/test-account, créé
par `scripts/openwebui-test-account.py create`, refusé s'il a expiré). Les identifiants de l'administrateur ne sont
jamais lus. La session ouverte ici est fermée à la sortie du processus (déconnexion = révocation côté serveur).
"""
import atexit
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

UI = os.environ.get("OWUI_URL", "http://127.0.0.1:8092")
FILE = Path(os.environ.get("FYGO_TEST_ACCOUNT_FILE", Path(__file__).resolve().parent.parent / "var" / "openwebui" / "test-account"))
_tok: str | None = None


class NoSession(RuntimeError):
    pass


def _post(path: str, body: dict, tok: str | None = None) -> dict:
    h = {"Content-Type": "application/json"} | ({"Authorization": "Bearer " + tok} if tok else {})
    with urllib.request.urlopen(urllib.request.Request(UI + path, json.dumps(body).encode(), h), timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def token() -> str:
    global _tok
    if os.environ.get("OWUI_TOKEN"):
        return os.environ["OWUI_TOKEN"]
    if _tok:
        return _tok
    if not FILE.exists():
        raise NoSession("ni OWUI_TOKEN ni compte de test : `python3 -I scripts/openwebui-test-account.py create` (propriétaire)")
    raw = FILE.read_text()
    get = lambda k: re.search(rf"^{k} : (.+)$", raw, re.M).group(1).strip()
    if time.strftime("%Y-%m-%d %H:%M") >= get("expire"):
        raise NoSession("compte de test expiré : `python3 -I scripts/openwebui-test-account.py close`, puis `create`")
    try:
        s = _post("/api/v1/auths/signin", {"email": get("courriel"), "password": get("mot de passe")})
    except urllib.error.HTTPError as e:
        raise NoSession(f"connexion du compte de test refusée ({e.code})") from None
    _tok = s["token"]
    atexit.register(signout)
    return _tok


def signout() -> None:
    global _tok
    if _tok:
        try:
            _post("/api/v1/auths/signout", {}, _tok)
        except Exception:
            pass
        _tok = None
