"""Campagne adversariale (docs/SECURITE-ADVERSARIALE.md, critères C1–C12) : fygo-ui (identité web, routes, missions,
fichiers) et identité signée du chat. Sans réseau externe ni GPU : serveurs sur 127.0.0.1, faux modèle de tests/fake.py,
lancements systemd et tâches de veille remplacés par des doublures.

Chaque test essaie de faire céder un contrôle précis ; un test qui passe = l'attaque est refusée sans effet ni fuite."""
import base64
import hashlib
import hmac
import json
import math
import os
import re
import socket
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

os.environ.setdefault("FYGO_CHAT_MISSIONS", "thread")

import fygo.intel.web as intel_web
from chat import identity
from chat.identity import IdentityError, Principal, principal, verify
from fygo import webmissions as wm
from fygo.webauth import WebAuth
from tests.test_chat_identity import IdentityCase
from tests.test_webauth import WebBase

WEB = Path(__file__).resolve().parent.parent / "fygo" / "web.py"
INTEL = Path(__file__).resolve().parent.parent / "fygo" / "intel" / "web.py"
API_KEY = "cle-api-de-test-" + "k" * 24


# --- énumération des routes à partir du code source (C1) ------------------------------------------------------------

def routes() -> dict:
    """Routes GET et POST de fygo/web.py (et des modules qu'il délègue), lues dans le source : une route ajoutée plus tard
    est automatiquement attaquée."""
    src = WEB.read_text()
    get_src = src[src.index("def _get(self):"):src.index("def _post(self):")]
    post_src = src[src.index("def _post(self):"):src.index("srv = ThreadingHTTPServer")]
    lit = re.compile(r'"(/(?:api|v1)/[^"\s]*)"')
    subs = re.search(r"MID = re\.compile\(r\"\^/api/missions/\(\\d\{1,9\}\)\(([^)]*)\)", src).group(1).split("|")
    isrc = INTEL.read_text()
    intel_get = re.findall(r'path == "(/api/intel/[^"]+)"', isrc[isrc.index("def handle_get"):isrc.index("def handle_post")])
    intel_post = re.findall(r'path == "(/api/intel/[^"]+)"', isrc[isrc.index("def handle_post"):])
    public = tuple(re.search(r"PUBLIC_API = \(([^)]*)\)", src).group(1).replace('"', "").replace(" ", "").split(","))
    concrete = lambda paths: sorted({p for p in paths if not p.endswith("/")})
    get = concrete(lit.findall(get_src) + intel_get + ["/api/missions/1" + s for s in [""] + subs])
    post = concrete(lit.findall(post_src) + intel_post + ["/api/missions/1" + s for s in subs if f'"{s}"' in post_src])
    return {"get": get, "post": post, "public": tuple(p for p in public if p)}


ROUTES = routes()
# routes POST qui modifient un état et doivent exiger permission + CSRF (la connexion et le passage du modèle sont à part)
WRITES = [p for p in ROUTES["post"] if p not in ("/api/session", "/v1/chat/completions", "/api/session/fin")]
BODY = {"goal": "Objectif de mission d'attaque", "objectif": "Objectif de mission d'attaque", "confirmation": True,
        "motif": "attaque", "id": 1, "status": "lu", "defaut": True, "phases": [], "model": "small", "code": "x" * 30}


class Adv(WebBase):
    ui = {"auth": "session", "actions": True}

    def setUp(self):
        intel_web._intel.clear()
        super().setUp()
        self.jobs = []
        p = mock.patch.object(intel_web, "_job", lambda name, fn: self.jobs.append(name) or {"tache": name})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(intel_web._intel.clear)

    def login(self, role, auth=None):
        code = (auth or self.auth).new_code(role, "attaque")
        st, out, h = self.req("POST", "/api/session", {"code": code})
        self.assertEqual(st, 200, out)
        cookie = h["Set-Cookie"].split(";")[0]
        info = self.req("GET", "/api/session", headers={"Cookie": cookie})[1]
        return code, {"Cookie": cookie, "X-FYGO-CSRF": info["csrf"]}

    def state(self) -> str:
        """Empreinte de tout ce qu'une attaque pourrait modifier (hors journal des refus)."""
        db = self.sys.store.db
        parts = []
        for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE '%fts%' ORDER BY name"):
            if t in ("events", "web_sessions", "web_codes"):
                continue
            parts.append((t, [tuple(r) for r in db.execute(f"SELECT * FROM {t}").fetchall()]))
        parts.append(self.sys.store.rows("SELECT kind FROM events WHERE kind NOT IN ('ui_refused','ui_code','ui_login','ui_logout')"))
        if intel_web._intel:
            it = intel_web._intel["i"].db
            parts.append([tuple(r) for r in it.execute("SELECT * FROM sqlite_master").fetchall()])
            for t in ("items", "recos", "weights"):
                try:
                    parts.append([tuple(r) for r in it.execute(f"SELECT * FROM {t}").fetchall()])
                except Exception:
                    pass
        parts.append(list(self.jobs))
        return repr(parts)

    def raw(self, data: bytes, timeout: float = 4) -> bytes:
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
        return out

    def raw_post(self, path, body: bytes, extra: str = "", ctype="application/json", length=None) -> bytes:
        h = f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nContent-Type: {ctype}\r\n"
        h += f"Content-Length: {len(body) if length is None else length}\r\n{extra}\r\n"
        return self.raw(h.encode() + body)


