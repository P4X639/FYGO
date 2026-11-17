"""Tests de l'adaptateur de chat (chat/adapter.py) : droits, cloisonnement, renvois, liens d'extraits."""
import json
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

from chat.adapter import Adapter, Normalizer, make_server

from tests.test_core import Base


class AdapterCase(Base):
    responder = staticmethod(lambda p: {"content": "Le port est 8080 【1†L1-L2】 et autre chose [9]."})

    def setUp(self):
        super().setUp()
        kb = self.sys.knowledge
        kb.create("alpha")
        kb.create("beta")
        for name, base, text in (("a.md", "alpha", "# A\n\nLe port par défaut du serveur est 8080, sauf configuration contraire."),
                                 ("b.md", "beta", "# B\n\nLa base beta parle uniquement de typographie française et d'espaces.")):
            p = Path(self.tmp.name) / name
            p.write_text(text)
            kb.add(base, p, license="MIT", url="https://example.org/" + name)
        self.adapter = Adapter(self.sys, "http://127.0.0.1:1")
        self.srv = make_server(self.adapter, "127.0.0.1", 0)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.adapter.public = self.url
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def call(self, path: str, body=None, key: str | None = "ok"):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        if key:
            req.add_header("Authorization", f"Bearer {self.adapter.key if key == 'ok' else key}")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def ask(self, model: str, question: str, **kw):
        code, out = self.call("/v1/chat/completions", {"model": model, "messages": [{"role": "user", "content": question}], **kw})
        return code, out


class TestChatAdapter(AdapterCase):
    def test_key_is_required_and_is_not_the_router_key(self):
        self.assertEqual(self.call("/v1/models", key=None)[0], 401)
        self.assertEqual(self.call("/v1/models", key="fausse")[0], 401)
        self.assertEqual(self.ask("fygo-rag", "x", )[0], 200)
        self.assertEqual(self.call("/v1/chat/completions", {"model": "fygo-rag", "messages": []}, key=None)[0], 401)
        self.assertNotEqual(self.adapter.key, self.sys.cfg.endpoint("local")[1])
        self.assertEqual(oct((self.sys.cfg.path("data", "var") / "chat-adapter-key").stat().st_mode & 0o777), "0o600")

    def test_models_list_allowed_bases_only(self):
        ids = [m["id"] for m in json.loads(self.call("/v1/models")[1])["data"]]
        self.assertEqual(ids[:3], ["fygo-rag", "fygo-rag:alpha", "fygo-rag:beta"])
        self.sys.cfg.raw.setdefault("knowledge", {})["access"] = {"chat": ["beta"]}
        ids = [m["id"] for m in json.loads(self.call("/v1/models")[1])["data"]]
        self.assertIn("fygo-rag:beta", ids)
        self.assertNotIn("fygo-rag:alpha", ids)
        self.assertEqual(self.ask("fygo-rag:alpha", "Quel est le port ?")[0], 403)
        self.assertEqual(self.ask("fygo-rag", "@alpha Quel est le port ?")[0], 403)
        self.assertEqual(self.ask("fygo-rag:inconnue", "Quel est le port ?")[0], 403)

    def test_answer_carries_verifiable_sources_and_flags_invented_refs(self):
        code, out = self.ask("fygo-rag:alpha", "Quel est le port par défaut du serveur ?")
        self.assertEqual(code, 200)
        d = json.loads(out)
        msg = d["choices"][0]["message"]
        self.assertIn("Le port est 8080 [1]", msg["content"])                  # renvoi 【1…】 réécrit
        self.assertIn("**Sources** citées — 1 extrait cité sur 1 fourni au modèle — base interrogée : alpha", msg["content"])
        self.assertIn("sans extrait correspondant : n° 9", msg["content"])       # renvoi inventé signalé, jamais lié
        self.assertEqual(len(msg["annotations"]), 1)
        link = re.search(r"\((http://[^)]+/extrait/\d+\?s=[0-9a-f]+)\)", msg["content"]).group(1)
        self.assertEqual(link, msg["annotations"][0]["url_citation"]["url"])
        code, page = self.call(link.removeprefix(self.url), key=None)
        self.assertEqual(code, 200)
        self.assertIn("Le port par défaut du serveur est 8080", page)
        self.assertIn("[alpha · a.md #1/1]", page)
        self.assertEqual(self.call(link.removeprefix(self.url)[:-1] + "0", key=None)[0] if not link.endswith("0") else 404, 404)   # signature fausse
        # le modèle n'a reçu que des extraits de la base choisie
        sent = self.fake.requests[-1]["messages"][-1]["content"]
        self.assertIn("8080", sent)
        self.assertNotIn("typographie", sent)

    def test_excerpt_link_dies_when_the_base_is_no_longer_allowed(self):
        d = json.loads(self.ask("fygo-rag:alpha", "Quel est le port par défaut du serveur ?")[1])
        path = d["choices"][0]["message"]["annotations"][0]["url_citation"]["url"].removeprefix(self.url)
        self.assertEqual(self.call(path, key=None)[0], 200)
        self.sys.cfg.raw.setdefault("knowledge", {})["access"] = {"chat": ["beta"]}
        self.assertEqual(self.call(path, key=None)[0], 404)

    def test_several_bases_and_stream(self):
        code, out = self.ask("fygo-rag", "@alpha @beta Quel est le port par défaut du serveur ?", stream=True)
        self.assertEqual(code, 200)
        text, finishes, notes = "", [], 0
        for line in out.splitlines():
            if line.startswith("data: {"):
                for c in json.loads(line[6:]).get("choices") or []:
                    text += (c.get("delta") or {}).get("content") or ""
                    notes += len((c.get("delta") or {}).get("annotations") or [])
                    finishes.append(c.get("finish_reason"))
        self.assertIn("8080 [1]", text)
        self.assertNotIn("【", text)
        self.assertIn("bases interrogées : alpha, beta", text)
        self.assertEqual((notes, finishes[-1]), (2, "stop"))      # tous les extraits fournis, dans l'ordre
        self.assertTrue(out.rstrip().endswith("data: [DONE]"))
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='chat_rag'")[0]["n"], 1)

    def test_plain_models_go_through_the_gateway(self):
        code, out = self.ask("fygo-auto", "Bonjour")
        self.assertEqual(code, 200)
        self.assertNotIn("Sources", json.loads(out)["choices"][0]["message"]["content"])
        self.assertEqual(self.ask("inexistant", "Bonjour")[0], 404)


