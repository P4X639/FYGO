"""V0.23 (chantier D) : pont chat → portail, rôles, bases et missions par compte, usurpations.

Toujours l'identité vérifiée côté serveur : le jeton signé d'Open WebUI (chat/identity.py) ; jamais un en-tête libre.
"""
import json
import re
import time

from chat import bridge
from fygo import webmissions as wm
from fygo.webauth import AuthError, WebAuth, bases_of, bridged, check_base
from tests.test_chat_identity import IdentityCase, jwt

CODE = re.compile(r"/connexion#code=([A-Za-z0-9_-]{20,})")


class BridgeCase(IdentityCase):
    def setUp(self):
        super().setUp()
        self.sys.cfg.raw["ui"] = {"auth": "session", "port": 8090}
        self.web = WebAuth(self.sys.cfg, self.sys.store, 8090)

    def link(self, who, token=None):
        code, text = self.as_(who, "fygo-rag", ("user", "/portail"), token=token)
        m = CODE.search(text) if code == 200 else None
        return code, text, (m.group(1) if m else None)


class TestBridge(BridgeCase):
    def test_owner_gets_owner_session_once(self):
        code, text, c = self.link("alice")
        self.assertEqual(code, 200, text)
        self.assertIsNotNone(c, text)
        token, s = self.web.redeem(c)
        self.assertEqual(s.role, "proprietaire")
        self.assertEqual(bridged(s), ("id-alice", "chat"))
        with self.assertRaises(AuthError):                     # usage unique
            self.web.redeem(c)

    def test_other_account_gets_user_role_even_if_mapped_to_owner(self):
        self.sys.cfg.raw["chat"]["portail_roles"] = {"chat-lecteur": "proprietaire"}
        code, text, c = self.link("bob")
        self.assertIsNotNone(c, text)
        _, s = self.web.redeem(c)
        self.assertEqual(s.role, "utilisateur")
        self.assertEqual(bridged(s), ("id-bob", "chat-lecteur"))

    def test_no_identity_no_code(self):
        self.sys.cfg.raw["chat"]["identity"] = "off"
        self.assertEqual(bridge.portal_role(self.sys.cfg, "chat"), "proprietaire")
        self.sys.cfg.raw["ui"]["auth"] = "off"
        # identité exigée par l'adaptateur de ce test : sans jeton → 403, avec jeton mais [ui] auth off → pas de code
        self.sys.cfg.raw["chat"]["identity"] = "jwt"
        code, text, c = self.link("alice")
        self.assertEqual(code, 200)
        self.assertIsNone(c)
        self.assertIn("sans connexion", text)

    def test_forged_or_missing_identity_never_yields_a_link(self):
        for tok in (jwt("autre-secret", "id-alice", "alice@example.org"),
                    jwt(self.secret, "id-alice", "alice@example.org", alg="none"),
                    jwt(self.secret, "id-alice", "alice@example.org", exp=time.time() - 3600)):
            code, _, c = self.link(None, token=tok)
            self.assertEqual(code, 403)
            self.assertIsNone(c)
        code, _, c = self.link(None)
        self.assertEqual(code, 403)

    def test_plain_user_headers_are_ignored(self):
        """Un en-tête libre (X-OpenWebUI-User-Id/Email, mode « legacy ») n'est jamais une identité."""
        import urllib.request
        import urllib.error
        req = urllib.request.Request(self.url + "/v1/chat/completions",
                                     json.dumps({"model": "fygo-rag", "messages": [{"role": "user", "content": "/portail"}]}).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.adapter.key}",
                                      "X-OpenWebUI-User-Id": "id-alice", "X-OpenWebUI-User-Email": "alice@example.org"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=20)
        self.assertEqual(e.exception.code, 403)

    def test_bridge_events_never_contain_the_email_nor_the_code(self):
        _, text, c = self.link("bob")
        rows = [r["data"] for r in self.sys.store.rows("SELECT data FROM events WHERE kind IN ('pont_portail','ui_code','ui_login')")]
        self.assertTrue(rows)
        blob = " ".join(rows)
        self.assertNotIn("bob@example.org", blob)
        self.assertNotIn(c, blob)