# --- C1 / C2 : chaque route ---------------------------------------------------------------------------------------------

class TestRoutesEnumerees(Adv):
    def test_enumeration_trouve_les_routes(self):
        self.assertGreaterEqual(len(ROUTES["get"]), 25, ROUTES["get"])
        self.assertGreaterEqual(len(WRITES), 8, WRITES)
        for p in ("/api/missions/1/annuler", "/api/missions/proposer", "/api/intel/bench", "/api/missions"):
            self.assertIn(p, ROUTES["post"])

    def test_chaque_get_prive_refuse_sans_session(self):
        before = self.state()
        for p in ROUTES["get"]:
            st = self.req("GET", p)[0]
            if p.startswith(ROUTES["public"]):
                self.assertNotIn(st, (401, 403, 500), p)
            elif p == "/v1/models":
                self.assertEqual(st, 401, p)
            else:
                self.assertEqual(st, 401, p)
        self.assertEqual(self.state(), before, "l'attaque a modifié l'état")

    def test_chaque_post_refuse_sans_session_et_sans_effet(self):
        self.mission("failed")
        before = self.state()
        for p in ROUTES["post"]:
            st, out, _ = self.req("POST", p, BODY)
            self.assertIn(st, (401, 403), f"{p} → {st} {out}")
        self.assertEqual(self.state(), before, "l'attaque a modifié l'état")

    def test_chaque_ecriture_exige_la_permission(self):
        self.mission("failed")
        _, t = self.login("test")                                  # rôle en lecture seule
        before = self.state()
        for p in WRITES:
            st, out, _ = self.req("POST", p, BODY, headers=t)
            self.assertEqual(st, 403, f"{p} → {st} {out}")
        self.assertEqual(self.state(), before, "l'attaque a modifié l'état")

    def test_chaque_ecriture_exige_le_csrf_de_la_session(self):
        self.mission("failed")
        _, o = self.login("proprietaire")
        _, autre = self.login("proprietaire")
        before = self.state()
        for csrf in (None, "", autre["X-FYGO-CSRF"], o["X-FYGO-CSRF"][:-1] + ("1" if o["X-FYGO-CSRF"].endswith("0") else "0"), o["X-FYGO-CSRF"].upper()):
            h = {"Cookie": o["Cookie"], **({"X-FYGO-CSRF": csrf} if csrf is not None else {})}
            for p in WRITES + ["/api/session/fin"]:
                st, out, _ = self.req("POST", p, BODY, headers=h)
                self.assertEqual(st, 403, f"{p} csrf={csrf!r} → {st} {out}")
        self.assertEqual(self.state(), before, "l'attaque a modifié l'état")

    def test_temoin_le_proprietaire_peut_ecrire(self):
        _, o = self.login("proprietaire")
        self.assertEqual(self.req("POST", "/api/intel/weights", {"defaut": True}, headers=o)[0], 200)
        self.assertEqual(self.req("POST", "/api/intel/run", {}, headers=o)[0], 202)
        self.assertEqual(self.jobs, ["execution"])


# --- C5 : requêtes intersites --------------------------------------------------------------------------------------------