class TestChatAdapterRefs(AdapterCase):
    responder = staticmethod(lambda p: {"content": "Le port est 8080 [1, 7]." if "Quel" in p["messages"][-1]["content"] else "Bonjour."})

    def test_grouped_refs_are_understood(self):
        msg = json.loads(self.ask("fygo-rag:alpha", "Quel est le port par défaut du serveur ?")[1])["choices"][0]["message"]
        self.assertEqual(len(msg["annotations"]), 1)
        self.assertIn("sans extrait correspondant : n° 7", msg["content"])

    def test_answer_without_refs_still_shows_what_the_model_received(self):
        msg = json.loads(self.ask("fygo-rag:alpha", "Dis bonjour au serveur sur son port")[1])["choices"][0]["message"]
        self.assertIn("réponse sans renvoi vérifiable", msg["content"])
        self.assertIn("alpha · a.md #1/1", msg["content"])

    def test_python_lists_in_code_are_not_refs(self):
        self.fake.responder = lambda p: {"content": "Exemple :\n```python\n[x for x in v]  # -> [0, 2, 4]\n```\net `[1, 9]` aussi. Voir [1]."}
        msg = json.loads(self.ask("fygo-rag:alpha", "Quel est le port par défaut du serveur ?")[1])["choices"][0]["message"]
        self.assertNotIn("sans extrait correspondant", msg["content"])
        self.assertEqual(msg["content"].count("- n° "), 1)

    def test_abstention_has_no_sources(self):
        self.fake.responder = lambda p: {"content": "Les sources ne permettent pas de répondre."}
        msg = json.loads(self.ask("fygo-rag:alpha", "Quel est le port par défaut du serveur ?")[1])["choices"][0]["message"]
        self.assertNotIn("Sources", msg["content"])
        self.assertNotIn("annotations", msg)


class TestNormalizer(Base):
    def test_split_reference(self):
        n = Normalizer()
        out = "".join(n.feed(p) for p in ["abc 【", "1†L3", "-L5】 d", "ef 【2】"]) + n.flush()
        self.assertEqual(out, "abc [1] def [2]")


