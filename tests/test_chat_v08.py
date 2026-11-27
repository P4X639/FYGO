"""V0.8 (19/11) : registre d'outils de FYGO Assistant, suivi et annulation des missions depuis le chat, espace documentaire en
lecture, doublons et délais dans la boucle d'outils. Chaque test vise un risque précis (droit perdu, action sans « oui »,
fuite entre comptes, boucle sans fin, attente infinie)."""
import json
import os
import threading
import time
from unittest import mock

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import assistant as A
from chat import tools as T
from chat.identity import Principal
from tests.fake import tool_call
from tests.test_chat_assistant import AssistantCase
from tests.test_chat_identity import IdentityCase

HISTORIC = ["fygo_catalogue", "kb_search", "skill_run", "skill_test", "fygo_journal", "pipeline_run", "mission_propose", "fygo_plan",
            "image_propose", "mission_resume", "mission_status"]
NEW = ["missions_list", "mission_history", "mission_cancel", "docspace_inventory"]
DATA = ["data_profile", "data_query", "data_analyse"]   # V0.9 / V0.10, expérimental, désactivés par défaut
V010 = ["mission_pause"]                              # V0.10, expérimental, désactivé par défaut
EDIT = ["media_edit"]                                 # V0.10, expérimental, désactivé par défaut


def tool_events(store, name):
    return [json.loads(r["data"]) for r in store.rows("SELECT data FROM events WHERE kind='tool' AND json_extract(data,'$.tool')=?", (name,))]


class TestRegistry(AssistantCase):
    def test_registry_order_names_and_flags(self):
        self.assertEqual([t.name for t in T.REGISTRY], HISTORIC + NEW + DATA + V010 + EDIT + ["kb_research"]
                         + ["produire_fichier", "document_tableaux"])                # V0.24 (désactivés par défaut), en fin de registre    # ordre de présentation historique conservé
        self.assertEqual(len(T.BY_NAME), len(T.REGISTRY))
        self.assertEqual(T.PROPOSING, {"mission_propose", "image_propose", "mission_resume", "mission_cancel", "mission_pause", "media_edit"})
        for t in T.REGISTRY:
            self.assertTrue(t.proposes or t.read_only or t.name == "pipeline_run", t.name)   # tout outil à effet passe par « oui »
            self.assertTrue(t.guardian or t.run is not None, t.name)

    def test_hints_follow_the_tools_offered(self):
        self.talk(("user", "Bonjour"))
        sysmsg = [r for r in self.fake.requests if "FYGO Assistant" in r["messages"][0]["content"]][-1]["messages"][0]["content"]
        self.assertIn("missions_list", sysmsg)
        self.assertIn("mission_cancel seulement pour une mission dont l'utilisateur a donné le numéro", sysmsg)