class TestIntersites(Adv):
    def propose(self, headers, **kw):
        return self.req("POST", "/api/missions/proposer", {"objectif": "Écrire un rapport d'essai"}, headers=headers, **kw)

    def test_origines(self):
        _, o = self.login("proprietaire")
        for origin in ("http://evil.example", "null", f"http://127.0.0.1:{self.port + 1}", f"https://127.0.0.1:{self.port}",
                       f"http://127.0.0.1:{self.port}.evil.example", "http://localhost"):
            self.assertEqual(self.propose({**o, "Origin": origin})[0], 403, origin)
        self.assertEqual(self.propose({**o, "Origin": f"http://127.0.0.1:{self.port}"})[0], 200)

    def test_referer_etranger_sans_origin(self):
        _, o = self.login("proprietaire")
        self.assertEqual(self.propose({**o, "Referer": "http://evil.example/page"})[0], 403)
        self.assertEqual(self.propose({**o, "Referer": "null"})[0], 403)
        self.assertEqual(self.propose({**o, "Referer": f"http://127.0.0.1:{self.port}/missions"})[0], 200)
        self.assertEqual(self.propose(o)[0], 200)                               # outils en ligne de commande : ni l'un ni l'autre

    def test_content_type_hors_json(self):
        _, o = self.login("proprietaire")
        for ct in ("text/plain", "text/plain; application/json", "text/plain;charset=application/json", "application/x-www-form-urlencoded",
                   "multipart/form-data; boundary=application/json", "application/jsonp", ""):
            self.assertEqual(self.propose({**o, "Content-Type": ct})[0], 415, ct)
        self.assertEqual(self.propose({**o, "Content-Type": "application/json; charset=utf-8"})[0], 200)
        self.assertEqual(self.propose({**o, "Content-Type": "Application/JSON"})[0], 200)

    def test_rebinding_dns_host(self):
        for host in ("evil.example", f"evil.example:{self.port}", f"127.0.0.1.evil.example:{self.port}", f"127.0.0.1:{self.port + 1}",
                     "127.0.0.1", f"0.0.0.0:{self.port}", f"127.1:{self.port}", ""):
            self.assertEqual(self.req("GET", "/api/version", host=host or " ")[0], 421, host)
        nohost = self.raw(b"GET /api/version HTTP/1.0\r\n\r\n")
        self.assertTrue(nohost.startswith(b"HTTP/1.0 421"), nohost[:40])

    def test_en_tetes_de_securite_repetes(self):
        _, o = self.login("proprietaire")
        good = f"Cookie: {o['Cookie']}\r\nX-FYGO-CSRF: {o['X-FYGO-CSRF']}\r\n"
        body = json.dumps({"objectif": "Écrire un rapport d'essai"}).encode()
        self.assertTrue(self.raw_post("/api/missions/proposer", body, good).startswith(b"HTTP/1.0 200"))
        attacks = {
            "Host": good + "Host: evil.example\r\n",
            "Origin": good + f"Origin: http://127.0.0.1:{self.port}\r\nOrigin: http://evil.example\r\n",
            "X-FYGO-CSRF": good + "X-FYGO-CSRF: autre\r\n",
            "Cookie": good + "Cookie: fygo=1\r\n",
            "Content-Type": good + "Content-Type: text/plain\r\n",
        }
        for name, extra in attacks.items():
            r = self.raw_post("/api/missions/proposer", body, extra)
            self.assertRegex(r[:12].decode(), r"HTTP/1\.0 4\d\d", name)

    def test_cookie_de_session_ambigu(self):
        _, o = self.login("proprietaire")
        name, tok = o["Cookie"].split("=", 1)
        forged = f"{name}=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        for c in (f"{forged}; {o['Cookie']}", f"{o['Cookie']}; {forged}"):
            self.assertEqual(self.req("GET", "/api/missions", headers={"Cookie": c})[0], 401, c[:30])

    def test_methodes_inattendues(self):
        mid = self.mission()
        _, o = self.login("proprietaire")
        before = self.state()
        for m in ("PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT", "HEAD"):
            st = self.req(m, f"/api/missions/{mid}/annuler", {"confirmation": f"ANNULER {mid}"}, headers=o)[0] if m != "HEAD" else \
                self.req(m, "/api/missions", headers=o)[0]
            self.assertGreaterEqual(st, 400, m)
            self.assertNotIn("Access-Control-Allow-Origin", self.req("OPTIONS", "/api/missions", headers={"Origin": "http://evil.example"})[2])
        self.assertEqual(self.state(), before, "l'attaque a modifié l'état")


# --- C6 : rejeu et expiration --------------------------------------------------------------------------------------------

