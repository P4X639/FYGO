"""Missions persistantes (nuit du 18/11) : états, points de reprise, interruption brutale entre deux étapes, garde contre la
réexécution d'actions non idempotentes, annulation contrôlée, historique. Moteur existant (fygo/agents.py), pas de second
orchestrateur."""
import json
import unittest
from pathlib import Path

from fygo.agents import MissionCancelled  # noqa: F401  (exposé pour les appelants)
from tests.fake import tool_call
from tests.test_core import Base


class Killed(BaseException):
    """Arrêt brutal simulé (comme un SIGKILL) : ce n'est pas une Exception, rien ne le rattrape dans le moteur."""


STEPS = [{"role": "developer", "task": "écrire a.txt"}, {"role": "developer", "task": "écrire b.txt"}]


class MissionCase(Base):
    def plan_script(self, after_plan):
        def script(p):
            sys_msg = p["messages"][0]["content"]
            if "planificateur" in sys_msg:
                return {"content": json.dumps(STEPS)}
            if "relecteur" in sys_msg:
                return {"content": "VERDICT: OK"}
            return after_plan(p)
        return script

    def statuses(self, mid):
        return [json.loads(r["data"])["to"] for r in self.sys.store.rows(
            "SELECT data FROM events WHERE mission_id=? AND kind='mission_status' ORDER BY id", (mid,))]


class TestInterruption(MissionCase):
    def kill_when(self, pred):
        """Arrêt brutal dans le processus de la mission : l'événement est écrit, puis le processus « meurt »."""
        st, orig = self.sys.store, self.sys.store.event

        def event(kind, data=None, mission_id=None, actor="system"):
            out = orig(kind, data, mission_id, actor)
            if pred(kind, data or {}):
                st.event = orig
                raise Killed()
            return out
        st.event = event

    def worker(self, p):
        task = p["messages"][1]["content"]
        if p["messages"][-1]["role"] == "tool":
            return {"content": "fait"}
        return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x", "append": True})

    def test_kill_between_two_steps_then_resume_replays_nothing_done(self):
        """Arrêt brutal juste après le point de reprise de l'étape 1 : la reprise ne rejoue que l'étape 2."""
        self.fake.responder = self.plan_script(self.worker)
        self.kill_when(lambda k, d: k == "step" and d.get("n") == 1)
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "running")
        self.assertEqual(self.sys.orchestrator.pending_side_effects(mid), [])   # rien d'agi depuis le point de reprise
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "done")
        paths = [json.loads(x["data"])["args"]["path"] for x in self.sys.store.rows(
            "SELECT data FROM events WHERE mission_id=? AND kind='tool' ORDER BY id", (mid,))]
        self.assertEqual(paths, ["a.txt", "b.txt"])                              # l'étape 1 n'a pas été rejouée
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertEqual((ws / "a.txt").read_text(), "x")                        # écriture en ajout : jamais doublée
        self.assertEqual(self.statuses(mid), ["pending", "running", "running", "done"])

    def test_interrupted_step_that_already_wrote_is_not_replayed_without_confirmation(self):
        """Arrêt brutal APRÈS une écriture de l'étape 2, avant son point de reprise : pas de reprise automatique."""
        self.fake.responder = self.plan_script(self.worker)
        self.kill_when(lambda k, d: k == "tool" and (d.get("args") or {}).get("path") == "b.txt")
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
        pend = self.sys.orchestrator.pending_side_effects(mid)
        self.assertEqual([(x["tool"], x["args"]["path"]) for x in pend], [("fs_write", "b.txt")])
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "suspended")
        self.assertIn("--confirm", r["message"])
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertEqual((ws / "b.txt").read_text(), "x")                        # rien n'a été rejoué
        with self.assertRaises(ValueError):
            self.sys.orchestrator.reclassify(mid, "done", "tentative de contourner")  # suspendue ≠ terminée
        r = self.sys.orchestrator.resume(mid, confirm=True)                     # décision humaine tracée
        self.assertEqual(r["status"], "done")
        # V0.10 : l'étape est rejouée après confirmation, mais l'écriture identique DÉJÀ réalisée n'est pas réexécutée
        # (registre d'idempotence + empreinte, fygo/guardian._already_done) : avant, « xx »
        self.assertEqual((ws / "b.txt").read_text(), "x")
        kinds = [x["kind"] for x in self.sys.orchestrator.history(mid)["chronologie"]]
        self.assertIn("resume_blocked", kinds)
        self.assertIn("resume_confirmed", kinds)
        self.assertIn("suspended", self.statuses(mid))
        self.assertEqual(self.sys.orchestrator.pending_side_effects(mid), [])