class TestPortalRights(BridgeCase):
    def session(self, who):
        _, _, c = self.link(who)
        return self.web.redeem(c)[1]

    def test_bases_of_bridged_user(self):
        s = self.session("bob")
        self.assertEqual(bases_of(self.sys.cfg, s), {"beta"})
        check_base(self.sys.cfg, s, "beta")
        with self.assertRaises(AuthError) as e:
            check_base(self.sys.cfg, s, "alpha")
        self.assertEqual(e.exception.code, 403)
        self.assertIsNone(bases_of(self.sys.cfg, self.session("alice")))          # propriétaire : toutes

    def test_cli_session_keeps_previous_behaviour(self):
        code = self.web.new_code("utilisateur", "poste-du-salon")
        _, s = self.web.redeem(code)
        self.assertIsNone(bridged(s))
        self.assertIsNone(bases_of(self.sys.cfg, s))

    def test_missions_visible_per_account(self):
        def start(tag):
            cur = self.sys.store.execute("INSERT INTO missions(ts, goal, status) VALUES(?,?,?)", (time.time(), "m", "done"))
            self.sys.store.event("mission_start", {"lance_par": tag}, cur.lastrowid)
            return cur.lastrowid
        mine, other, web_other = start("chat:id-bob"), start("chat:id-carol"), start("web:poste")
        s = self.session("bob")
        ids = wm.visible_ids(self.sys, s)
        self.assertIn(mine, ids)
        self.assertNotIn(other, ids)
        self.assertNotIn(web_other, ids)

    def test_permission_change_applies_to_next_request(self):
        """Changement de droits à chaud : la configuration est relue à chaque requête."""
        s = self.session("bob")
        self.sys.cfg.raw["knowledge"]["access"]["chat-lecteur"] = []
        with self.assertRaises(AuthError):
            check_base(self.sys.cfg, s, "beta")
        self.sys.cfg.raw["chat"]["users"].pop("bob@example.org")              # compte retiré : plus d'accès au chat
        self.assertEqual(self.as_("bob", "fygo-rag", ("user", "/portail"))[0], 403)


from tests.test_webauth import WebBase  # noqa: E402


class TestPortalHttpPerAccount(WebBase):
    """Routes d'import du portail, par HTTP, pour une session ouverte par le pont (étiquette posée par l'adaptateur)."""
    ui = {"auth": "session", "actions": True}

    def setUp(self):
        super().setUp()
        self.sys.cfg.raw.setdefault("knowledge", {})["access"] = {"chat-lecteur": ["mienne"]}
        self.sys.cfg.raw.setdefault("chat", {})["identity"] = "jwt"                 # V0.24 : le pont n'a d'effet qu'avec l'identité
        self.sys.cfg.raw.setdefault("guardian", {}).setdefault("roles", {})["chat-lecteur"] = ["kb"]
        self.sys.knowledge.create("mienne", "base du compte")
        self.sys.knowledge.create("autre", "base d'un autre compte")

    def login(self, label):
        code = self.auth.new_code("utilisateur", label)
        st, out, h = self.req("POST", "/api/session", {"code": code})
        cookie = h["Set-Cookie"].split(";")[0]
        info = self.req("GET", "/api/session", headers={"Cookie": cookie})[1]
        return {"Cookie": cookie, "X-FYGO-CSRF": info["csrf"], "Origin": f"http://127.0.0.1:{self.port}"}

    def test_bridged_user_sees_and_feeds_only_its_bases(self):
        h = self.login("compte:id-bob@chat-lecteur")
        st, out, _ = self.req("GET", "/api/import/bases", headers=h)
        self.assertEqual(st, 200)
        self.assertEqual({b["name"] for b in out}, {"mienne"})
        self.assertEqual(self.req("GET", "/api/import/documents?base=autre", headers=h)[0], 403)
        self.assertEqual(self.req("GET", "/api/import/registre?base=autre", headers=h)[0], 403)
        self.assertEqual(self.req("GET", "/api/import/documents?base=mienne", headers=h)[0], 200)
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        c.request("POST", "/api/import/depot?base=autre&nom=x.txt", body=b"texte",
                  headers={"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/octet-stream", **h})
        self.assertEqual(c.getresponse().status, 403)
        c.close()

    def test_cli_user_session_unchanged(self):
        h = self.login("poste")
        st, out, _ = self.req("GET", "/api/import/bases", headers=h)
        self.assertEqual({b["name"] for b in out} >= {"mienne", "autre"}, True)