class TestRejeu(Adv):
    def test_code_et_session(self):
        code, o = self.login("proprietaire")
        self.assertEqual(self.req("POST", "/api/session", {"code": code})[0], 401)                    # code rejoué
        late = self.auth.new_code("proprietaire")
        self.sys.store.execute("UPDATE web_codes SET expires=?", (time.time() - 1,))
        self.assertEqual(self.req("POST", "/api/session", {"code": late})[0], 401)                    # code expiré
        self.assertEqual(self.req("GET", "/api/missions", headers=o)[0], 200)
        self.sys.store.execute("UPDATE web_sessions SET expires=?", (time.time() - 1,))
        self.assertEqual(self.req("GET", "/api/missions", headers=o)[0], 401)                         # session expirée
        _, o2 = self.login("proprietaire")
        self.auth.revoke()
        self.assertEqual(self.req("GET", "/api/missions", headers=o2)[0], 401)                        # session révoquée
        self.assertIn(self.req("POST", "/api/session/fin", {}, headers=o2)[0], (401, 403))

    def test_cookie_forge(self):
        name = self.login("test")[1]["Cookie"].split("=", 1)[0]
        for v in ("x", "A" * 43, "A" * 5000, "' OR 1=1 --", "%00", "abc;def"):
            self.assertEqual(self.req("GET", "/api/missions", headers={"Cookie": f"{name}={v}"})[0], 401, v[:20])

    def test_le_cookie_porte_le_port_de_l_instance(self):
        """Les cookies ne sont pas isolés par port : deux instances (production :8090, essai :8096) ne doivent pas se
        partager le même nom de cookie (sinon se connecter à l'une déconnecte l'autre, et l'une reçoit le jeton de l'autre)."""
        _, h = self.login("test")
        self.assertTrue(h["Cookie"].startswith(f"fygo_session_{self.port}="), h["Cookie"][:25])
        other = WebAuth(self.sys.cfg, self.sys.store, self.port + 1)
        token = h["Cookie"].split("=", 1)[1]
        self.assertIsNone(other.session({"Cookie": f"fygo_session={token}"}))

    def test_rejeu_de_session_vers_une_autre_instance(self):
        _, h = self.login("proprietaire")
        other = WebAuth(self.sys.cfg, self.sys.store, self.port + 1)
        self.assertIsNone(other.session({"Cookie": h["Cookie"]}))


# --- C7 / C8 : missions et fichiers ---------------------------------------------------------------------------------------

class TestMissions(Adv):
    def launch(self, headers, objectif):
        runs = []
        fake = lambda args, **k: runs.append(args) or mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(wm.shutil, "which", lambda n: "/usr/bin/systemd-run"), mock.patch.object(wm.subprocess, "run", fake):
            st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": objectif, "confirmation": True}, headers=headers)
        return st, runs

    def test_permissions_par_role(self):
        mid = self.mission("failed")
        _, t = self.login("test")
        _, u = self.login("utilisateur")
        for h, path, body in ((t, f"/api/missions/{mid}/annuler", {"confirmation": f"ANNULER {mid}"}),
                              (u, f"/api/missions/{mid}/annuler", {"confirmation": f"ANNULER {mid}"}),
                              (t, f"/api/missions/{mid}/reprendre", {"confirmation": f"REPRENDRE {mid}"}),
                              (u, f"/api/missions/{mid}/reprendre", {"confirmation": f"REPRENDRE {mid}"}),
                              (t, "/api/missions/proposer", {"objectif": "Objectif assez long", "confirmation": True})):
            self.assertEqual(self.req("POST", path, body, headers=h)[0], 403, path)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "failed")
        self.assertEqual(self.launch(u, "Objectif légitime de l'utilisateur")[0], 200)

    def test_objectif_ne_peut_pas_injecter_d_option(self):
        """« utilisateur » peut proposer, pas reprendre : un objectif « --resume=… » ne doit pas devenir une option."""
        mid = self.mission("failed")
        _, u = self.login("utilisateur")
        for goal in (f"--resume={mid:07d}", f"--resume={mid:07d} --confirm", "--repo=/etc/xxxxx", "-h --help ----"):
            st, runs = self.launch(u, goal)
            if st == 200:
                argv = runs[-1][runs[-1].index("mission") + 1:]
                self.assertEqual(argv[-2:], ["--", goal], argv)
                self.assertTrue(all(a.startswith("--lance-par=web:") for a in argv[:-2]), argv)   # V0.12 : origine du lancement
            else:
                self.assertEqual(st, 400)

    def test_fichiers_confines(self):
        mid = self.mission()
        ws = self.sys.orchestrator._ws(mid)
        (ws / "sous").mkdir(parents=True)
        (ws / "rapport.md").write_text("ok")
        outside = Path(self.tmp.name) / "secret.txt"
        outside.write_text("SECRET-HORS-ESPACE")
        os.link(outside, ws / "lien-physique.md")
        (ws / ".env").write_text("CLE=SECRET-CACHE")
        (ws / "sous" / ".cache.md").write_text("SECRET-CACHE")
        (ws / ".git").mkdir()
        (ws / ".git" / "config").write_text("[core]")
        (ws / "dossier-lie").symlink_to(Path(self.tmp.name))
        (ws / "lien.md").symlink_to(outside)
        listed = [f["chemin"] for f in wm.workspace_files(self.sys, mid)]
        self.assertEqual(listed, ["rapport.md"])
        bad = ("../secret.txt", "/etc/hostname", "lien.md", "dossier-lie/secret.txt", "lien-physique.md", ".env", "sous/.cache.md",
               ".git/config", "sous/../../secret.txt", "rapport.md\0", "./rapport.md", "sous//x", "%2e%2e/secret.txt", "rapport.md/")
        for rel in bad:
            with self.assertRaises(ValueError, msg=rel):
                wm.file_view(self.sys, mid, rel)
        _, t = self.login("test")
        for rel in ("..%2Fsecret.txt", "lien-physique.md", ".env", "dossier-lie%2Fsecret.txt"):
            st, out, _ = self.req("GET", f"/api/missions/{mid}/fichier?chemin={rel}", headers=t)
            self.assertEqual(st, 404, rel)
            self.assertNotIn("SECRET", json.dumps(out))

    def test_apercu_borne(self):
        mid = self.mission()
        ws = self.sys.orchestrator._ws(mid)
        ws.mkdir(parents=True)
        with open(ws / "gros.log", "wb") as f:
            f.truncate(wm.MAX_PREVIEW * 64)
            f.seek(0)
            f.write(b"debut")
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("lecture intégrale")):
            r = wm.file_view(self.sys, mid, "gros.log")
        self.assertTrue(r.get("tronque") or r.get("apercu") is None)


