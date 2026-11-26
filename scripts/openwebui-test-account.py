#!/usr/bin/env python3
"""Compte technique de test pour valider FYGO Chat par Open WebUI, sans dépendre du mot de passe du propriétaire.

Principe (V0.8, 17/11/2026) : le mot de passe administrateur n'est **jamais enregistré**. Il est saisi par le propriétaire,
sans écho, aux deux seules étapes qui exigent l'autorité d'administrateur (création, suppression), et gardé en mémoire
le temps de la commande. Le jeton de la session d'administration n'est ni affiché ni écrit ; la commande se déconnecte en
fin de course (sans Redis, la déconnexion ne révoque pas le jeton : il disparaît avec le processus, constat du 17/11).

  create   (propriétaire, dans son terminal) : applique les fiches du sélecteur (FYGO Assistant par défaut), crée un compte
           `essai-XXXX@fygo.local`, rôle Open WebUI « user » (pas administrateur), mot de passe aléatoire, droit de **lecture**
           sur les seules entrées FYGO ; identifiants temporaires dans var/openwebui/test-account (600), valables 24 h.
  status   état du compte de test (sans afficher de secret).
  close    (agent, sans droit d'administrateur) : supprime les conversations du compte, remplace son mot de passe par une
           valeur aléatoire **jetée** — Open WebUI renouvelle alors le `session_stamp` du compte, ce qui invalide tous ses
           jetons (models/auths.py, update_user_password_by_id) —, vérifie le refus, efface le fichier d'identifiants. Le
           compte devient inutilisable par quiconque.
  delete   (propriétaire, dans son terminal) : suppression définitive des comptes `essai-*@fygo.local` et de leurs droits.
  verify   (agent ou propriétaire, sans mot de passe) : contrôle en lecture seule de la base — comptes de test restants
           et droits attribués à des comptes supprimés. Code de sortie 0 seulement si tout est propre.

Permissions du compte : rôle « user » (aucune administration), lecture des entrées FYGO seulement ; côté FYGO, il passe
par l'adaptateur avec le même rôle de chat que l'interface (`chat`, inchangé — identité par compte : lot G, non activé).
Hors bac à sable, services lancés.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import getpass
import importlib.util
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI = os.environ.get("OWUI_URL", "http://127.0.0.1:8092")
FILE = Path(os.environ.get("FYGO_TEST_ACCOUNT_FILE", ROOT / "var" / "openwebui" / "test-account"))   # autre fichier : essais du script lui-même
PREFIX = "essai-"
DOMAIN = "@fygo.local"
TTL_H = 24


def call(path: str, tok: str | None = None, body=None, method: str | None = None):
    h = {"Content-Type": "application/json"} | ({"Authorization": "Bearer " + tok} if tok else {})
    req = urllib.request.Request(UI + path, json.dumps(body).encode() if body is not None else None, h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, None


def signin(email: str, password: str) -> dict | None:
    code, s = call("/api/v1/auths/signin", body={"email": email, "password": password})
    return s if code == 200 else None


def journal(kind: str, data: dict) -> None:
    sys.path.insert(0, str(ROOT))
    try:
        from fygo.system import System
        System().store.event(kind, data, actor="propriétaire" if kind.endswith(("cree", "supprime")) else "agent")
    except Exception as e:                                  # le journal ne doit pas empêcher la révocation
        print(f"(journal non écrit : {e})")


def admin_session() -> tuple[str, str]:
    cred = ROOT / "var" / "openwebui" / "admin-credentials"
    known = re.search(r"courriel : (\S+)", cred.read_text()).group(1) if cred.exists() else ""
    email = input(f"Courriel administrateur Open WebUI [{known}] : ").strip() or known
    s = signin(email, getpass.getpass("Mot de passe administrateur (non affiché, non enregistré) : "))
    if not s or s.get("role") != "admin":
        sys.exit("connexion administrateur refusée : rien n'a été fait")
    return s["token"], s["id"]


def models_module():
    spec = importlib.util.spec_from_file_location("owm", ROOT / "scripts" / "openwebui-models.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read_file() -> dict:
    raw = FILE.read_text()
    return {k: re.search(rf"^{k} : (.+)$", raw, re.M).group(1).strip() for k in ("courriel", "mot de passe", "id", "expire")}


def create() -> int:
    if FILE.exists():
        sys.exit(f"un compte de test existe déjà ({FILE.relative_to(ROOT)}) : `close` d'abord")
    tok, _ = admin_session()
    try:
        email, pw = f"{PREFIX}{secrets.token_hex(3)}{DOMAIN}", secrets.token_urlsafe(24)
        code, u = call("/api/v1/auths/add", tok, {"name": "Essai FYGO (temporaire)", "email": email, "password": pw, "role": "user"})
        if code != 200:
            sys.exit(f"création refusée par Open WebUI ({code})")
        expire = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + TTL_H * 3600))
        FILE.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(f"courriel : {email}\nmot de passe : {pw}\nid : {u['id']}\nexpire : {expire}\n"
                    "(compte technique de test, rôle user ; révocation : python3 -I scripts/openwebui-test-account.py close)\n")
        grants = models_module().main([], tok=tok, readers=[u["id"]])          # fiches du sélecteur + lecture pour ce compte
        journal("openwebui_test_account_cree", {"compte": email, "id": u["id"], "role": "user", "expire": expire, "fiches_ouvertes": grants})
        print(f"compte de test créé : {email} (rôle user, lecture des {grants} entrées FYGO) ; expire le {expire}")
        print(f"identifiants temporaires : {FILE} (600) ; le mot de passe administrateur n'a pas été enregistré")
    finally:
        call("/api/v1/auths/signout", tok, {})                               # jeton jamais écrit ; oublié à la sortie
    return 0


def close() -> int:
    if not FILE.exists():
        print("aucun compte de test actif")
        return 0
    c = read_file()
    s = signin(c["courriel"], c["mot de passe"])
    if not s:
        print("connexion du compte de test impossible (déjà neutralisé ?) ; fichier d'identifiants effacé")
        FILE.unlink()
        return 0
    tok = s["token"]
    chats = call("/api/v1/chats/", tok, method="DELETE")[0] == 200
    new = secrets.token_urlsafe(32)
    pwd = call("/api/v1/auths/update/password", tok, {"password": c["mot de passe"], "new_password": new})[0] == 200
    del new                                                                  # jetée : personne ne la connaît
    checks = {"conversations supprimées": chats, "mot de passe remplacé par une valeur jetée": pwd,
              "ancien mot de passe refusé": signin(c["courriel"], c["mot de passe"]) is None,
              "jeton de la session refusé": call("/api/v1/auths/", tok)[0] == 401}
    FILE.unlink()
    checks["fichier d'identifiants effacé"] = not FILE.exists()
    for k, v in checks.items():
        print(("OK  " if v else "KO  ") + k)
    journal("openwebui_test_account_neutralise", {"compte": c["courriel"], "id": c["id"]} | {k: v for k, v in checks.items()})
    print(f"compte {c['courriel']} inutilisable ; suppression définitive (propriétaire) : python3 -I scripts/openwebui-test-account.py delete")
    return 0 if all(checks.values()) else 1


def delete() -> int:
    tok, _ = admin_session()
    try:
        code, page = call("/api/v1/users/?query=" + urllib.parse.quote(PREFIX), tok)
        users = [u for u in (page or {}).get("users", []) if u["email"].startswith(PREFIX) and u["email"].endswith(DOMAIN) and u["role"] != "admin"]
        ids = {u["id"] for u in users}
        owm = models_module()
        for u in users:
            ok = call(f"/api/v1/users/{u['id']}", tok, method="DELETE")[0] == 200
            print(("OK  " if ok else "KO  ") + f"supprimé : {u['email']}")
        if not users:
            print("aucun compte de test à supprimer")
        cleaned = owm.revoke_readers(tok, ids, orphans=True)       # droits des comptes supprimés, y compris d'anciens orphelins
        left = owm.revoke_readers(tok, ids, orphans=True, dry=True)    # contrôle : plus aucun droit de compte supprimé
        print(f"{'OK  ' if left == 0 else 'KO  '}droits retirés : {cleaned} ; droits de compte restants sur les fiches : {left}")
        journal("openwebui_test_account_supprime", {"comptes": [u["email"] for u in users], "droits_retires": cleaned, "droits_restants": left})
        if FILE.exists():
            FILE.unlink()
    finally:
        call("/api/v1/auths/signout", tok, {})
    return 0


def status() -> int:
    if not FILE.exists():
        print("aucun compte de test actif")
        return 0
    c = read_file()
    s = signin(c["courriel"], c["mot de passe"])
    print(f"{c['courriel']} — expire le {c['expire']} — connexion : {'OK, rôle ' + s['role'] if s else 'refusée'}")
    if s:
        call("/api/v1/auths/signout", s["token"], {})
    return 0


def verify() -> int:
    """Contrôle en lecture seule, sans droit d'administrateur : comptes de test restants et droits (table access_grant)
    attribués à des comptes qui n'existent plus. Base ouverte en mode lecture seule ; aucune écriture."""
    import sqlite3
    db = Path(os.environ.get("OWUI_DB", ROOT / "var" / "openwebui" / "data" / "webui.db"))
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        users = {r[0]: r[1] for r in c.execute("SELECT id, email FROM user")}
        tests = [e for e in users.values() if e.startswith(PREFIX) and e.endswith(DOMAIN)]
        orphans = c.execute("SELECT resource_type, permission, COUNT(*) FROM access_grant WHERE principal_type='user' "
                            f"AND principal_id NOT IN ({','.join('?' * len(users)) or 'NULL'}) GROUP BY 1, 2", tuple(users)).fetchall()
    finally:
        c.close()
    n = sum(r[2] for r in orphans)
    print(f"{'OK  ' if not tests else 'KO  '}comptes de test restants : {len(tests)}")
    print(f"{'OK  ' if n == 0 else 'KO  '}droits orphelins : {n}" + "".join(f" ; {r[0]}/{r[1]} : {r[2]}" for r in orphans))
    return 0 if not tests and n == 0 else 1


if __name__ == "__main__":
    cmd = (sys.argv[1:] or ["status"])[0]
    sys.exit({"create": create, "close": close, "delete": delete, "status": status, "verify": verify}.get(cmd, lambda: sys.exit(__doc__))())
