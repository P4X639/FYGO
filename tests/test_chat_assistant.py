"""FYGO Assistant (chat/assistant.py) : outils réellement disponibles, droits du rôle chat, journal, approbation humaine."""
import json
import os
import time

os.environ["FYGO_CHAT_MISSIONS"] = "thread"      # jamais d'unité systemd réelle depuis les tests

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


class TestInterruptionsAndErrors(AssistantCase):
    """Priorité 4 du 17/11 : interruption, redémarrage, erreur d'outil ou du modèle."""

    def test_interrupted_mission_is_detected_and_resumed_only_after_yes(self):
        mid = self.sys.store.mission_create("Écris note.md avec trois points.")
        self.sys.store.execute("UPDATE events SET ts=ts-7200 WHERE mission_id=?", (mid,))
        self.sys.store.execute("UPDATE missions SET status='running' WHERE id=?", (mid,))
        self.sys.store.execute("INSERT INTO events(ts, kind, mission_id, actor, data) VALUES (?, 'mission_start', ?, 'orchestrator', ?)",
                               (time.time() - 7200, mid, json.dumps({"goal": "Écris note.md avec trois points.", "workspace": str(self.sys.cfg.workspace / f"mission-{mid}")})))
        st = self.adapter.assistant.status(mid)
        self.assertIn("aucun événement depuis", st["interrompue"])          # tuée lors d'un redémarrage : plus « en cours »
        self.script = [tool_call("mission_resume", {"id": mid}), {"content": "Je propose de reprendre la mission."}]
        first = self.talk(("user", f"reprends la mission {mid}"))
        self.assertIn("**Proposition de mission `P-", first)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "running")   # rien avant « oui »
        launched = self.talk(("user", f"reprends la mission {mid}"), ("assistant", first), ("user", "oui"))
        self.assertIn(f"Reprise de la mission n° {mid} lancée", launched)        # une mission interrompue ne bloque pas le lancement
        for _ in range(100):
            if self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"] != "running":
                break
            time.sleep(0.1)
        kinds = [e["kind"] for e in self.sys.store.events(mid)]
        self.assertIn("mission_resume", kinds)
        self.assertIn("chat_mission", kinds)

    def test_running_mission_still_blocks_a_new_launch(self):
        mid = self.sys.store.mission_create("mission vivante")
        self.sys.store.execute("UPDATE missions SET status='running' WHERE id=?", (mid,))
        self.sys.store.event("llm", {"model": "small"}, mid, "developer")                  # activité récente
        self.script = [tool_call("mission_propose", {"goal": "Écris rapport.md : trois idées."}), {"content": "Confirmez."}]
        first = self.talk(("user", "rapport"))
        self.assertIn(f"La mission n° {mid} est en cours", self.talk(("user", "rapport"), ("assistant", first), ("user", "oui")))

    def test_model_failure_mid_answer_is_reported_with_actions_done(self):
        calls = {"n": 0}

        def reply(p):
            calls["n"] += 1
            if calls["n"] == 1:
                return tool_call("fygo_catalogue", {"section": "bases"})
            raise ConnectionError("serveur de modèles arrêté")
        self.fake.responder = reply
        text = self.talk(("user", "quelles bases ?"))
        self.assertIn("a échoué", text)
        self.assertIn("`fygo_catalogue` — ok", text)                              # ce qui a été fait reste listé
        self.assertTrue(self.sys.store.rows("SELECT 1 FROM events WHERE kind='chat_error'"))

    def test_tool_error_is_shown_to_the_model_and_the_user(self):
        self.script = [tool_call("pipeline_run", {"pipeline": "inexistant", "text": "x"}), tool_call("mission_status", {"id": "abc"}, "c2"),
                       {"content": "Ces deux actions ont échoué."}]
        text = self.talk(("user", "lance le pipeline inexistant"))
        self.assertIn("`pipeline_run` — refusé", text)
        self.assertIn("`mission_status` — erreur", text)
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertTrue(tool_msgs[1].startswith("ERREUR: ValueError"))


class TestDocumentsCatalogue(AssistantCase):
    def test_documents_section_lists_real_documents_within_rights(self):
        self.sys.cfg.raw["knowledge"] = {"access": {"chat": ["alpha"]}}
        self.script = [tool_call("fygo_catalogue", {"section": "documents"}), tool_call("fygo_catalogue", {"section": "documents", "base": "beta"}, "c2"),
                       {"content": "alpha contient a.md."}]
        text = self.talk(("user", "Quels documents sont dans mes bases ?"))
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn('"nom": "a.md"', tool_msgs[0])
        self.assertNotIn("b.md", tool_msgs[0])
        self.assertTrue(tool_msgs[1].startswith("REFUSÉ"))                      # base non autorisée
        self.assertIn("`fygo_catalogue` — refusé", text)