# --- C9 : aucune fuite ---------------------------------------------------------------------------------------------------

def leaks(root: Path, db: sqlite3.Connection, secrets: list, skip: set) -> list:
    """Cherche chaque secret dans toutes les tables de la base et dans tous les fichiers produits (sauf les fichiers de clé)."""
    found = []
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        dump = repr([tuple(r) for r in db.execute(f'SELECT * FROM "{t}"').fetchall()])
        found += [f"table {t}" for s in secrets if s in dump]
    for p in root.rglob("*"):
        if p.is_file() and not p.is_symlink() and p.name not in skip:
            data = p.read_bytes()
            found += [f"fichier {p.name}" for s in secrets if s.encode() in data]
    return found


class TestFuites(Adv):
    def test_aucun_secret_web_dans_la_base_ni_les_journaux(self):
        mid = self.mission("failed")
        code, o = self.login("proprietaire")
        unused = self.auth.new_code("test")
        token = o["Cookie"].split("=", 1)[1]
        _, o2 = self.login("utilisateur")
        token2 = o2["Cookie"].split("=", 1)[1]
        real = self.sys.cfg.endpoint
        with mock.patch.object(self.sys.cfg, "endpoint", lambda n: (real(n)[0], API_KEY) if n == "local" else real(n)):
            self.assertEqual(self.req("GET", "/v1/models", headers={"Authorization": f"Bearer {API_KEY}"})[0], 200)
            self.req("GET", "/v1/models", headers={"Authorization": f"Bearer {API_KEY}x"})
            self.req("POST", "/v1/chat/completions", {"model": "inconnu"}, headers={"Authorization": f"Bearer {API_KEY}x"})
        # chemins de refus et d'erreur, secrets glissés partout où un attaquant ou une maladresse pourrait les mettre
        self.req("GET", f"/api/missions?code={unused}&csrf={o['X-FYGO-CSRF']}&jeton={token}")
        self.req("GET", f"/api/events?cle={API_KEY}", host="evil.example")
        self.req("POST", f"/api/missions/{mid}/annuler?jeton={token}", {"confirmation": f"ANNULER {mid}"},
                 headers={"Cookie": o["Cookie"], "X-FYGO-CSRF": o2["X-FYGO-CSRF"]})
        self.req("POST", f"/api/missions/{mid}/reprendre", {"confirmation": f"REPRENDRE {mid}"}, headers=o2)
        self.req("POST", "/api/session", {"code": code})
        self.req("POST", "/api/session", {"code": unused + "x"})
        self.req("POST", "/api/session/fin", {}, headers={"Cookie": o2["Cookie"], "X-FYGO-CSRF": o["X-FYGO-CSRF"]})
        self.req("POST", "/api/missions/proposer", {"objectif": f"x {token}"}, headers={"Cookie": o["Cookie"]})
        self.raw_post("/api/missions/proposer", b"{", f"Cookie: {o['Cookie']}\r\nX-FYGO-CSRF: {o['X-FYGO-CSRF']}\r\n")
        self.req("GET", f"/api/missions/{mid}/fichier?chemin=../{token}", headers=o)
        self.req("POST", "/api/session/fin", {}, headers=o)
        refused = self.refusals()
        self.assertGreaterEqual(len(refused), 8)
        self.assertTrue(all("?" not in r["chemin"] for r in refused), [r["chemin"] for r in refused if "?" in r["chemin"]])
        secrets = [code, unused, token, token2, o["X-FYGO-CSRF"], o2["X-FYGO-CSRF"], API_KEY]
        self.assertEqual(leaks(Path(self.tmp.name), self.sys.store.db, secrets, set()), [])
        self.assertNotIn(token, json.dumps(self.req("GET", "/api/events?limit=500", headers=self.login("proprietaire")[1])[1]))