class TestChatAdapterModels(AdapterCase):
    def test_rag_model_can_be_chosen(self):
        ids = [m["id"] for m in json.loads(self.call("/v1/models")[1])["data"]]
        self.assertIn("fygo-rag/big", ids)
        self.assertEqual(self.ask("fygo-rag:alpha/big", "Quel est le port par défaut du serveur ?")[0], 200)
        self.assertEqual(self.fake.requests[-1]["model"], "big")
        self.assertEqual(self.ask("fygo-rag", "@small @alpha Quel est le port par défaut du serveur ?")[0], 200)
        self.assertEqual(self.fake.requests[-1]["model"], "small")
        self.assertIn("8080", self.fake.requests[-1]["messages"][-1]["content"])
        self.assertEqual(self.ask("fygo-rag/inexistant", "Quel est le port ?")[0], 404)

    def test_follow_up_keeps_bases_and_model(self):
        code, _ = self.call("/v1/chat/completions", {"model": "fygo-rag", "messages": [
            {"role": "user", "content": "@beta @small Que dit la base sur la typographie ?"},
            {"role": "assistant", "content": "Elle parle d'espaces [1]."},
            {"role": "user", "content": "Et sur le port par défaut ?"}]})
        self.assertEqual(code, 200)
        sent = self.fake.requests[-1]
        self.assertEqual(sent["model"], "small")
        self.assertNotIn("8080", sent["messages"][-1]["content"])          # toujours la seule base beta
        self.assertIn("typographie", sent["messages"][-1]["content"])

    def test_unexposed_models_are_refused(self):
        self.sys.cfg.raw["models"]["remote-x"] = {"endpoint": "distant", "capabilities": ["chat"], "prior": 0.9}
        self.assertEqual(self.ask("remote-x", "Bonjour")[0], 404)
        self.assertEqual(self.ask("fygo-rag/remote-x", "Bonjour")[0], 404)
        self.assertEqual(self.ask("small", "Bonjour")[0], 200)

    def test_footnote_refs_and_empty_answers(self):
        self.fake.responder = lambda p: {"content": "Le port est 8080 [^1]."}
        msg = json.loads(self.ask("fygo-rag:alpha", "Quel est le port par défaut du serveur ?")[1])["choices"][0]["message"]
        self.assertIn("n° 1 —", msg["content"])
        self.assertEqual(self.fake.requests[-1]["max_tokens"], 4096)
        self.fake.responder = lambda p: {"content": ""}
        for stream in (False, True):
            code, out = self.ask("fygo-rag:alpha", "Quel est le port par défaut du serveur ?", stream=stream)
            self.assertIn("aucune réponse", out)


class TestInventoryAndDuplicates(AdapterCase):
    """Défauts constatés par le propriétaire le 17/11 : « Quels documents sont disponibles dans mes bases RAG ? » → abstention
    (ou description du corpus d'un article indexé) ; même document dans plusieurs bases → extraits transmis en double."""

    def test_inventory_question_lists_real_documents_without_model(self):
        before = len(self.fake.requests)
        code, out = self.ask("fygo-rag", "Quels documents sont disponibles dans mes bases RAG ?")
        text = json.loads(out)["choices"][0]["message"]["content"]
        self.assertEqual(code, 200)
        self.assertIn("| **alpha** | 1 | 1 |", text)
        self.assertIn("<summary>alpha — 1 document (", text)
        self.assertIn("`a.md` (1)", text)
        self.assertIn("`b.md`", text)
        self.assertIn("@base", text)                                         # dit comment choisir les bases
        self.assertEqual(len(self.fake.requests), before)                   # aucun appel au modèle : rien d'inventé

    def test_inventory_respects_rights_and_selection(self):
        self.sys.cfg.raw["knowledge"] = {"access": {"chat": ["alpha"]}}
        text = json.loads(self.ask("fygo-rag", "Quelles bases as-tu ?")[1])["choices"][0]["message"]["content"]
        self.assertIn("alpha", text)
        self.assertNotIn("b.md", text)
        self.sys.cfg.raw["knowledge"] = {}
        text = json.loads(self.ask("fygo-rag", "Liste les documents de beta")[1])["choices"][0]["message"]["content"]
        self.assertIn("`b.md`", text)
        self.assertNotIn("`a.md`", text)

    def test_inventory_in_stream(self):
        code, out = self.ask("fygo-rag", "@alpha Que contient ma base ?", stream=True)
        self.assertEqual(code, 200)
        self.assertIn("a.md", out)
        self.assertTrue(out.rstrip().endswith("data: [DONE]"))

    def test_content_question_still_goes_to_rag(self):
        self.fake.responder = lambda p: {"content": "Le port est 8080 [1]."}
        text = json.loads(self.ask("fygo-rag", "Quel est le port par défaut ?")[1])["choices"][0]["message"]["content"]
        self.assertIn("8080 [1]", text)
        self.assertIn("**Sources** citées", text)

    def test_same_document_in_two_bases_is_sent_once(self):
        p = Path(self.tmp.name) / "a.md"
        self.sys.knowledge.add("beta", p, license="MIT", url="https://example.org/a.md")      # copie de a.md dans beta
        ctx = self.adapter.prepare({"model": "fygo-rag", "messages": [{"role": "user", "content": "port par défaut du serveur"}]})
        texts = [h["text"] for h in ctx["hits"]]
        self.assertEqual(len(texts), len(set(texts)))
        self.assertTrue(any("8080" in t for t in texts))


