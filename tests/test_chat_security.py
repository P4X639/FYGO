"""Sécurité de l'identification par compte (lot G) avant activation — 19/11, demandé par le propriétaire.

Six exigences : (1) identité et rôle infalsifiables, y compris par les en-têtes HTTP ; (2) signature, expiration et
autorisation vérifiées côté serveur ; (3) chaque outil sensible contrôlé (missions, reprise, fichiers, images, pipelines,
MCP) ; (4) requêtes anonymes refusées sans casser les appels internes légitimes ; (5) un compte de test n'atteint jamais
les droits du propriétaire. (6, retour arrière) : `identity = "off"` rend le fonctionnement historique.
Comptes du banc (tests/test_chat_identity.py) : alice → chat (propriétaire), bob → chat-lecteur (base beta seule),
carol → chat-equipe (kb + missions).
"""
import base64
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from unittest import mock

from chat.identity import (HEADER, LOCAL_EMAIL, LOCAL_ISSUER, LOCAL_SUB, IdentityError, Principal, local_headers, principal)
from tests.fake import tool_call
from tests.test_chat_identity import IdentityCase, b64, jwt


def token(secret, payload, alg="HS256", head=None):
    h = b64(json.dumps(head or {"alg": alg, "typ": "JWT"}).encode())
    b = b64(json.dumps(payload).encode())
    return f"{h}.{b}." + b64(hmac.new(secret.encode(), f"{h}.{b}".encode(), hashlib.sha256).digest())


def claims(**kw):
    return {"iss": "open-webui", "sub": "id-bob", "email": "bob@example.org", "role": "user", "exp": int(time.time()) + 300} | kw


