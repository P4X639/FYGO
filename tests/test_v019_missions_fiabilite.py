"""V0.19 — fiabilité des missions : scénarios reproduisant les incidents historiques (audit de la base de production, 23/11).

SIMULÉ : le modèle de langage est un faux serveur (tests/fake.py) qui suit un script ; les arrêts brutaux sont simulés par
une exception non rattrapable (comme un SIGKILL). Ces tests prouvent la logique de l'orchestrateur, pas la qualité d'un
modèle réel. Chaque scénario porte un identifiant S1…S12 repris dans docs/V019-MISSIONS-FIABILITE.md (tableau avant/après).
"""
import json
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

from fygo.agents import MissionLock
from fygo.llm import LLMError
from tests.fake import tool_call
from tests.test_core import Base


class Killed(BaseException):
    """Arrêt brutal simulé."""


class Scenario(Base):
    plan = [{"role": "developer", "task": "écrire a.txt"}, {"role": "developer", "task": "écrire b.txt"}]
    writes: dict = {}

    def setUp(self):
        super().setUp()
        self.fake.responder = self.script

    def script(self, p):
        sys_msg = p["messages"][0]["content"]
        if "planificateur" in sys_msg:
            return {"content": json.dumps(self.plan)}
        if "relecteur" in sys_msg:
            return {"content": "VERDICT: OK"}                      # relecteur complaisant : la porte doit tenir sans lui
        if p["messages"][-1]["role"] == "tool":
            return {"content": "fait"}
        task = p["messages"][1]["content"]
        for key in reversed(list(self.writes)):                    # le plus spécifique d'abord (« b.txt » avant « a.txt »)
            path, content = self.writes[key]
            if key in task:
                return tool_call("fs_write", {"path": path, "content": content, "append": True})
        return {"content": "rien à faire"}

    def kill_when(self, pred):
        st, orig = self.sys.store, self.sys.store.event

        def event(kind, data=None, mission_id=None, actor="system"):
            out = orig(kind, data, mission_id, actor)
            if pred(kind, data or {}):
                st.event = orig
                raise Killed()
            return out
        st.event = event

    def last_mid(self):
        return self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]

    def tools(self, mid):
        return [json.loads(x["data"]) for x in self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='tool' ORDER BY id", (mid,))]

    def running_mission(self, goal="Objectif en cours d'exécution"):
        """Mission « en cours » posée à la main (son processus est simulé par le verrou)."""
        o = self.sys.orchestrator
        mid = self.sys.store.mission_create(goal)
        o.set_status(mid, "running", "démarrage")
        ws = self.sys.cfg.workspace / f"mission-{mid}"
        ws.mkdir(parents=True, exist_ok=True)
        self.sys.store.event("mission_start", {"goal": goal, "workspace": str(ws)}, mid)
        return mid, ws


class TestInterruptionReprise(Scenario):
    writes = {"a.txt": ("a.txt", "x"), "b.txt": ("b.txt", "y")}

    def test_s1_kill_between_steps_resume_replays_nothing(self):
        self.kill_when(lambda k, d: k == "step" and d.get("n") == 1)
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.last_mid()
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "done")
        self.assertEqual([t["args"]["path"] for t in self.tools(mid)], ["a.txt", "b.txt"])
        self.assertEqual((self.sys.cfg.workspace / f"mission-{mid}" / "a.txt").read_text(), "x")

    def test_s2_kill_after_side_effect_requires_confirmation(self):
        self.kill_when(lambda k, d: k == "tool" and (d.get("args") or {}).get("path") == "b.txt")
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.last_mid()
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "suspended")
        self.assertTrue(r["a_confirmer"])
        self.assertEqual(len(self.tools(mid)), 2)                        # rien n'a été rejoué sans confirmation