class TestCitationForms(AdapterCase):
    def test_hash_form_is_a_citation(self):
        self.fake.responder = lambda p: {"content": "Le port est **8080** [#1]."}
        text = json.loads(self.ask("fygo-rag", "Quel est le port par défaut ?")[1])["choices"][0]["message"]["content"]
        self.assertIn("**Sources** citées", text)
        self.assertNotIn("sans renvoi vérifiable", text)


class TestFormInstructionsLeaveTheSearch(AdapterCase):
    """Consignes de forme retirées de la seule requête de recherche (banc du 17/11 : chat/eval_form.py)."""

    def test_reference_questions_are_untouched(self):
        from chat.adapter import search_query
        for q in json.loads((Path(__file__).resolve().parent.parent / "evals" / "rag_demo.json").read_text()):
            self.assertEqual(search_query(q["q"]), q["q"])
        for q in ("Compare LoRA et QLoRA.", "Comment citer une source dans un article ?", "Explique la gestion des extraits dans vLLM."):
            self.assertEqual(search_query(q), q)                              # le sujet de la question n'est jamais retiré

    def test_form_instructions_are_removed(self):
        from chat.adapter import search_query
        self.assertEqual(search_query("Quelles sont les caractéristiques des modèles IA présents dans ma base documentaire ? "
                                      "Compare-les et cite précisément les sources utilisées."),
                         "Quelles sont les caractéristiques des modèles IA présents dans ma base documentaire?")
        self.assertEqual(search_query("Que propose LoRA ? Réponds en français, sous forme de tableau, en citant tes sources."), "Que propose LoRA?")

    def test_model_still_gets_the_whole_question(self):
        seen = {}
        orig = self.sys.knowledge.search
        self.sys.knowledge.search = lambda query, *a, **k: seen.setdefault("q", query) and orig(query, *a, **k)
        self.fake.responder = lambda p: {"content": "Le port est 8080 [1]."}
        self.ask("fygo-rag", "Quel est le port par défaut ? Cite précisément les sources utilisées.")
        self.assertNotIn("Cite", seen["q"])
        self.assertIn("Cite précisément les sources utilisées", self.fake.requests[-1]["messages"][-1]["content"])


class TestHelpAndSelection(AdapterCase):
    def test_help_is_immediate_and_read_on_the_system(self):
        before = len(self.fake.requests)
        text = json.loads(self.ask("fygo-rag:beta", "aide")[1])["choices"][0]["message"]["content"]
        self.assertEqual(len(self.fake.requests), before)                         # sans modèle
        self.assertIn("Choix actuel : base **beta**", text)
        self.assertIn("`@alpha votre question`", text)
        self.assertIn("`@small`", text)                                            # modèles locaux réels

    def test_sources_block_says_cited_and_provided(self):
        self.fake.responder = lambda p: {"content": "Le port est 8080 [1]."}
        text = json.loads(self.ask("fygo-rag", "@alpha @beta Quel est le port par défaut ?")[1])["choices"][0]["message"]["content"]
        self.assertRegex(text, r"1 extrait cité sur \d fournis? au modèle — bases interrogées : alpha, beta")

    def test_selector_names_say_bases_and_model(self):
        names = {m["id"]: m["name"] for m in json.loads(self.call("/v1/models")[1])["data"]}
        self.assertEqual(names["fygo-rag/small"], "FYGO RAG · toutes les bases · small")