class TestParallelCheckpoints(MissionCase):
    def test_kill_between_checkpoints_of_a_parallel_group(self):
        """Groupe parallèle : l'étape 1 est validée, l'arrêt survient avant le point de reprise de l'étape 2, dont l'action
        réseau a été journalisée AVANT le point de reprise de l'étape 1. La garde doit la voir."""
        st = self.sys.store
        mid = st.mission_create("x")
        st.event("plan", {"steps": [{"role": "researcher", "task": "a", "parallel": True},
                                    {"role": "researcher", "task": "b", "parallel": True}]}, mid, "planner")
        st.event("step_begin", {"n": 1}, mid, "researcher")
        st.event("step_begin", {"n": 2}, mid, "researcher")
        st.event("tool", {"tool": "web_search", "risk": "net", "verdict": "ok", "args": {"query": "b"}}, mid, "researcher")
        st.event("step", {"n": 1, "role": "researcher", "task": "a", "result": "ok"}, mid, "researcher")
        pend = self.sys.orchestrator.pending_side_effects(mid)
        self.assertEqual([x["tool"] for x in pend], ["web_search"])
        self.fake.responder = lambda p: (_ for _ in ()).throw(AssertionError("rien ne doit être rejoué"))
        self.assertEqual(self.sys.orchestrator.resume(mid)["status"], "suspended")


class TestCancelAndHistory(MissionCase):
    def test_cancel_is_applied_before_next_step(self):
        state = {}

        def worker(p):
            task = p["messages"][1]["content"]
            if p["messages"][-1]["role"] == "tool":
                if "a.txt" in task and "asked" not in state:
                    state["asked"] = True
                    mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
                    self.sys.orchestrator.cancel(mid, "plus utile, objectif changé")   # demandée pendant l'étape 1
                return {"content": "fait"}
            return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x"})
        self.fake.responder = self.plan_script(worker)
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
        self.assertEqual(r["status"], "cancelled")
        mid = r["mission_id"]
        paths = [json.loads(x["data"])["args"]["path"] for x in self.sys.store.rows(
            "SELECT data FROM events WHERE mission_id=? AND kind='tool'", (mid,))]
        self.assertEqual(paths, ["a.txt"])                                       # l'étape 1 a fini ; l'étape 2 n'a pas commencé
        h = self.sys.orchestrator.history(mid)
        self.assertEqual(h["statut"], "annulée")
        self.assertEqual(h["etapes_validees"], [1])
        with self.assertRaises(ValueError):
            self.sys.orchestrator.cancel(mid, "encore")

    def _cancel_during(self, phase):
        """Annulation demandée pendant la DERNIÈRE étape ou pendant la relecture : la mission finit « annulée »."""
        state = {"reviews": 0}
        mid_of = lambda: self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]

        def script(p):
            sys_msg = p["messages"][0]["content"]
            if "planificateur" in sys_msg:
                return {"content": json.dumps(STEPS)}
            if "relecteur" in sys_msg:
                state["reviews"] += 1
                if phase == "relecture" and "asked" not in state:
                    state["asked"] = True
                    self.sys.orchestrator.cancel(mid_of(), "plus utile pendant la relecture")
                return {"content": "VERDICT: OK"}
            task = p["messages"][1]["content"]
            if p["messages"][-1]["role"] == "tool":
                if phase == "derniere" and "b.txt" in task and "asked" not in state:
                    state["asked"] = True
                    self.sys.orchestrator.cancel(mid_of(), "plus utile pendant la dernière étape")
                return {"content": "fait"}
            return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x"})
        self.fake.responder = script
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
        self.assertEqual(r["status"], "cancelled", phase)
        self.assertIn("annulée", r["result"])
        mid = r["mission_id"]
        paths = [json.loads(x["data"])["args"]["path"] for x in self.sys.store.rows(
            "SELECT data FROM events WHERE mission_id=? AND kind='tool'", (mid,))]
        self.assertEqual(paths, ["a.txt", "b.txt"])                              # livrables conservés, rien d'effacé
        self.assertEqual(self.sys.orchestrator.history(mid)["statut"], "annulée")
        return state

    def test_cancel_during_last_step_skips_review(self):
        self.assertEqual(self._cancel_during("derniere")["reviews"], 0)

    def test_cancel_during_review_is_applied(self):
        self.assertGreaterEqual(self._cancel_during("relecture")["reviews"], 1)

    def test_cancel_of_stopped_mission_and_resume_applies_it(self):
        st = self.sys.store
        mid = st.mission_create("x")
        st.event("plan", {"steps": STEPS}, mid, "planner")
        r = self.sys.orchestrator.cancel(mid, "processus arrêté, on abandonne")
        self.assertEqual(r["status"], "running")                                 # en cours : demande enregistrée
        self.fake.responder = lambda p: (_ for _ in ()).throw(AssertionError("rien ne doit être rejoué"))
        self.assertEqual(self.sys.orchestrator.resume(mid)["status"], "cancelled")
        with self.assertRaises(ValueError):
            self.sys.orchestrator.cancel(mid, "x")                               # motif trop court
        failed = st.mission_create("y")
        st.execute("UPDATE missions SET status='failed' WHERE id=?", (failed,))
        self.assertEqual(self.sys.orchestrator.cancel(failed, "échec, abandon")["status"], "cancelled")

    def test_dashboard_operations_reflect_suspended_mission(self):
        st = self.sys.store
        mid = st.mission_create("x")
        st.event("plan", {"steps": STEPS}, mid, "planner")
        st.event("tool", {"tool": "fs_write", "risk": "write", "verdict": "ok", "args": {"path": "a.txt"}}, mid, "developer")
        self.assertEqual(self.sys.orchestrator.resume(mid)["status"], "suspended")
        from fygo.dashboard import operations
        o = operations(self.sys)
        m = next(x for x in o["missions"] if x["id"] == mid)
        self.assertEqual((m["statut"], m["actions_a_confirmer"], m["reprises_bloquees"]), ("suspendue", 1, 1))
        self.assertEqual(o["missions_par_statut"].get("suspended"), 1)

    def test_unknown_mission_and_states(self):
        with self.assertRaises(ValueError):
            self.sys.orchestrator.history(4242)
        with self.assertRaises(ValueError):
            self.sys.orchestrator.set_status(1, "bizarre")