class TestProcessus(Scenario):
    def test_s3_live_but_silent_mission_is_reported_blocked(self):
        mid, ws = self.running_mission()
        lock = MissionLock(ws)
        self.assertTrue(lock.acquire())
        try:
            self.sys.store.execute("UPDATE events SET ts=ts-100000 WHERE mission_id=?", (mid,))
            a = next(x for x in self.sys.orchestrator.active() if x["id"] == mid)
            self.assertEqual(a["processus"], "vivante")
            self.assertTrue(a["bloquee"])
            self.assertIn("bloquée", a["conseil"])
        finally:
            lock.release()

    def test_s4a_orphan_running_mission_is_detected(self):
        mid, ws = self.running_mission()
        lock = MissionLock(ws)
        lock.acquire()
        lock.release()                                                  # le processus a disparu : verrou libéré par le noyau
        a = next(x for x in self.sys.orchestrator.active() if x["id"] == mid)
        self.assertEqual(a["processus"], "arrêtée")
        self.assertIn("interrompue", a["conseil"])

    def test_s4b_real_pid_state_is_reported(self):
        mid, ws = self.running_mission()
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        lock = MissionLock(ws)
        lock.path.parent.mkdir(parents=True, exist_ok=True)
        lock.path.write_text(str(dead.pid))
        pr = self.sys.orchestrator.process(mid)
        self.assertEqual((pr["etat"], pr["pid"], pr["pid_inscrit"], pr["pid_present"]), ("arrêtée", None, dead.pid, False))
        self.assertTrue(lock.acquire())
        try:
            pr = self.sys.orchestrator.process(mid)
            self.assertEqual((pr["etat"], pr["pid"], pr["pid_present"]), ("vivante", __import__("os").getpid(), True))
            self.assertFalse(pr["bloquee"])
        finally:
            lock.release()


class TestEchecs(Scenario):
    plan = [{"role": "developer", "task": "lire les documents"}, {"role": "developer", "task": "écrire resultat.txt"}]
    writes = {"resultat.txt": ("resultat.txt", "42")}

    def test_s5_failed_step_never_done(self):
        orig = self.sys.brain.chat

        def chat(category, messages, **kw):
            if kw.get("actor") == "developer" and "lire les documents" in str(messages) and "Étape 1" not in str(messages):
                raise LLMError("HTTP 500 (simulé)")
            return orig(category, messages, **kw)
        self.sys.brain.chat = chat
        r = self.sys.orchestrator.run("Produire resultat.txt")
        self.assertEqual(r["status"], "needs_review")


class TestLivrables(Scenario):
    plan = [{"role": "developer", "task": "écrire les fichiers demandés"}]

    def test_s6_enumerated_deliverable_missing_is_not_done(self):
        """Cas des missions 28, 31, 33 : livrables énumérés, le second n'était pas contrôlé."""
        self.writes = {"fichiers": ("etape1-z.md", "Une phrase sur functools.lru_cache.")}
        r = self.sys.orchestrator.run("Écrire deux fichiers : etape1-z.md contenant une phrase en français sur lru_cache, "
                                      "et etape2-z.md contenant une phrase en français sur cache.")
        self.assertEqual(r["status"], "needs_review")
        self.assertIn("etape2-z.md", r["review"]["text"])

    def test_s6b_listed_deliverables_missing_is_not_done(self):
        self.writes = {"fichiers": ("etape1-y.md", "Un paragraphe.")}
        r = self.sys.orchestrator.run("Créer deux fichiers :\n1. etape1-y.md contenant une phrase.\n2. etape2-y.md contenant une phrase.")
        self.assertEqual(r["status"], "needs_review")

    def test_s7_blank_deliverable_is_not_done(self):
        self.writes = {"fichiers": ("note.md", "  \n\n ")}
        r = self.sys.orchestrator.run("Écris le fichier note.md contenant une phrase en français.")
        self.assertEqual(r["status"], "needs_review")

    def test_s8_complete_deliverables_still_done(self):
        """Non-régression : la porte ne refuse pas une mission correcte."""
        self.writes = {"fichiers": ("note.md", "Une phrase en français.")}
        r = self.sys.orchestrator.run("Écris le fichier note.md contenant une phrase en français.")
        self.assertEqual(r["status"], "done")