# --- C10 : robustesse ----------------------------------------------------------------------------------------------------

class TestRobustesse(Adv):
    def setUp(self):
        super().setUp()
        self.code, self.o = self.login("proprietaire")
        self.h = f"Cookie: {self.o['Cookie']}\r\nX-FYGO-CSRF: {self.o['X-FYGO-CSRF']}\r\n"

    def status(self, r: bytes) -> int:
        m = re.match(rb"HTTP/1\.[01] (\d{3})", r)
        return int(m.group(1)) if m else 0

    def test_corps_trop_grand(self):
        self.assertEqual(self.status(self.raw_post("/api/missions/proposer", b"{" + b" " * 70000 + b"}", self.h)), 413)

    def test_content_length_invalide(self):
        for length in ("-1", "abc", "1e3", " ", "99999999999999999999"):
            r = self.raw_post("/api/missions/proposer", b"{}", self.h, length=length)
            self.assertIn(self.status(r), (400, 413), f"Content-Length {length!r} → {r[:40]!r}")
        self.assertEqual(self.status(self.raw_post("/api/missions/proposer", b"{}", self.h)), 400)  # serveur toujours vivant

    def test_json_malforme(self):
        for body in (b"{", b"[1,2]", b'"x"', b"null", b"\xff\xfe", b"[" * 30000 + b"]" * 30000, b'{"objectif": NaN}', b"{}" * 2):
            r = self.raw_post("/api/missions/proposer", body, self.h)
            self.assertEqual(self.status(r), 400, f"{body[:12]!r} → {r[:40]!r}")

    def test_parametres_de_requete_malformes(self):
        _, t = self.login("test")
        for p in ("/api/events?mission=abc", "/api/events?limit=abc", "/api/events?limit=-5", "/api/missions/liste?statut=%00",
                  "/api/missions/999999999", "/api/missions/1/fichier?chemin=%00", "/api/import/documents?base=../../x"):
            st = self.req("GET", p, headers=t)[0]
            self.assertIn(st, (200, 400, 404), p)


# --- C3 / C4 : identité signée du chat ---------------------------------------------------------------------------------

SECRET = "secret-de-test-" + "s" * 32


def b64(d) -> str:
    raw = d if isinstance(d, bytes) else json.dumps(d).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def jwt(payload=None, head=None, secret=SECRET, digest=hashlib.sha256, **over) -> str:
    now = int(time.time())
    p = {"sub": "id-bob", "email": "bob@example.org", "role": "user", "iss": "open-webui", "iat": now, "exp": now + 300}
    p.update(over)
    h, b = b64(head or {"alg": "HS256", "typ": "JWT"}), b64(payload if payload is not None else p)
    return f"{h}.{b}.{b64(hmac.new(secret.encode(), f'{h}.{b}'.encode(), digest).digest())}"