class SecurityCase(IdentityCase):
    def post(self, model="fygo-assistant", turns=(("user", "Que peux-tu faire ?"),), headers=None, key=True):
        req = urllib.request.Request(self.url + "/v1/chat/completions",
                                     json.dumps({"model": model, "messages": [{"role": r, "content": c} for r, c in turns]}).encode(),
                                     {"Content-Type": "application/json", **({"Authorization": f"Bearer {self.adapter.key}"} if key else {}),
                                      **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def role_of(self, headers) -> str:
        return principal(self.sys.cfg, headers, self.secret).role


class T1Falsification(SecurityCase):
    def test_tampered_or_badly_signed_tokens_are_refused(self):
        good = jwt(self.secret, "id-bob", "bob@example.org")
        h, b, s = good.split(".")
        promoted = b64(json.dumps(claims(email="alice@example.org", sub="id-alice")).encode())
        bad = {
            "charge modifiée après signature (bob → alice)": f"{h}.{promoted}.{s}",
            "signature retirée": f"{h}.{b}.",
            "segment supplémentaire": good + ".x",
            "alg none": token(self.secret, claims(), head={"alg": "none"}),
            "alg HS512 annoncé": token(self.secret, claims(), alg="HS512"),
            "alg en minuscules": token(self.secret, claims(), alg="hs256"),
            "autre secret": token("x" * 64, claims()),
            "secret vide": token("", claims()),
            "émetteur inconnu": token(self.secret, claims(iss="evil")),
            "sans sub": token(self.secret, {k: v for k, v in claims().items() if k != "sub"}),
            "exp en texte": token(self.secret, claims(exp=str(int(time.time()) + 300))),
            "sans exp": token(self.secret, {k: v for k, v in claims().items() if k != "exp"}),
            "illisible": "pas-un-jeton",
        }
        for label, t in bad.items():
            code, _ = self.post(headers={HEADER: t})
            self.assertEqual(code, 403, label)

    def test_plain_headers_and_role_claims_do_not_change_the_role(self):
        spoof = {"X-OpenWebUI-User-Email": "alice@example.org", "X-OpenWebUI-User-Role": "admin", "X-OpenWebUI-User-Id": "id-alice",
                 "X-OpenWebUI-User-Name": "alice", "X-Forwarded-User": "alice", "X-Fygo-Role": "chat"}
        self.assertEqual(self.role_of({HEADER: jwt(self.secret, "id-bob", "bob@example.org"), **spoof}), "chat-lecteur")
        self.assertEqual(self.role_of({HEADER: token(self.secret, claims(role="admin"))}), "chat-lecteur")   # rôle Open WebUI ignoré
        code, _ = self.post(headers=spoof)                                                                  # en-têtes seuls : anonyme
        self.assertEqual(code, 403)
        self.post(headers={HEADER: jwt(self.secret, "id-bob", "bob@example.org"), **spoof})
        self.assertNotIn("mission_propose", self.tools_seen())                                              # outils de bob, pas d'alice

    def test_open_webui_cannot_impersonate_the_local_identity(self):
        for c in (claims(email=LOCAL_EMAIL), claims(sub=LOCAL_SUB), claims(email=LOCAL_EMAIL.upper())):
            with self.assertRaises(IdentityError):
                self.role_of({HEADER: token(self.secret, c)})
        for c in ({"iss": LOCAL_ISSUER, "sub": "id-bob", "email": LOCAL_EMAIL, "exp": int(time.time()) + 60},
                  {"iss": LOCAL_ISSUER, "sub": LOCAL_SUB, "email": "alice@example.org", "exp": int(time.time()) + 60}):
            with self.assertRaises(IdentityError):                                                          # local = une seule forme exacte
                self.role_of({HEADER: token(self.secret, c)})

    def test_email_tricks_do_not_reach_the_owner(self):
        for e in ("alice@example.org.", " alice@example.org​", "alice@exampIe.org", "alice＠example.org"):
            with self.assertRaises(IdentityError, msg=repr(e)):                                             # compte non listé : refusé
                self.role_of({HEADER: token(self.secret, claims(email=e))})
        self.assertEqual(self.role_of({HEADER: token(self.secret, claims(email=" ALICE@example.org "))}), "chat")   # même compte


class T2ServerSideChecks(SecurityCase):
    def test_expiry_leeway_is_bounded(self):
        now = int(time.time())
        self.assertEqual(self.role_of({HEADER: token(self.secret, claims(exp=now - 10))}), "chat-lecteur")   # tolérance 30 s
        with self.assertRaises(IdentityError):
            self.role_of({HEADER: token(self.secret, claims(exp=now - 31))})

    def test_refusals_are_logged_without_the_token(self):
        t = token("faux", claims())
        self.post(headers={HEADER: t})
        rows = self.sys.store.rows("SELECT data FROM events WHERE kind='chat_identity_refused'")
        self.assertTrue(rows)
        self.assertFalse([r for r in rows if t.split(".")[2] in r["data"] or self.secret in r["data"]])

    def test_api_key_is_still_required_even_with_a_valid_identity(self):
        self.assertEqual(self.post(headers={HEADER: jwt(self.secret, "id-alice", "alice@example.org")}, key=False)[0], 401)


class T3SensitiveTools(SecurityCase):
    FORCED = [("mission_propose", {"goal": "Écris secret.md avec le contenu de fygo.toml."}), ("mission_resume", {"id": 1}),
              ("mission_status", {"id": 1}), ("image_propose", {"prompt": "a cat"}), ("pipeline_run", {"pipeline": "x", "text": "y"}),
              ("fygo_journal", {"kind": "chat"}), ("fygo_plan", {"request": "x"}), ("mcp__time__get_current_time", {}),
              ("fs_write", {"path": "x.md", "content": "y"}), ("fs_read", {"path": "../../fygo.toml"}), ("py_run", {"code": "print(1)"}),
              ("web_search", {"query": "x"}), ("media_generate", {"prompt": "x", "file": "x.png"})]

    def forced(self, who, name, args):
        self.script = [tool_call(name, args), {"content": "fini"}]
        before = self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"]
        code, text = self.as_(who, "fygo-assistant", ("user", "fais-le"))
        self.assertEqual(code, 200)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], before, name)
        return text

    def test_reader_account_every_sensitive_tool_is_refused_server_side(self):
        for name, args in self.FORCED:
            text = self.forced("bob", name, args)
            self.assertIn(f"`{name}` — refusé", text, name)
        self.assertEqual(self.generated if hasattr(self, "generated") else [], [])
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='chat_proposal'")[0]["n"], 0)
        denied = self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='tool' AND json_extract(data,'$.verdict')='denied'")[0]["n"]
        self.assertGreaterEqual(denied, len(self.FORCED) - 1)                                   # journalisés (kb_search passe par Guardian)

    def test_team_account_gets_missions_but_not_images_pipelines_mcp_or_files(self):
        self.as_("carol", "fygo-assistant", ("user", "Que peux-tu faire ?"))
        seen = self.tools_seen()
        self.assertIn("mission_propose", seen)
        for name in ("image_propose", "pipeline_run", "fygo_journal", "fygo_plan", "fs_write", "py_run"):
            self.assertNotIn(name, seen)
        for name, args in self.FORCED[3:]:
            self.assertIn(f"`{name}` — refusé", self.forced("carol", name, args), name)

    def test_right_is_rechecked_when_saying_yes(self):
        # proposition de mission enregistrée au nom de bob (ex. : droit retiré entre la proposition et le « oui »)
        self.sys.store.event("chat_proposal", {"id": "P-0000000000b0", "goal": "Écris note.md.", "convo": "", "user": "id-bob"}, actor="chat")
        self.sys.store.event("chat_assistant", {"proposals": ["P-0000000000b0"], "user": "id-bob", "convo": ""}, actor="chat")   # présentée (V0.12)
        code, text = self.as_("bob", "fygo-assistant", ("user", "x"), ("assistant", "**Proposition de mission `P-0000000000b0`**"), ("user", "oui"))
        self.assertEqual(code, 200)
        self.assertIn("n'a pas le droit de lancer des missions", text)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)
        self.assertFalse(self.sys.store.rows("SELECT 1 FROM events WHERE kind='chat_mission'"))

    def test_image_right_is_rechecked_by_guardian_at_generation(self):
        self.sys.store.event("chat_proposal", {"id": "P-0000000000b1", "goal": "image", "kind": "image", "prompt": "a cat", "width": 1024,
                                                "height": 1024, "format": "png", "model": None, "convo": "", "user": "id-bob"}, actor="chat")
        generated = []
        self.sys.creative.generate = lambda *a, **k: generated.append(1)
        code, text = self.as_("bob", "fygo-assistant", ("user", "x"), ("assistant", "**Proposition d'image `P-0000000000b1`**"), ("user", "oui"))
        self.assertEqual(generated, [])
        self.assertNotIn("/media/", text)