class TestLoopGuards(AssistantCase):
    def test_identical_call_is_not_executed_twice(self):
        self.script = [tool_call("fygo_catalogue", {"section": "bases"}), tool_call("fygo_catalogue", {"section": "bases"}, "c2"),
                       {"content": "Deux bases."}]
        text = self.talk(("user", "Quelles bases ?"))
        self.assertEqual(len(tool_events(self.sys.store, "fygo_catalogue")), 1)
        self.assertIn("`fygo_catalogue` — doublon évité", text)
        tool_msgs = [m for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("DÉJÀ FAIT", tool_msgs[1]["content"])

    def test_two_identical_proposals_record_only_one(self):
        goal = {"goal": "Écrire un rapport.md de deux phrases sur le cache."}
        self.script = [tool_call("mission_propose", goal), tool_call("mission_propose", goal, "c2"), {"content": "Confirmez-vous ?"}]
        self.talk(("user", "Confie la tâche aux agents"))
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='chat_proposal'")[0]["n"], 1)

    def test_slow_tool_gets_a_clear_timeout(self):
        slow = T.Tool("fygo_catalogue", "x", {}, (), lambda a: True, lambda a, args, convo: time.sleep(2) or "tard", timeout=0.2)
        with mock.patch.dict(T.BY_NAME, {"fygo_catalogue": slow}):
            self.script = [tool_call("fygo_catalogue", {}), {"content": "Je n'ai pas pu lire le catalogue."}]
            text = self.talk(("user", "Catalogue ?"))
        self.assertIn("erreur (délai)", text)
        self.assertTrue(self.sys.store.rows("SELECT 1 FROM events WHERE kind='chat_error' AND json_extract(data,'$.stage')='tool_timeout'"))
        tool_msgs = [m for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("délai dépassé", tool_msgs[0]["content"])


class TestMissionTools(AssistantCase):
    def mission(self, status, goal="une mission assez longue pour le test"):
        mid = self.sys.store.mission_create(goal)
        self.sys.store.execute("UPDATE missions SET status=? WHERE id=?", (status, mid)) if hasattr(self.sys.store, "execute") else \
            self.sys.store.db.execute("UPDATE missions SET status=? WHERE id=?", (status, mid))
        return mid

    def test_list_and_history_are_read_only_and_exact(self):
        done, susp = self.mission("done"), self.mission("suspended")
        a = self.adapter.assistant
        out = json.loads(T._missions_list(a, {"filtre": "actives"}, ""))
        self.assertEqual([m["id"] for m in out["missions"]], [susp])
        out = json.loads(T._missions_list(a, {}, ""))
        self.assertEqual({m["id"] for m in out["missions"]}, {done, susp})
        self.sys.store.event("plan", {"steps": [{"role": "developer", "task": "x"}]}, done, "planner")
        self.sys.store.event("step", {"n": 1, "role": "developer"}, done, "developer")
        h = json.loads(T._mission_history(a, {"id": done}, ""))
        self.assertEqual(h["etapes_validees"], [1])
        self.assertEqual([e["evenement"] for e in h["chronologie"]][-2:], ["plan", "step"])
        with self.assertRaises(ValueError):
            T._mission_history(a, {"id": 99999}, "")

    def test_cancel_needs_yes_and_keeps_everything(self):
        susp = self.mission("suspended")
        self.script = [tool_call("mission_cancel", {"id": susp, "reason": "ne sert plus"}), {"content": "Confirmez-vous l'annulation ?"}]
        first = self.talk(("user", f"Annule la mission {susp}"))
        self.assertIn("Proposition d'annulation `P-", first)
        self.assertIn("rien n'est annulé tant que vous ne répondez pas **oui**", first)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (susp,))[0]["status"], "suspended")
        text = self.talk(("user", f"Annule la mission {susp}"), ("assistant", first), ("user", "oui"))
        self.assertIn(f"Mission n° {susp} **annulée**", text)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (susp,))[0]["status"], "cancelled")
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='cancel_requested' AND mission_id=?", (susp,))
        self.assertIn("chat (", json.loads(ev[0]["data"])["by"])
        again = self.talk(("user", f"Annule la mission {susp}"), ("assistant", first), ("user", "oui"))
        self.assertIn("déjà été lancée", again)                                    # un « oui » rejoué ne refait rien

    def test_cancel_of_finished_or_unknown_mission_is_refused_before_proposal(self):
        done = self.mission("done")
        for mid in (done, 99999):
            self.script = [tool_call("mission_cancel", {"id": mid}), {"content": "Impossible."}]
            text = self.talk(("user", f"Annule la mission {mid}"))
            self.assertIn("`mission_cancel` — erreur", text)
        self.assertFalse(self.sys.store.rows("SELECT 1 FROM events WHERE kind='chat_proposal'"))

    def test_running_mission_cancel_is_requested_not_forced(self):
        run = self.mission("running")
        a = self.adapter.assistant
        p = T._mission_cancel(a, {"id": run, "reason": "trop long"}, "")
        data = json.loads(self.sys.store.rows("SELECT data FROM events WHERE kind='chat_proposal'")[0]["data"])
        out = a._cancel(p.pid, data)
        self.assertIn("**demandée**", out)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (run,))[0]["status"], "running")


