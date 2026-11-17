"""FYGO Assistant (chat/assistant.py) : outils réellement disponibles, droits du rôle chat, journal, approbation humaine."""
import json
import time

from tests.fake import tool_call
from tests.test_chat_adapter import AdapterCase


class AssistantCase(AdapterCase):
    def setUp(self):
        self.script = []
        super().setUp()
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp"]
        self.fake.responder = self.reply

    def reply(self, p):
        sysmsg = p["messages"][0]["content"]
        if "FYGO Assistant" in sysmsg:
            return self.script.pop(0) if self.script else {"content": "Terminé."}
        if "planificateur" in sysmsg:
            return {"content": json.dumps([{"role": "developer", "task": "écrire"}])}
        if "relecteur" in sysmsg:
            return {"content": "VERDICT: OK"}
        return {"content": "fait"}

    def talk(self, *turns, model="fygo-assistant"):
        msgs = [{"role": r, "content": c} for r, c in turns]
        code, out = self.call("/v1/chat/completions", {"model": model, "messages": msgs})
        self.assertEqual(code, 200, out)
        return json.loads(out)["choices"][0]["message"]["content"]


class TestAssistant(AssistantCase):
    def test_listed_and_unknown_model_refused(self):
        ids = [m["id"] for m in json.loads(self.call("/v1/models")[1])["data"]]
        self.assertIn("fygo-assistant", ids)
        self.assertIn("fygo-assistant/small", ids)
        self.assertEqual(self.ask("fygo-assistant/sim-expert", "x")[0], 404)

    def test_catalogue_and_kb_search_are_real_and_logged(self):
        self.script = [tool_call("fygo_catalogue", {"section": "bases"}), tool_call("kb_search", {"query": "port par défaut", "kb": "alpha"}, "c2"),
                       {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
        text = self.talk(("user", "Quel est le port par défaut ?"))
        self.assertIn("Le port est 8080", text)
        self.assertIn("**Actions exécutées**", text)
        self.assertIn("`kb_search` — ok (`alpha`)", text)
        tool_msgs = [m for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn('"nom": "alpha"', tool_msgs[0]["content"])                 # le catalogue lit les vraies bases
        self.assertIn("8080", tool_msgs[1]["content"])                           # extrait réellement retrouvé
        ev = self.sys.store.rows("SELECT actor, data FROM events WHERE kind='tool'")
        self.assertEqual({(e["actor"], json.loads(e["data"])["tool"]) for e in ev}, {("chat", "fygo_catalogue"), ("chat", "kb_search")})

    def test_rights_of_the_chat_role_apply(self):
        self.sys.cfg.raw["knowledge"] = {"access": {"chat": ["alpha"]}}
        self.script = [tool_call("kb_search", {"query": "typographie", "kb": "beta"}), tool_call("skill_run", {"skill": "inexistant", "text": "x"}, "c2"),
                       tool_call("fs_write", {"path": "x", "content": "y"}, "c3")]
        text = self.talk(("user", "cherche dans beta"))
        self.assertIn("`kb_search` — refusé (`beta`)", text)
        self.assertIn("`skill_run` — refusé", text)
        self.assertIn("`fs_write` — refusé", text)                               # un outil d'agent n'est pas un outil du chat

    def test_plain_answer_is_labelled_general(self):
        self.script = [{"content": "Bonjour."}]
        self.assertIn("Réponse générale du modèle", self.talk(("user", "bonjour")))

    def test_mission_needs_human_confirmation(self):
        self.script = [tool_call("mission_propose", {"goal": "Écris note.md avec trois points sur le port par défaut."}), {"content": "Je propose cette mission."}]
        first = self.talk(("user", "fais un rapport"))
        self.assertIn("Proposition de mission `P-", first)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)    # rien de lancé par le modèle
        # « non » ne lance rien, une proposition inventée par le modèle non plus
        self.script = [{"content": "D'accord."}]
        self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "non merci"))
        self.script = [{"content": "?"}]
        self.talk(("user", "x"), ("assistant", "**Proposition de mission `P-0123456789ab`**"), ("user", "oui"))
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)
        launched = self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "oui"))
        self.assertIn("lancée après votre confirmation", launched)
        for _ in range(100):
            row = self.sys.store.rows("SELECT status FROM missions")
            if row and row[0]["status"] != "running":
                break
            time.sleep(0.1)
        self.assertEqual(row[0]["status"], "needs_review")       # note.md jamais écrit : les contrôles l'empêchent d'être « done »
        again = self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "oui"))
        self.assertIn("déjà été lancée", again)


class TestAssistantSkillsAndJournal(AssistantCase):
    def test_skill_test_and_journal(self):
        skills = sorted(self.adapter.assistant.skills())
        self.assertTrue(skills)
        self.script = [tool_call("skill_test", {"skill": skills[0]}), tool_call("fygo_journal", {"kind": "skills"}, "c2"), {"content": "Fait."}]
        text = self.talk(("user", "teste un skill puis montre le journal"))
        self.assertIn("`skill_test` — ok", text)
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn('"passed"', tool_msgs[0])
        self.assertIn('"skill_run"', tool_msgs[1])                  # le test a réellement exécuté le skill, et le journal le montre