class TestJetonsDuChat(Adv):
    def setUp(self):
        super().setUp()
        cfg = self.sys.cfg.raw
        cfg["chat"] = {"identity": "jwt", "users": {"bob@example.org": "chat-lecteur", "dave@example.org": "developer",
                                                    "eve@example.org": "chat-sans-acces"}}
        cfg["guardian"]["roles"].update({"chat": ["kb", "mcp"], "chat-lecteur": ["kb"], "chat-sans-acces": ["kb"]})
        cfg["knowledge"] = {"access": {"chat-lecteur": ["beta"]}}

    def who(self, token):
        return principal(self.sys.cfg, {identity.HEADER: token}, SECRET)

    def refused(self, token, msg=""):
        with self.assertRaises(IdentityError, msg=msg):
            self.who(token)

    def test_temoin(self):
        self.assertEqual(self.who(jwt()).role, "chat-lecteur")

    def test_signature_et_algorithme(self):
        good = jwt()
        h, b, s = good.split(".")
        self.refused(jwt(secret="autre"), "autre secret")
        self.refused(f"{h}.{b}.", "signature vide")
        self.refused(f"{h}.{b}.{s[:-2]}", "signature tronquée")
        self.refused(f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b}.", "alg none")
        self.refused(f"{b64({'alg': 'None'})}.{b}.", "alg None")
        self.refused(jwt(head={"alg": "HS512"}, digest=hashlib.sha512), "HS512")
        self.refused(jwt(head={"alg": "RS256"}), "confusion RS256 signé HMAC")
        self.refused(jwt(head={"alg": ["HS256"]}), "alg liste")
        self.refused(good + ".x", "quatre segments")
        self.refused(good.replace(".", "..", 1), "segment vide")
        self.refused(" " + good + " \t." , "espaces")

    def test_structures_non_objet(self):
        for head, payload in (([1], None), ("HS256", None), (None, [1, 2]), (None, "texte"), (None, 42), (None, None)):
            tok = jwt(head=head, payload=payload) if payload is not None or head is not None else jwt(payload={})
            self.refused(tok, f"{head!r} {payload!r}")

    def test_temps(self):
        now = int(time.time())
        self.refused(jwt(exp=now - 31), "expiré (au-delà de la tolérance)")
        self.assertEqual(self.who(jwt(exp=now - 5)).role, "chat-lecteur")              # tolérance d'horloge de 30 s
        self.refused(jwt(exp=now - 3600, iat=now - 3900), "rejeu tardif")
        self.refused(jwt(nbf=now + 600, exp=now + 900), "pas encore valable (nbf)")
        self.refused(jwt(iat=now + 600, exp=now + 900), "émis dans le futur (iat)")
        self.refused(jwt(iat=now, exp=now + 365 * 86400), "durée de vie excessive")
        self.refused(jwt(iat=None, exp=now + 30 * 86400), "durée de vie excessive sans iat")
        for bad in (float("inf"), float("nan"), "9999999999", True, None, [now + 60]):
            self.refused(jwt(exp=bad), f"exp {bad!r}")
        for bad in (float("nan"), "0", [0]):
            self.refused(jwt(iat=bad), f"iat {bad!r}")
            self.refused(jwt(nbf=bad), f"nbf {bad!r}")

    def test_emetteur_compte_role(self):
        self.refused(jwt(iss="autre"), "émetteur inconnu")
        self.refused(jwt(iss=None), "sans émetteur")
        self.refused(jwt(sub=""), "sans sujet")
        self.refused(jwt(email="inconnu@example.org"), "compte non listé")
        self.refused(jwt(email="dave@example.org"), "rôle hors chat (developer)")
        self.refused(jwt(email="eve@example.org"), "rôle de chat absent de [knowledge.access]")
        self.refused(jwt(email="fygo-local@fygo.local"), "usurpation de l'identité locale")
        self.refused(jwt(iss="fygo-local", sub="fygo-local", email="bob@example.org"), "identité locale altérée")
        self.assertEqual(self.who(jwt(email="BOB@Example.org ")).role, "chat-lecteur")
        self.sys.cfg.raw["chat"]["default_role"] = "developer"
        self.refused(jwt(email="inconnu@example.org"), "rôle par défaut hors chat")

    def test_en_tete_repete(self):
        from email.message import Message
        m = Message()
        m[identity.HEADER] = jwt()
        m[identity.HEADER] = jwt(email="autre@example.org")
        with self.assertRaises(IdentityError):
            principal(self.sys.cfg, m, SECRET)

    def test_identite_desactivee_inchangee(self):
        self.sys.cfg.raw["chat"]["identity"] = "off"
        for tok in ("", "n'importe quoi", jwt(secret="autre"), jwt(head=[1])):
            self.assertEqual(principal(self.sys.cfg, {identity.HEADER: tok}, None), identity.ANONYMOUS)

    def test_role_fixe_bases_et_outils(self):
        g = self.sys.guardian
        self.sys.knowledge.create("alpha")
        self.sys.knowledge.create("beta")
        self.assertEqual(g.kb_allowed("chat-lecteur"), ["beta"])
        self.assertEqual({t["function"]["name"] for t in g.tools_for("chat-lecteur")}, {"kb_search"})
        for tool, args in (("fs_write", {"path": "x.txt", "content": "a"}), ("py_run", {"code": "print(1)"}),
                           ("fs_read", {"path": "x.txt"}), ("web_fetch", {"url": "https://example.org"})):
            self.assertTrue(g.call("chat-lecteur", tool, args).startswith("REFUSÉ"), tool)
        self.assertTrue(g.call("chat-lecteur", "kb_search", {"query": "port", "kb": "alpha"}).startswith("REFUSÉ"))
        self.assertFalse(g.call("developer", "fs_write", {"path": "x.txt", "content": "a"}).startswith("REFUSÉ"))
        self.assertFalse(g.call("developer", "fs_read", {"path": "x.txt"}).startswith("REFUSÉ"))