class TestMissionToolsPerAccount(IdentityCase):
    def test_reader_gets_no_mission_tools_and_team_sees_only_its_own(self):
        self.as_("bob", "fygo-assistant", ("user", "Que peux-tu faire ?"))
        seen = self.tools_seen()
        for t in NEW:
            self.assertNotIn(t, seen)
        self.as_("carol", "fygo-assistant", ("user", "Que peux-tu faire ?"))
        self.assertTrue({"missions_list", "mission_history", "mission_cancel"} <= self.tools_seen())
        self.assertNotIn("docspace_inventory", self.tools_seen())                  # inventaire de fichiers : propriétaire seul
        st = self.sys.store
        alice_m = st.mission_create("mission d'alice, assez longue")
        st.event("chat_proposal", {"id": "P-aaaaaaaaaaa1", "goal": "x", "user": "id-alice"}, actor="chat")
        st.event("chat_mission", {"proposal": "P-aaaaaaaaaaa1"}, alice_m, "chat")
        carol_m = st.mission_create("mission de carol, assez longue")
        st.event("chat_proposal", {"id": "P-ccccccccccc1", "goal": "x", "user": "id-carol"}, actor="chat")
        st.event("chat_mission", {"proposal": "P-ccccccccccc1"}, carol_m, "chat")
        a = self.adapter.assistant
        self.adapter._who.p = Principal("chat-equipe", "id-carol", "carol@example.org")
        try:
            ids = [m["id"] for m in json.loads(T._missions_list(a, {}, ""))["missions"]]
            self.assertEqual(ids, [carol_m])
            with self.assertRaises(ValueError):
                T._mission_history(a, {"id": alice_m}, "")
            with self.assertRaises(ValueError):
                T._mission_cancel(a, {"id": alice_m, "reason": "pour voir"}, "")
            before = st.rows("SELECT status FROM missions WHERE id=?", (alice_m,))[0]["status"]
            # proposition d'annulation forgée au nom de carol sur la mission d'alice : refusée au « oui »
            st.event("chat_proposal", {"id": "P-ccccccccccc2", "goal": "x", "kind": "cancel", "cancel": alice_m, "reason": "forgée",
                                       "user": "id-carol"}, actor="chat")
            out = a._cancel("P-ccccccccccc2", {"cancel": alice_m, "reason": "forgée"})
            self.assertIn("Rien n'a été annulé", out)
            self.assertEqual(st.rows("SELECT status FROM missions WHERE id=?", (alice_m,))[0]["status"], before)
            self.assertFalse(st.rows("SELECT 1 FROM events WHERE kind='cancel_requested' AND mission_id=?", (alice_m,)))
        finally:
            self.adapter._who.p = None

    def test_bounded_execution_keeps_the_account_identity(self):
        a = self.adapter.assistant
        self.adapter._who.p = Principal("chat-lecteur", "id-bob", "bob@example.org")
        try:
            out, verdict = a.execute_bounded("fygo_journal", {"kind": "chat"}, "")
            self.assertEqual(verdict, "refusé")                                     # fil d'exécution : toujours bob, jamais anonyme
            out, verdict = a.execute_bounded("missions_list", {}, "")
            self.assertEqual(verdict, "refusé")
        finally:
            self.adapter._who.p = None


class TestDocspaceTool(AssistantCase):
    def test_inventory_is_confined_to_allowed_roots(self):
        a = self.adapter.assistant
        roots = json.loads(T._docspace(a, {}, ""))["racines_autorisees"]
        self.assertTrue(roots)
        for bad in ("/etc", "~/.ssh", "/home/compte-dev/workspace/fygo-os/var"):
            self.script = [tool_call("docspace_inventory", {"dossier": bad}), {"content": "Refusé."}]
            text = self.talk(("user", f"Inventaire de {bad}"))
            self.assertIn("`docspace_inventory` — refusé", text)
        demo = next(r["racine"] for r in roots if r["racine"].endswith("docspace_demo"))
        inv = json.loads(T._docspace(a, {"dossier": demo}, ""))
        self.assertGreater(inv["fichiers"], 0)
        self.assertNotIn("sha256", json.dumps(inv["elements"]))                   # inventaire réduit, pas d'empreintes inutiles


class TestDashboardAttention(AssistantCase):
    def test_attention_flags_what_needs_action_and_stays_green_otherwise(self):
        import tempfile
        from fygo import dashboard as D
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        fresh = D.Path(tmp.name) / "sauvegarde"; fresh.write_text("x")       # sauvegarde « récente » (mtime = maintenant)
        calm = {"units": {"fygo-llm": {"active": "active"}}, "operations": {"missions": [], "erreurs_24h": {}},
                "resources": {"ram_available_gib": 60, "swap_used_gib": 0, "swap_total_gib": 8, "disk_free_gib": 500}}
        with mock.patch.object(D, "_run", lambda cmd, timeout=8: "Result=success" if "Result" in cmd else ""), \
                mock.patch.object(D, "_started", lambda u: None), \
                mock.patch.object(D.Path, "glob", lambda self, pat: iter([fresh])):
            self.assertEqual(D.attention(calm)["verdict"], "VERT")
            bad = json.loads(json.dumps(calm))
            bad["units"]["fygo-ui"] = {"active": "failed"}
            bad["operations"]["missions"] = [{"id": 7, "status": "suspended", "actions_a_confirmer": 2},
                                             {"id": 8, "status": "running", "processus": "arrêtée", "actions_a_confirmer": 0}]
            bad["operations"]["erreurs_24h"] = {"llm_error": 3}
            bad["resources"]["disk_free_gib"] = 12
            A = D.attention(bad)
        self.assertEqual(A["verdict"], "ROUGE")
        self.assertEqual(A["alertes"][0]["niveau"], "crit")
        text = json.dumps(A, ensure_ascii=False)
        for frag in ("fygo-ui : failed", "mission 7 suspendue", "--resume 7 --confirm", "mission 8", "3 erreur(s)", "12 Gio libres"):
            self.assertIn(frag, text)