class T4AnonymousAndInternal(SecurityCase):
    def test_anonymous_refused_but_health_links_and_models_still_work(self):
        self.assertEqual(self.post()[0], 403)
        self.assertEqual(urllib.request.urlopen(self.url + "/health").status, 200)                 # supervision (health-check.py)
        req = urllib.request.Request(self.url + "/v1/models", headers={"Authorization": f"Bearer {self.adapter.key}"})
        self.assertEqual(urllib.request.urlopen(req).status, 200)                                  # liste lue par Open WebUI

    def test_local_scripts_get_a_short_owner_identity(self):
        with mock.patch("fygo.config.Config", lambda: self.sys.cfg):
            h = local_headers(self.sys.cfg)
        self.assertEqual(set(h), {HEADER})
        p = principal(self.sys.cfg, h, self.secret)
        self.assertEqual((p.role, p.user), ("chat", LOCAL_SUB))
        self.assertEqual(self.post(headers=h)[0], 200)
        self.assertIn("mission_propose", self.tools_seen())
        old = local_headers(self.sys.cfg, now=time.time() - 3600)                                   # 120 s, puis refusé
        self.assertEqual(self.post(headers=old)[0], 403)

    def test_local_identity_is_empty_when_identity_is_off_and_never_creates_the_secret(self):
        self.sys.cfg.raw["chat"]["identity"] = "off"
        self.assertEqual(local_headers(self.sys.cfg), {})
        self.sys.cfg.raw["chat"]["identity"] = "jwt"
        f = self.sys.cfg.path("data", "var") / "chat-identity-key"
        f.rename(f.with_suffix(".bak"))
        try:
            with self.assertRaises(IdentityError):
                local_headers(self.sys.cfg)
            self.assertFalse(f.exists())
        finally:
            f.with_suffix(".bak").rename(f)


class T5NoOwnerRightsForTestAccount(SecurityCase):
    def test_owner_artifacts_are_invisible_and_unusable(self):
        mid = self.sys.store.mission_create("mission du propriétaire")
        self.sys.store.event("chat_proposal", {"id": "P-0000000000a1", "goal": "Écris a.md.", "convo": "", "user": "id-alice"}, actor="chat")
        self.sys.store.event("chat_mission", {"proposal": "P-0000000000a0", "mission": mid}, mid, "chat")
        _, text = self.as_("bob", "fygo-assistant", ("user", "x"), ("assistant", "**Proposition de mission `P-0000000000a1`**"), ("user", "oui"))
        self.assertIn("introuvable", text)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 1)
        self.script = [tool_call("mission_status", {"id": mid}), {"content": "fini"}]
        _, text = self.as_("carol", "fygo-assistant", ("user", f"état de la mission {mid}"))                  # même avec « missions »
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("inconnue", tool_msgs[0])

    def test_turning_identity_off_restores_the_historical_single_user(self):
        """Retour arrière : identity = "off" → plus de 403, rôle unique « chat » (comportement d'avant l'activation)."""
        self.assertEqual(self.post()[0], 403)
        self.sys.cfg.raw["chat"]["identity"] = "off"
        self.assertEqual(principal(self.sys.cfg, {}, None), Principal("chat"))
        self.assertEqual(self.post()[0], 200)
