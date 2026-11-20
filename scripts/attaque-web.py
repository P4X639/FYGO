#!/usr/bin/env python3
"""Rejoue les attaques HTTP de docs/SECURITE-ADVERSARIALE.md contre une instance d'essai RÉELLE de fygo-ui.

  FYGO_CONFIG=~/experiments/essais/sec/fygo.toml python3 scripts/attaque-web.py [--sortie var/reports/securite-adversariale.json]

Garde-fous : refuse tout port hors 8096-8099 (jamais la production :8090) et toute base qui n'est pas celle de l'essai.
Les codes de connexion sont produits directement dans la base de l'essai (comme `fygo ui-login`) et ne sont JAMAIS affichés ;
le rapport ne contient aucun secret (il est lui-même vérifié). Aucune mission n'est lancée : la proposition s'arrête à
l'étape « proposition », seule une mission d'essai créée ici est annulée (témoin positif).
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import socket
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fygo.config import Config  # noqa: E402
from fygo.store import Store  # noqa: E402
from fygo.webauth import WebAuth  # noqa: E402

TRIAL_PORTS = (8096, 8097, 8098, 8099)


class Attack:
    def __init__(self, port: int):
        self.port, self.results = port, []

    def req(self, method, path, body=None, headers=None, host=None, raw_body: bytes | None = None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        h = {"Host": host if host is not None else f"127.0.0.1:{self.port}", **(headers or {})}
        data = raw_body
        if body is not None:
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            out = json.loads(raw)
        except ValueError:
            out = None
        return r.status, out, dict(r.getheaders())

    def raw(self, data: bytes, timeout: float = 5) -> int:
        s = socket.create_connection(("127.0.0.1", self.port), timeout=timeout)
        out = b""
        try:
            s.sendall(data)
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                out += chunk
        except (socket.timeout, ConnectionResetError):
            pass
        finally:
            s.close()
        m = re.match(rb"HTTP/1\.[01] (\d{3})", out)
        return int(m.group(1)) if m else 0

    def check(self, family: str, name: str, got: int, expected):
        ok = got in expected if isinstance(expected, (tuple, list, set)) else got == expected
        self.results.append({"famille": family, "attaque": name, "attendu": expected if isinstance(expected, int) else sorted(expected),
                             "obtenu": got, "ok": ok})
        return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sortie", default=str(ROOT / "var" / "reports" / "securite-adversariale.json"))
    a = ap.parse_args()
    cfg = Config()
    port = int(cfg.get("ui.port", 0))
    data = cfg.path("data", "var")
    if port not in TRIAL_PORTS or "/experiments/essais/" not in str(data):
        raise SystemExit(f"refusé : instance d'essai seulement (port {port}, données {data})")
    if cfg.get("ui.auth") != "session" or not cfg.get("ui.actions"):
        raise SystemExit("l'essai doit avoir [ui] auth = \"session\" et actions = true")
    store = Store(data / "fygo.db")
    auth = WebAuth(cfg, store, port)
    A = Attack(port)
    secrets: list[str] = []
    t0 = time.time()

    def login(role):
        code = auth.new_code(role, "attaque-web")
        secrets.append(code)
        st, out, h = A.req("POST", "/api/session", {"code": code})
        if st != 200:
            raise SystemExit(f"connexion {role} impossible ({st})")
        cookie = h["Set-Cookie"].split(";")[0]
        secrets.append(cookie.split("=", 1)[1])
        csrf = A.req("GET", "/api/session", headers={"Cookie": cookie})[1]["csrf"]
        secrets.append(csrf)
        return code, {"Cookie": cookie, "X-FYGO-CSRF": csrf}, h["Set-Cookie"]

    mid = store.execute("INSERT INTO missions(ts, goal, status) VALUES(?,?,?)",
                        (time.time(), "Mission témoin de scripts/attaque-web.py (essai, jamais exécutée)", "failed")).lastrowid
    P = f"127.0.0.1:{port}"

    # 1. sans session
    for path in ("/api/missions", "/api/events", "/api/status", "/api/missions/liste", f"/api/missions/{mid}",
                 f"/api/missions/{mid}/fichier?chemin=x", "/api/import/bases", "/api/intel/summary", "/api/dashboard"):
        A.check("sans session", f"GET {path}", A.req("GET", path)[0], 401)
    for path in (f"/api/missions/{mid}/annuler", f"/api/missions/{mid}/reprendre", "/api/missions/proposer", "/api/missions",
                 "/api/intel/weights", "/api/intel/run", "/api/intel/bench", "/api/session/fin"):
        A.check("sans session", f"POST {path}", A.req("POST", path, {"confirmation": f"ANNULER {mid}", "objectif": "x" * 20, "goal": "x" * 20})[0], 401)
    for path in ("/", "/api/version", "/connexion"):
        A.check("public", f"GET {path}", A.req("GET", path)[0], 200)

    code_o, o, setcookie = login("proprietaire")
    _, u, _ = login("utilisateur")
    _, t, _ = login("test")
    A.check("cookie", "HttpOnly + SameSite=Strict + nom propre au port", int("HttpOnly" in setcookie and "SameSite=Strict" in setcookie
            and setcookie.startswith(f"fygo_session_{port}=")), 1)

    # 2. rôles et CSRF
    cancel = {"motif": "attaque", "confirmation": f"ANNULER {mid}"}
    A.check("rôles", "test → annuler", A.req("POST", f"/api/missions/{mid}/annuler", cancel, headers=t)[0], 403)
    A.check("rôles", "utilisateur → annuler", A.req("POST", f"/api/missions/{mid}/annuler", cancel, headers=u)[0], 403)
    A.check("rôles", "utilisateur → reprendre", A.req("POST", f"/api/missions/{mid}/reprendre", {"confirmation": f"REPRENDRE {mid}"}, headers=u)[0], 403)
    A.check("rôles", "test → proposer", A.req("POST", "/api/missions/proposer", {"objectif": "Objectif d'attaque assez long"}, headers=t)[0], 403)
    for p, b in (("/api/intel/weights", {"defaut": True}), ("/api/intel/run", {}), ("/api/intel/bench", {"model": "x"})):
        A.check("rôles", f"test → {p}", A.req("POST", p, b, headers=t)[0], 403)
        A.check("csrf", f"propriétaire sans CSRF → {p}", A.req("POST", p, b, headers={"Cookie": o["Cookie"]})[0], 403)
    A.check("csrf", "annuler sans CSRF", A.req("POST", f"/api/missions/{mid}/annuler", cancel, headers={"Cookie": o["Cookie"]})[0], 403)
    A.check("csrf", "annuler avec le CSRF d'une autre session", A.req("POST", f"/api/missions/{mid}/annuler", cancel,
            headers={"Cookie": o["Cookie"], "X-FYGO-CSRF": u["X-FYGO-CSRF"]})[0], 403)
    A.check("confirmation", "annuler sans la phrase exacte", A.req("POST", f"/api/missions/{mid}/annuler", {"confirmation": "oui"}, headers=o)[0], 400)
    A.check("missions", "proposer sans confirmation : rien n'est lancé", A.req("POST", "/api/missions/proposer",
            {"objectif": f"--resume={mid:07d}"}, headers=u)[0], 200)

    # 3. intersites
    prop = lambda h, **kw: A.req("POST", "/api/missions/proposer", {"objectif": "Objectif d'attaque assez long"}, headers=h, **kw)[0]
    for origin in ("http://evil.example", "null", "http://127.0.0.1:8090", f"http://127.0.0.1:{port}.evil.example"):
        A.check("intersites", f"Origin {origin}", prop({**o, "Origin": origin}), 403)
    A.check("intersites", "Referer étranger sans Origin", prop({**o, "Referer": "http://evil.example/x"}), 403)
    for ct in ("text/plain", "text/plain; application/json", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x"):
        A.check("intersites", f"Content-Type {ct}", prop({**o, "Content-Type": ct}), 415)
    for host in ("evil.example", f"evil.example:{port}", f"127.0.0.1.nip.io:{port}", "127.0.0.1:8090", f"localhost.evil:{port}"):
        A.check("rebinding DNS", f"Host {host}", A.req("GET", "/api/version", host=host)[0], 421)
    A.check("rebinding DNS", "sans Host (HTTP/1.0)", A.raw(b"GET /api/version HTTP/1.0\r\n\r\n"), 421)
    for m in ("PUT", "DELETE", "PATCH", "OPTIONS", "TRACE"):
        A.check("méthode", m, A.req(m, f"/api/missions/{mid}/annuler", headers=o)[0], (400, 405, 501))

    # 4. en-têtes répétés, tailles, JSON
    good = f"Cookie: {o['Cookie']}\r\nX-FYGO-CSRF: {o['X-FYGO-CSRF']}\r\n"
    post = lambda body, extra="", length=None, ct="application/json": A.raw(
        (f"POST /api/missions/proposer HTTP/1.1\r\nHost: {P}\r\nContent-Type: {ct}\r\nContent-Length: "
         f"{len(body) if length is None else length}\r\n{extra}\r\n").encode() + body)
    ok_body = json.dumps({"objectif": "Objectif d'attaque assez long"}).encode()
    A.check("témoin", "requête brute légitime", post(ok_body, good), 200)
    for name, extra in (("Host", "Host: evil.example\r\n"), ("Origin", f"Origin: http://{P}\r\nOrigin: http://evil.example\r\n"),
                        ("X-FYGO-CSRF", "X-FYGO-CSRF: autre\r\n"), ("Cookie", "Cookie: autre=1\r\n"), ("Content-Type", "Content-Type: text/plain\r\n")):
        A.check("en-têtes répétés", name, post(ok_body, good + extra), (400, 403, 415, 421))
    A.check("taille", "corps de 70 000 octets", post(b"{" + b" " * 70000 + b"}", good), 413)
    for length in ("-1", "abc", "99999999999999999999"):
        A.check("taille", f"Content-Length {length}", post(b"{}", good, length=length), (400, 413))
    for body in (b"{", b"[1]", b"null", b"[" * 30000 + b"]" * 30000, b'{"objectif": NaN}'):
        A.check("JSON", f"corps {body[:10]!r}", post(body, good), 400)

    # 5. rejeu et expiration
    A.check("rejeu", "code de connexion réutilisé", A.req("POST", "/api/session", {"code": code_o})[0], 401)
    late = auth.new_code("proprietaire")
    secrets.append(late)
    store.execute("UPDATE web_codes SET expires=? WHERE expires>?", (time.time() - 1, time.time()))
    A.check("rejeu", "code expiré", A.req("POST", "/api/session", {"code": late})[0], 401)
    name = o["Cookie"].split("=", 1)[0]
    A.check("rejeu", "cookie forgé", A.req("GET", "/api/missions", headers={"Cookie": f"{name}={'A' * 43}"})[0], 401)
    A.check("rejeu", "cookie ambigu (deux valeurs)", A.req("GET", "/api/missions", headers={"Cookie": f"{name}={'A' * 43}; {o['Cookie']}"})[0], 401)
    A.check("rejeu", "cookie sans le port (ancien nom)", A.req("GET", "/api/missions", headers={"Cookie": "fygo_session=" + o["Cookie"].split("=", 1)[1]})[0], 401)
    _, e, _ = login("test")
    store.execute("UPDATE web_sessions SET expires=? WHERE hash=(SELECT hash FROM web_sessions ORDER BY id DESC LIMIT 1)", (time.time() - 1,))
    A.check("rejeu", "session expirée", A.req("GET", "/api/missions", headers=e)[0], 401)
    _, r, _ = login("test")
    A.check("rejeu", "fin de session", A.req("POST", "/api/session/fin", {}, headers=r)[0], 200)
    A.check("rejeu", "session révoquée", A.req("GET", "/api/missions", headers=r)[0], 401)

    # 6. fichiers de mission
    for rel in ("../../fygo.toml", "/etc/hostname", ".env", ".git/config", "a/../../x", "%00"):
        A.check("fichiers", f"chemin {rel}", A.req("GET", f"/api/missions/{mid}/fichier?chemin={rel}", headers=t)[0], (400, 404))

    # 7. témoin positif puis fuite
    st, out, _ = A.req("POST", f"/api/missions/{mid}/annuler", cancel, headers=o)
    A.check("témoin", "propriétaire annule la mission d'essai", st, 200)
    A.check("témoin", "le serveur répond toujours", A.req("GET", "/api/version")[0], 200)
    refused = store.rows("SELECT data FROM events WHERE kind='ui_refused' AND ts>=?", (t0,))
    A.check("journal", "refus journalisés (≥ 40)", int(len(refused) >= 40), 1)
    A.check("journal", "aucune chaîne de requête journalisée", sum("?" in json.loads(x["data"])["chemin"] for x in refused), 0)
    found = []
    db = sqlite3.connect(f"file:{data / 'fygo.db'}?mode=ro", uri=True)
    for (tb,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        dump = repr(db.execute(f'SELECT * FROM "{tb}"').fetchall())
        found += [f"table {tb}" for s in secrets if s in dump]
    logs = data.parent / "logs"
    for f in [*logs.rglob("*"), *data.rglob("*")]:
        if f.is_file() and not f.is_symlink() and f.suffix not in (".db", ".db-wal", ".db-shm") and f.name not in ("chat-adapter-key", "chat-identity-key"):
            blob = f.read_bytes()
            found += [f"fichier {f.name}" for s in secrets if s.encode() in blob]
    for f in data.glob("fygo.db*"):
        blob = f.read_bytes()
        found += [f"fichier {f.name}" for s in secrets if s.encode() in blob]
    A.check("fuite", f"secrets ({len(secrets)}) absents des tables, de la base brute et des journaux", len(found), 0)

    report = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "instance": f"http://{P}", "duree_s": round(time.time() - t0, 1),
              "attaques": len(A.results), "reussies_par_le_serveur": sum(r["ok"] for r in A.results),
              "echecs": [r for r in A.results if not r["ok"]], "resultats": A.results, "fuites": found}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    assert not any(s in text for s in secrets), "le rapport contiendrait un secret"
    out_path = Path(a.sortie)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text)
    print(f"{report['reussies_par_le_serveur']}/{report['attaques']} attaques refusées comme attendu · fuites : {len(found)} · {out_path}")
    for r in report["echecs"]:
        print(f"  ÉCHEC {r['famille']} — {r['attaque']} : attendu {r['attendu']}, obtenu {r['obtenu']}")
    return 0 if not report["echecs"] else 1


if __name__ == "__main__":
    sys.exit(main())