class TestLoopGuardsBase(AssistantCase):
    PARCOURS = "base"     # M1-C : plafond de 4 appels par outil, atteint au 5e appel ; rc5 s'arrête avant (nombre d'étapes)

    def test_same_tool_is_capped_per_answer(self):
        self.script = [tool_call("fygo_catalogue", {"section": s}, f"c{i}") for i, s in enumerate(["tout", "bases", "skills", "modeles", "agents"])]
        self.script.append({"content": "Voilà."})
        text = self.talk(("user", "Tout le catalogue"))
        self.assertEqual(len(tool_events(self.sys.store, "fygo_catalogue")), 4)
        self.assertIn("`fygo_catalogue` — limite atteinte", text)


class TestFlatConclusion(AssistantCase):
    PARCOURS = "base"     # M1-C : repli nommé — conclusion à plat du parcours de base ; rc5 conclut par P1
    """Dernier tour sans outil (19/11) : historique aplati, seulement avec FYGO_CHAT_FLAT_CONCLUSION=1."""
    def run_to_limit(self):
        qs = ["un", "deux", "trois", "quatre", "cinq", "six"]
        self.script = [tool_call("kb_search", {"query": q, "kb": "alpha"}, f"c{i}") for i, q in enumerate(qs)] + [{"content": "Le port est 8080."}]
        return self.talk(("user", "Quel est le port par défaut ?"))

    def test_default_keeps_the_production_history(self):
        os.environ.pop("FYGO_CHAT_FLAT_CONCLUSION", None)
        self.run_to_limit()
        last = self.fake.requests[-1]
        self.assertNotIn("tools", last)
        self.assertTrue(any(m["role"] == "tool" for m in last["messages"]))

    def test_flat_history_without_tool_messages(self):
        os.environ["FYGO_CHAT_FLAT_CONCLUSION"] = "1"
        try:
            text = self.run_to_limit()
        finally:
            os.environ.pop("FYGO_CHAT_FLAT_CONCLUSION", None)
        self.assertIn("Le port est 8080.", text)
        last = self.fake.requests[-1]
        self.assertNotIn("tools", last)
        self.assertFalse(any(m["role"] == "tool" or m.get("tool_calls") for m in last["messages"]))
        self.assertIn("Résultats des outils déjà appelés", last["messages"][-1]["content"])
        self.assertIn("8080", last["messages"][-1]["content"])                 # l'extrait retrouvé est transmis tel quel
        self.assertIn("Tu ne peux plus utiliser d'outil", last["messages"][-1]["content"])
        self.assertEqual(last["messages"][-2]["content"], "Quel est le port par défaut ?")

    def test_conclusion_messages_keeps_text_only(self):
        msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "Q"},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]}, {"role": "tool", "tool_call_id": "1", "content": "R1"}]
        out = A.conclusion_messages(msgs, "FIN")
        self.assertEqual([m["role"] for m in out], ["system", "user", "user"])
        self.assertTrue(out[-1]["content"].endswith("FIN"))
        self.assertIn("R1", out[-1]["content"])
        self.assertEqual(A.conclusion_messages(msgs[:2], "FIN")[-1]["content"], "FIN")

    def test_llm_event_records_lengths_not_text(self):
        self.run_to_limit()
        ev = [json.loads(r["data"]) for r in self.sys.store.rows("SELECT data FROM events WHERE kind='llm' AND actor='chat-assistant' ORDER BY id")]
        self.assertEqual(ev[-1]["content_chars"], len("Le port est 8080."))
        self.assertIn("finish", ev[-1])
        self.assertIn("reasoning_chars", ev[-1])
        self.assertNotIn("8080", json.dumps(ev[-1]))                                    # aucun texte de réponse dans le journal
