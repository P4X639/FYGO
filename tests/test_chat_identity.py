"""Lot G (V0.8, préparé) : plusieurs comptes dans FYGO Chat — identité signée, bases, outils, propositions, images, missions.

Deux comptes : alice → rôle « chat » (propriétaire : toutes les bases, médias, missions) ; bob → rôle « chat-lecteur »
(base beta seulement, aucun outil d'action). Chaque test cherche une fuite précise de l'un vers l'autre.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.request

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat.adapter import Adapter, make_server
from chat.identity import IdentityError, check_role, verify
from tests.fake import tool_call
from tests.test_chat_assistant import AssistantCase


def b64(d: bytes) -> str:
    return base64.urlsafe_b64encode(d).rstrip(b"=").decode()


def jwt(secret: str, sub: str, email: str, exp: float | None = None, alg: str = "HS256", iss: str = "open-webui") -> str:
    head = b64(json.dumps({"alg": alg, "typ": "JWT"}).encode())
    body = b64(json.dumps({"sub": sub, "email": email, "name": sub, "role": "user", "iss": iss,
                           "iat": int(time.time()), "exp": int(exp if exp is not None else time.time() + 300)}).encode())
    sig = b64(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


class IdentityCase(AssistantCase):
    def setUp(self):
        super().setUp()
        cfg = self.sys.cfg.raw
        cfg.setdefault("chat", {}).update({"identity": "jwt", "users": {"alice@example.org": "chat", "bob@example.org": "chat-lecteur",
                                                                         "carol@example.org": "chat-equipe"}})
        cfg["guardian"]["roles"].update({"chat": ["kb", "mcp", "media"], "chat-lecteur": ["kb"], "chat-equipe": ["kb", "missions"]})
        cfg.setdefault("knowledge", {})["access"] = {"chat-lecteur": ["beta"], "chat-equipe": ["beta"]}
        self.srv.shutdown()
        self.srv.server_close()
        self.adapter = Adapter(self.sys, "http://127.0.0.1:1")              # relit la configuration d'identité
        self.srv = make_server(self.adapter, "127.0.0.1", 0)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.adapter.public = self.url
        import threading
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.secret = self.adapter.identity_secret
        self.sys.creative.enabled = lambda: True
        self.sys.creative.models = lambda: {"z": {"name": "z", "tasks": ["txt2img"], "ready": True, "license": "Apache-2.0", "memory_gb": 1}}
        self.sys.creative.admission = lambda *a, **k: {"ok": True, "reasons": [], "model": "z"}

    def as_(self, who: str | None, model: str, *turns, token: str | None = None):
        msgs = [{"role": r, "content": c} for r, c in turns]
        req = urllib.request.Request(self.url + "/v1/chat/completions", json.dumps({"model": model, "messages": msgs}).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.adapter.key}"})
        if token or who:
            req.add_header("X-OpenWebUI-User-Jwt", token or jwt(self.secret, f"id-{who}", f"{who}@example.org"))
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def tools_seen(self) -> set:
        last = [r for r in self.fake.requests if "FYGO Assistant" in r["messages"][0]["content"]][-1]
        return {t["function"]["name"] for t in last.get("tools") or []}


class TestIdentityIsRequiredAndVerified(IdentityCase):
    def test_missing_forged_expired_or_unsigned_identity_is_refused(self):
        self.assertEqual(self.as_(None, "fygo-rag", ("user", "Quel est le port ?"))[0], 403)
        self.assertEqual(self.as_(None, "fygo-rag", ("user", "x"), token=jwt("autre-secret", "id-alice", "alice@example.org"))[0], 403)
        self.assertEqual(self.as_(None, "fygo-rag", ("user", "x"), token=jwt(self.secret, "id-alice", "alice@example.org", exp=time.time() - 3600))[0], 403)
        self.assertEqual(self.as_(None, "fygo-rag", ("user", "x"), token=jwt(self.secret, "id-alice", "alice@example.org", alg="none"))[0], 403)
        self.assertEqual(self.as_(None, "fygo-rag", ("user", "x"), token=jwt(self.secret, "id-x", "inconnu@example.org"))[0], 403)
        self.assertEqual(self.as_("alice", "fygo-rag", ("user", "Quel est le port ?"))[0], 200)

    def test_secret_file_is_private(self):
        p = self.sys.cfg.path("data", "var") / "chat-identity-key"
        self.assertEqual(oct(p.stat().st_mode & 0o777), "0o600")

    def test_dangerous_role_mappings_are_refused(self):
        cfg = self.sys.cfg
        cfg.raw["guardian"]["roles"]["chat-dev"] = ["kb", "exec"]
        cfg.raw["guardian"]["roles"]["chat-ouvert"] = ["kb"]
        for role in ("developer", "chat-dev", "chat-ouvert", "chat-inexistant"):
            with self.assertRaises(IdentityError, msg=role):
                check_role(cfg, role)
        cfg.raw["chat"]["users"]["dave@example.org"] = "developer"
        self.assertEqual(self.as_("dave", "fygo-rag", ("user", "x"))[0], 403)

    def test_verify_checks_the_issuer(self):
        with self.assertRaises(IdentityError):
            verify(jwt(self.secret, "id-alice", "alice@example.org", iss="autre"), self.secret)


class TestNoLeakBetweenAccounts(IdentityCase):
    def test_bases_are_per_account(self):
        self.fake.responder = lambda p: {"content": "Réponse [1]."}
        self.assertEqual(self.as_("bob", "fygo-rag:alpha", ("user", "Quel est le port ?"))[0], 403)
        self.assertEqual(self.as_("bob", "fygo-rag", ("user", "@alpha Quel est le port ?"))[0], 403)
        code, text = self.as_("bob", "fygo-rag", ("user", "Quel est le port par défaut du serveur ?"))
        self.assertEqual(code, 200)
        self.assertNotIn("alpha", text)                                            # ni source, ni nom de base
        code, text = self.as_("bob", "fygo-rag", ("user", "Quels documents sont disponibles ?"))
        self.assertIn("beta", text)
        self.assertNotIn("a.md", text)
        code, text = self.as_("alice", "fygo-rag", ("user", "@alpha Quel est le port par défaut du serveur ?"))
        self.assertIn("a.md", text)

    def test_excerpt_links_are_bound_to_the_account_role(self):
        self.fake.responder = lambda p: {"content": "Réponse [1]."}
        _, text = self.as_("bob", "fygo-rag", ("user", "typographie française"))
        link = re.search(r"\((http://[^)]+/extrait/\d+\?s=[0-9a-f]+&r=chat-lecteur)\)", text).group(1)
        self.assertEqual(urllib.request.urlopen(link).status, 200)
        alpha = self.sys.store.rows("SELECT id FROM kb_chunks WHERE kb='alpha' LIMIT 1")[0]["id"]
        forged = f"{self.url}/extrait/{alpha}?s={self.adapter.sign(alpha, 'chat-lecteur')}&r=chat-lecteur"   # même signée : base interdite
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(forged)
        with self.assertRaises(urllib.error.HTTPError):                          # rôle changé dans le lien : signature fausse
            urllib.request.urlopen(link.replace("r=chat-lecteur", "r=chat"))

    def test_tools_are_per_account_and_unoffered_tools_never_run(self):
        self.as_("bob", "fygo-assistant", ("user", "Que peux-tu faire ?"))
        seen = self.tools_seen()
        self.assertIn("kb_search", seen)
        for t in ("fygo_journal", "pipeline_run", "mission_propose", "mission_status", "image_propose", "fygo_plan"):   # fygo_plan : 19/11
            self.assertNotIn(t, seen)
        self.script = [tool_call("fygo_journal", {"kind": "chat"}), {"content": "fini"}]
        _, text = self.as_("bob", "fygo-assistant", ("user", "Montre le journal"))
        self.assertIn("`fygo_journal` — refusé", text)
        self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}), {"content": "fini"}]
        _, text = self.as_("bob", "fygo-assistant", ("user", "Cherche le port dans alpha"))
        self.assertIn("`kb_search` — refusé", text)
        self.as_("alice", "fygo-assistant", ("user", "Que peux-tu faire ?"))
        self.assertTrue({"fygo_journal", "mission_propose", "image_propose", "fygo_plan"} <= self.tools_seen())

    def test_a_proposal_can_only_be_confirmed_by_its_author(self):
        self.script = [tool_call("image_propose", {"prompt": "a red fox"}), {"content": "Confirmez-vous ?"}]
        _, first = self.as_("alice", "fygo-assistant", ("user", "Une image de renard"))
        self.assertIn("Proposition d'image", first)
        generated = []
        self.sys.guardian.call = lambda *a, **k: generated.append(a) or "{}"
        _, text = self.as_("bob", "fygo-assistant", ("user", "Une image de renard"), ("assistant", first), ("user", "oui"))
        self.assertIn("introuvable : rien n'a été lancé", text)
        self.assertEqual(generated, [])

    def test_image_history_is_per_account(self):
        st = self.sys.store
        st.event("chat_proposal", {"id": "P-aaaaaaaaaaaa", "kind": "image", "goal": "x", "user": "id-alice"}, actor="chat")
        st.event("media_generated", {"file": "P-aaaaaaaaaaaa.png", "model": "z", "prompt": "le renard d'alice", "width": 1024, "height": 1024}, None, "chat")
        a = self.adapter.assistant
        from chat.identity import Principal
        self.adapter._who.p = Principal("chat", "id-alice", "alice@example.org")
        self.assertEqual([h["description"] for h in a.history()], ["le renard d'alice"])
        self.adapter._who.p = Principal("chat", "id-zoe", "zoe@example.org")                  # même rôle, autre compte
        self.assertEqual(a.history(), [])
        self.adapter._who.p = None

    def test_mission_of_another_account_is_unknown(self):
        st = self.sys.store
        mid = st.mission_create("mission d'alice, assez longue")
        st.event("chat_proposal", {"id": "P-bbbbbbbbbbbb", "goal": "x", "user": "id-alice"}, actor="chat")
        st.event("chat_mission", {"proposal": "P-bbbbbbbbbbbb"}, mid, "chat")
        from chat.identity import Principal
        a = self.adapter.assistant
        self.adapter._who.p = Principal("chat-equipe", "id-carol", "carol@example.org")
        self.assertIn("erreur", a.status(mid))
        self.adapter._who.p = Principal("chat", "id-alice", "alice@example.org")
        self.assertEqual(a.status(mid)["id"], mid)
        self.adapter._who.p = None

    def test_journal_records_the_account_id_not_the_email(self):
        self.fake.responder = lambda p: {"content": "Réponse [1]."}
        self.as_("bob", "fygo-rag", ("user", "typographie"))
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='chat_rag' ORDER BY id DESC LIMIT 1")[0]["data"]
        self.assertIn('"user": "id-bob"', ev)
        self.assertNotIn("bob@example.org", ev)