class TestChatHTTP(IdentityCase):
    """Les mêmes attaques à travers l'adaptateur réel : 403 journalisé, jamais d'erreur interne, aucune fuite."""

    def tok(self, head=None, payload=None, **over):
        now = int(time.time())
        p = {"sub": "id-bob", "email": "bob@example.org", "role": "user", "iss": "open-webui", "iat": now, "exp": now + 300, **over}
        h, b = b64(head or {"alg": "HS256", "typ": "JWT"}), b64(payload if payload is not None else p)
        return f"{h}.{b}.{b64(hmac.new(self.secret.encode(), f'{h}.{b}'.encode(), hashlib.sha256).digest())}"

    def test_jetons_hostiles_403_sans_erreur_interne(self):
        now = int(time.time())
        hostile = [self.tok(head=[1]), self.tok(payload=[1]), self.tok(payload="x"), self.tok(nbf=now + 900, exp=now + 1200),
                   self.tok(exp=now + 400 * 86400), self.tok(exp=float("inf")), self.tok(head={"alg": "none"}), "a.b.c", "x" * 9000]
        before = len(self.sys.store.rows("SELECT id FROM events WHERE kind='chat_identity_refused'"))
        for t in hostile:
            try:
                code = self.as_(None, "fygo-rag", ("user", "Quel est le port ?"), token=t)[0]
            except urllib.error.URLError as e:                     # connexion coupée = exception non rattrapée côté serveur
                self.fail(f"erreur interne pour {t[:30]} : {e}")
            self.assertEqual(code, 403, t[:40])
        after = len(self.sys.store.rows("SELECT id FROM events WHERE kind='chat_identity_refused'"))
        self.assertEqual(after - before, len(hostile))
        self.assertEqual(self.as_("bob", "fygo-rag", ("user", "Quel est le port ?"))[0], 200)

    def test_aucun_secret_du_chat_dans_la_base_ni_les_journaux(self):
        good = self.tok()
        self.fake.responder = lambda p: {"content": "Réponse [1]."}
        self.assertEqual(self.as_(None, "fygo-rag", ("user", "typographie"), token=good)[0], 200)
        bad = self.tok(exp=int(time.time()) - 3600)
        self.as_(None, "fygo-rag", ("user", "x"), token=bad)
        self.as_(None, "fygo-rag", ("user", "x"), token=good[:-3] + "AAA")
        self.as_(None, "fygo-assistant", ("user", "Que peux-tu faire ?"), token=good)
        secrets = [self.secret, self.adapter.key, good, bad, good.split(".")[2], bad.split(".")[2]]
        self.assertEqual(leaks(Path(self.tmp.name), self.sys.store.db, secrets, {"chat-identity-key", "chat-adapter-key"}), [])


class TestConfigPrete(Adv):
    """docs/config-securite-v09.toml : la configuration prête à activer est lue et acceptée telle quelle (sans l'activer)."""

    def test_fragment_valide(self):
        import tomllib
        frag = tomllib.loads((WEB.parent.parent / "docs" / "config-securite-v09.toml").read_text())
        raw = self.sys.cfg.raw
        raw["ui"] = frag["ui"]
        raw["chat"] = frag["chat"]
        prod = tomllib.loads((WEB.parent.parent / "fygo.toml").read_text())          # rôles existants du dépôt, puis fusion
        raw["guardian"]["roles"].update(prod["guardian"]["roles"])
        raw["guardian"]["roles"].update(frag["guardian"]["roles"])
        raw["knowledge"] = {"access": frag["knowledge"]["access"]}
        a = WebAuth(self.sys.cfg, self.sys.store, 8090)
        self.assertEqual((a.mode, a.actions, a.ttl), ("session", True, 28800))
        self.assertTrue("veille.ecrire" in a.roles["proprietaire"] and "veille.ecrire" not in a.roles["utilisateur"])
        self.assertEqual(frag["ui"]["host"], "127.0.0.1")
        for role in set(frag["chat"]["users"].values()):
            identity.check_role(self.sys.cfg, role)


if __name__ == "__main__":
    import unittest
    unittest.main()