class TestConfirmation(Scenario):
    writes = {"a.txt": ("a.txt", "x"), "b.txt": ("b.txt", "y")}

    def test_s9_sensitive_plan_waits_for_human(self):
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt", valider_plan=True)
        self.assertEqual(r["status"], "suspended")
        self.assertEqual(self.tools(r["mission_id"]), [])                  # aucune action avant approbation


class TestDoublon(Scenario):
    writes = {"a.txt": ("a.txt", "x"), "b.txt": ("b.txt", "y")}

    def test_s10_second_launch_while_first_alive_is_refused(self):
        goal = "Produire a.txt puis b.txt"
        mid, ws = self.running_mission(goal)
        lock = MissionLock(ws)
        lock.acquire()
        try:
            n = self.last_mid()
            with self.assertRaises(ValueError):
                self.sys.orchestrator.run(goal)
            self.assertEqual(self.last_mid(), n)                          # aucune mission créée
        finally:
            lock.release()

    def test_s10b_pending_not_yet_started_is_a_duplicate(self):
        goal = "Produire a.txt puis b.txt"
        self.sys.store.mission_create(goal)
        n = self.last_mid()
        with self.assertRaises(ValueError):
            self.sys.orchestrator.run(goal)
        self.assertEqual(self.last_mid(), n)

    def test_s10c_finished_mission_does_not_block_a_new_one(self):
        goal = "Produire a.txt puis b.txt"
        self.assertEqual(self.sys.orchestrator.run(goal)["status"], "done")
        self.assertEqual(self.sys.orchestrator.run(goal)["status"], "done")

    def test_s11_web_double_submit_launches_once(self):
        from fygo import webmissions as wm
        runs = []
        fake = lambda args, **k: runs.append(args) or mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(wm.shutil, "which", lambda n: "/usr/bin/systemd-run"), mock.patch.object(wm.subprocess, "run", fake):
            wm.propose(self.sys, "Produire a.txt puis b.txt", True, "essai")
            with self.assertRaises(ValueError):
                wm.propose(self.sys, "Produire a.txt puis b.txt", True, "essai")
        self.assertEqual(len(runs), 1)


class TestPreuve(Scenario):
    writes = {"a.txt": ("a.txt", "x"), "b.txt": ("b.txt", "y")}

    def test_s12_exit_criteria_are_journaled_and_reported(self):
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
        rep = self.sys.orchestrator.report(r["mission_id"])
        self.assertTrue(rep["criteres_sortie"]["ok"])
        self.assertEqual(set(rep["criteres_sortie"]["criteres"]) >= {"plan", "etapes", "controles", "relecture", "livrables"}, True)
        self.assertTrue(rep["criteres_sortie"]["criteres"]["livrables"]["ok"])


    def test_s13_cancel_request_forbids_done_even_after_the_fact(self):
        """Cas de la mission 32 (19/11) : « terminée » malgré une annulation demandée pendant la dernière étape. Le moteur
        l'applique depuis (checkpoint) ; la porte des critères le refuse aussi, et la réévaluation historique le voit."""
        from fygo.sortie import criteres
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = r["mission_id"]
        self.assertTrue(criteres(self.sys.store, mid, "Produire a.txt puis b.txt", self.sys.cfg.workspace / f"mission-{mid}")["ok"])
        self.sys.store.event("cancel_requested", {"reason": "essai", "by": "test"}, mid, "human")
        c = criteres(self.sys.store, mid, "Produire a.txt puis b.txt", self.sys.cfg.workspace / f"mission-{mid}")
        self.assertFalse(c["ok"])
        self.assertIn("annulation", c["criteres"])


if __name__ == "__main__":
    import unittest
    unittest.main()