class TestV024Revocation(BridgeCase):
    """V0.24 : révocation à chaud des sessions du pont, journal sans courriel."""

    def test_revoke_account_kills_only_that_account(self):
        tb, sb = self.web.redeem(self.link("bob")[2])
        ta, sa = self.web.redeem(self.link("alice")[2])
        hdr = lambda t: {"Cookie": f"{self.web.cookie_name}={t}"}
        self.assertIsNotNone(self.web.session(hdr(tb)))
        self.assertEqual(self.web.revoke_account("id-bob"), 1)
        self.assertIsNone(self.web.session(hdr(tb)))
        self.assertIsNotNone(self.web.session(hdr(ta)))
        self.assertEqual(self.web.revoke_account("id-%"), 0)                # aucun joker SQL

    def test_account_removed_from_chat_revokes_its_portal_sessions(self):
        tb, _ = self.web.redeem(self.link("bob")[2])
        self.sys.cfg.raw["chat"]["users"].pop("bob@example.org")
        self.assertEqual(self.as_("bob", "fygo-rag", ("user", "bonjour"))[0], 403)
        self.assertIsNone(self.web.session({"Cookie": f"{self.web.cookie_name}={tb}"}))
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='chat_identity_refused' ORDER BY id DESC LIMIT 1")[0]["data"]
        self.assertIn("id-bob", ev)
        self.assertNotIn("bob@example.org", ev)

    def test_forged_token_revokes_nothing(self):
        tb, _ = self.web.redeem(self.link("bob")[2])
        self.assertEqual(self.as_("bob", "fygo-rag", ("user", "bonjour"), token=jwt("autre-secret", "id-bob", "bob@example.org"))[0], 403)
        self.assertIsNotNone(self.web.session({"Cookie": f"{self.web.cookie_name}={tb}"}))

    def test_bridged_session_dies_when_identity_or_role_disabled(self):
        tb, _ = self.web.redeem(self.link("bob")[2])
        h = {"Cookie": f"{self.web.cookie_name}={tb}"}
        self.sys.cfg.raw["knowledge"]["access"].pop("chat-lecteur")              # rôle retiré de [knowledge.access]
        self.assertIsNone(self.web.session(h))
        self.sys.cfg.raw["knowledge"]["access"]["chat-lecteur"] = ["beta"]
        self.assertIsNotNone(self.web.session(h))
        self.sys.cfg.raw["chat"]["identity"] = "off"                              # retour arrière : plus aucune session du pont
        self.assertIsNone(self.web.session(h))
        code = self.web.new_code("utilisateur", "poste")                          # sessions de la ligne de commande : inchangées
        t, _ = self.web.redeem(code)
        self.assertIsNotNone(self.web.session({"Cookie": f"{self.web.cookie_name}={t}"}))

    def test_forbidden_base_model_refused_before_special_paths(self):
        code, text = self.as_("bob", "fygo-rag:alpha", ("user", "/portail"))
        self.assertEqual(code, 403, text)
        self.assertNotIn("connexion#code", text)

    def test_bridge_label_cannot_be_injected_by_sub(self):
        from chat.bridge import label_of
        self.assertEqual(label_of("id@chat;x", "chat-lecteur"), "compte:idchatx@chat-lecteur")


class TestV024Supervision(TestPortalHttpPerAccount):
    def test_user_cannot_read_global_views(self):
        h = self.login("compte:id-bob@chat-lecteur")
        for path in ("/api/dashboard", "/api/surveillance", "/api/report", "/api/events", "/api/missions", "/api/status",
                     "/api/bench", "/api/evals", "/api/experiments", "/api/observatoire/etat", "/api/intel/fiches"):
            self.assertEqual(self.req("GET", path, headers=h)[0], 403, path)
        self.assertEqual(self.req("GET", "/api/missions/liste", headers=h)[0], 200)

    def test_owner_cli_session_reads_global_views(self):
        code = self.auth.new_code("proprietaire", "poste")
        st, out, hh = self.req("POST", "/api/session", {"code": code})
        h = {"Cookie": hh["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.req("GET", "/api/status", headers=h)[0], 200)
        self.assertEqual(self.req("GET", "/api/report", headers=h)[0], 200)