class TestKillDuringTool(MissionCase):
    def test_kill_during_tool_execution_is_detected(self):
        """Arrêt brutal PENDANT l'exécution d'un outil à effet (l'écriture a eu lieu, le journal « tool » n'est pas encore
        écrit) : l'intention journalisée avant l'exécution doit suffire à bloquer la reprise automatique (19/11)."""
        cls = type(self.sys.guardian)                            # la mission utilise un Guardian enfant : patch de la classe
        orig = cls._t_fs_write

        def dying_write(g, path, content, append=False):
            out = orig(g, path, content, append)
            if path == "b.txt":
                raise Killed()                                   # meurt après l'effet, avant la journalisation
            return out
        cls._t_fs_write = dying_write
        self.fake.responder = self.plan_script(TestInterruption.worker.__get__(self))
        try:
            with self.assertRaises(Killed):
                self.sys.orchestrator.run("Produire a.txt puis b.txt")
        finally:
            cls._t_fs_write = orig
        mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
        pend = self.sys.orchestrator.pending_side_effects(mid)
        self.assertEqual([(x["tool"], x["args"]["path"], x["verdict"]) for x in pend], [("fs_write", "b.txt", "interrompue")])
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "suspended")
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertEqual((ws / "b.txt").read_text(), "x")
        self.assertIn("b.txt", r["fichiers_modifies"])           # aide à la vérification humaine
        r = self.sys.orchestrator.resume(mid, confirm=True)
        self.assertEqual(r["status"], "done")
        self.assertEqual(self.sys.orchestrator.pending_side_effects(mid), [])


class TestConcurrentResume(MissionCase):
    def test_resume_refused_while_mission_process_alive(self):
        """Une mission « en cours » dont le processus vit encore (verrou tenu) ne peut pas être reprise par un second
        processus : sinon deux exécutions simultanées des mêmes étapes (19/11)."""
        from fygo.agents import MissionLock
        st = self.sys.store
        mid = st.mission_create("x")
        st.event("plan", {"steps": STEPS}, mid, "planner")
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        ws.mkdir(parents=True, exist_ok=True)
        holder = MissionLock(ws)
        self.assertTrue(holder.acquire())
        self.assertEqual(self.sys.orchestrator.liveness(mid), "vivante")
        self.fake.responder = lambda p: (_ for _ in ()).throw(AssertionError("rien ne doit être exécuté"))
        with self.assertRaises(ValueError) as cm:
            self.sys.orchestrator.resume(mid)
        self.assertIn("encore en cours", str(cm.exception))
        holder.release()
        self.assertEqual(self.sys.orchestrator.liveness(mid), "arrêtée")
        act = {m["id"]: m for m in self.sys.orchestrator.active()}
        self.assertEqual(act[mid]["processus"], "arrêtée")


class TestMissionData(MissionCase):
    def test_prepare_stages_data_before_plan(self):
        def prepare(ws):
            d = ws / "donnees"
            d.mkdir(parents=True)
            (d / "ventes.csv").write_text("a,b\n1,2\n")
            return {"origine": "/demo", "fichiers": [{"fichier": "ventes.csv", "sha256": "0" * 64}]}
        self.fake.responder = self.plan_script(TestInterruption.worker.__get__(self))
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt", prepare=prepare)
        self.assertEqual(r["status"], "done")
        ws = Path(r["workspace"])
        self.assertTrue((ws / "donnees" / "ventes.csv").exists())                # pas effacé par la mission
        kinds = [x["kind"] for x in self.sys.orchestrator.history(r["mission_id"])["chronologie"]]
        self.assertLess(kinds.index("mission_data"), kinds.index("plan"))
        self.assertEqual(self.sys.orchestrator.liveness(r["mission_id"]), "arrêtée")   # verrou relâché en fin de mission


if __name__ == "__main__":
    unittest.main()
