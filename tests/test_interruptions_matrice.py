"""Interruption brutale à CHAQUE point d'une mission (V0.9) : ce que la console annonce (fygo/webmissions.resume_preview),
puis la reprise par le moteur existant. Invariants vérifiés à chaque point :
  - la console ne change rien en lisant (aucun événement, aucun statut modifié) ;
  - une étape terminée (point de reprise) n'est jamais rejouée ;
  - une écriture faite après le dernier point de reprise n'est jamais rejouée sans confirmation explicite ;
  - après reprise (confirmée si nécessaire), la mission finit « done » avec les deux fichiers ;
  - pendant que le processus de la mission tient son verrou, la reprise est refusée."""
import json
from pathlib import Path

from fygo import webmissions as wm
from fygo.agents import MissionLock
from tests.test_missions_persist import Killed, MissionCase

# (nom, prédicat d'arrêt sur l'événement écrit, confirmation attendue, nombre d'écritures de a.txt attendu après reprise confirmée)
POINTS = [
    ("après le démarrage", lambda k, d: k == "mission_start", False),
    ("après le plan", lambda k, d: k == "plan", False),
    ("au début de l'étape 1", lambda k, d: k == "step_begin" and d.get("n") == 1, False),
    ("après l'intention d'écrire (étape 1)", lambda k, d: k == "tool_intent", True),
    ("après l'écriture de l'étape 1", lambda k, d: k == "tool" and d.get("args", {}).get("path") == "a.txt", True),
    ("après le point de reprise de l'étape 1", lambda k, d: k == "step" and d.get("n") == 1, False),
    ("au début de l'étape 2", lambda k, d: k == "step_begin" and d.get("n") == 2, False),
    ("après l'écriture de l'étape 2", lambda k, d: k == "tool" and d.get("args", {}).get("path") == "b.txt", True),
    ("après le point de reprise de l'étape 2", lambda k, d: k == "step" and d.get("n") == 2, False),
    ("pendant la relecture", lambda k, d: k == "llm" and d.get("_actor") == "reviewer", False),
    ("après la relecture, avant la fin", lambda k, d: k == "review", False),
]


class TestInterruptionMatrix(MissionCase):
    def kill_when(self, pred):
        st, orig = self.sys.store, self.sys.store.event

        def event(kind, data=None, mission_id=None, actor="system"):
            out = orig(kind, data, mission_id, actor)
            if pred(kind, {**(data or {}), "_actor": actor}):
                st.event = orig
                raise Killed()
            return out
        st.event = event

    def worker(self, p):
        task = p["messages"][1]["content"]
        if p["messages"][-1]["role"] == "tool":
            return {"content": "fait"}
        return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x", "append": True})

    def writes(self, mid, path):
        return sum(1 for r in self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='tool'", (mid,))
                   if json.loads(r["data"]).get("args", {}).get("path") == path and json.loads(r["data"]).get("verdict") == "ok")

    def run_point(self, name, pred, needs_confirm):
        self.fake.responder = self.plan_script(self.worker)
        self.kill_when(pred)
        try:
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
            killed = False
        except Killed:
            killed = True
        self.assertTrue(killed, f"{name} : point d'arrêt jamais atteint")
        mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
        n_ev = self.sys.store.rows("SELECT COUNT(*) AS n FROM events")[0]["n"]
        status = self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"]
        pre = wm.resume_preview(self.sys, mid)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events")[0]["n"], n_ev, f"{name} : la console a écrit")
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], status)
        self.assertTrue(pre["reprenable"], f"{name} : {pre}")
        self.assertEqual(pre["confirmation_requise"], needs_confirm, f"{name} : {pre['actions_a_rejouer']}")
        # verrou tenu par un « autre processus » : reprise refusée, rien ne change
        lock = MissionLock(self.sys.orchestrator._ws(mid))
        self.assertTrue(lock.acquire())
        try:
            with self.assertRaises(ValueError):
                self.sys.orchestrator.resume(mid)
            self.assertFalse(wm.resume_preview(self.sys, mid)["reprenable"])
        finally:
            lock.release()
        before = {p: self.writes(mid, p) for p in ("a.txt", "b.txt")}
        r = self.sys.orchestrator.resume(mid)
        if needs_confirm:
            self.assertEqual(r["status"], "suspended", name)
            self.assertEqual({p: self.writes(mid, p) for p in ("a.txt", "b.txt")}, before, f"{name} : rejoué sans confirmation")
            r = self.sys.orchestrator.resume(mid, confirm=True)
        self.assertEqual(r["status"], "done", f"{name} : {r}")
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertTrue((ws / "a.txt").exists() and (ws / "b.txt").exists(), name)
        # une étape validée n'est jamais rejouée ; une étape interrompue n'est rejouée qu'après confirmation, et (V0.10)
        # une écriture déjà réalisée n'est pas réexécutée : chaque fichier est écrit exactement une fois, à chaque point
        for p in ("a.txt", "b.txt"):
            self.assertEqual(self.writes(mid, p), 1, f"{name} : {p} écrit {self.writes(mid, p)} fois")
            self.assertEqual((ws / p).read_text(), "x", f"{name} : {p}")
        return mid

    def test_every_interruption_point(self):
        done = []
        for name, pred, needs in POINTS:
            with self.subTest(point=name):
                self.run_point(name, pred, needs)
                done.append(name)
        self.assertEqual(len(done), len(POINTS))


# V0.10 : suspension demandée à chaque moment, puis SIGKILL après la demande ; la mission s'arrête au point d'étape suivant
# (jamais au milieu d'une action), la reprise explicite ne rejoue rien de validé et n'exige aucune confirmation.
# (nom, prédicat de déclenchement de la demande, étapes validées attendues à la suspension)
PAUSE_POINTS = [
    ("pendant le plan", lambda k, d: k == "plan", 0),
    ("pendant l'écriture de l'étape 1", lambda k, d: k == "tool" and d.get("args", {}).get("path") == "a.txt", 1),
    ("après le point de reprise de l'étape 1", lambda k, d: k == "step" and d.get("n") == 1, 1),
    ("pendant l'écriture de l'étape 2", lambda k, d: k == "tool" and d.get("args", {}).get("path") == "b.txt", 2),
    ("pendant la relecture", lambda k, d: k == "llm" and d.get("_actor") == "reviewer", 2),
]


class TestPauseMatrix(TestInterruptionMatrix):
    def pause_when(self, pred, reason="suspension de la matrice"):
        st, orig = self.sys.store, self.sys.store.event
        fired = {}

        def event(kind, data=None, mission_id=None, actor="system"):
            out = orig(kind, data, mission_id, actor)
            if not fired and mission_id and pred(kind, {**(data or {}), "_actor": actor}):
                fired["ok"] = True
                st.event = orig
                self.sys.orchestrator.pause(mission_id, reason, by="matrice")
            return out
        st.event = event
        return fired

    def test_every_pause_point(self):
        for name, pred, steps_done in PAUSE_POINTS:
            with self.subTest(point=name):
                self.fake.responder = self.plan_script(self.worker)
                fired = self.pause_when(pred)
                r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
                self.assertTrue(fired, name)
                mid = r["mission_id"]
                if name == "pendant la relecture":     # demande après la dernière étape : appliquée au point suivant (après relecture)
                    self.assertIn(r["status"], ("suspended", "done"), name)
                    if r["status"] == "done":
                        continue
                self.assertEqual(r["status"], "suspended", name)
                self.assertEqual(len(self.sys.orchestrator.history(mid)["etapes_validees"]), steps_done, name)
                pre = wm.resume_preview(self.sys, mid)
                self.assertEqual((pre["reprenable"], pre["confirmation_requise"], pre["cause_suspension"]),
                                 (True, False, "pause demandée"), name)
                r2 = self.sys.orchestrator.resume(mid)
                self.assertEqual(r2["status"], "done", name)
                ws = Path(r2["workspace"])
                for p in ("a.txt", "b.txt"):
                    self.assertEqual(self.writes(mid, p), 1, f"{name} : {p}")
                    self.assertEqual((ws / p).read_text(), "x", f"{name} : {p}")

    def test_pause_requested_then_sigkill(self):
        """Suspension demandée, puis SIGKILL avant qu'elle soit appliquée : processus arrêté, statut « en cours » ; une
        nouvelle demande suspend tout de suite ; la reprise explicite exige une confirmation si une écriture est en suspens."""
        self.fake.responder = self.plan_script(self.worker)
        st, orig = self.sys.store, self.sys.store.event

        def event(kind, data=None, mission_id=None, actor="system"):
            out = orig(kind, data, mission_id, actor)
            if kind == "tool" and (data or {}).get("args", {}).get("path") == "b.txt":
                self.sys.orchestrator.pause(mission_id, "pause puis arrêt brutal", by="matrice")
                st.event = orig
                raise Killed()
            return out
        st.event = event
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "running")
        self.assertEqual(self.sys.orchestrator.pause(mid, "pause puis arrêt brutal")["pause"], "déjà demandée")
        pre = wm.resume_preview(self.sys, mid)
        self.assertTrue(pre["confirmation_requise"])
        self.assertEqual(self.sys.orchestrator.resume(mid)["status"], "suspended")
        self.assertEqual(self.sys.orchestrator.resume(mid, confirm=True)["status"], "done")
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertEqual(((ws / "a.txt").read_text(), (ws / "b.txt").read_text()), ("x", "x"))


from tests.fake import tool_call  # noqa: E402  (après la classe pour garder la table lisible en tête)
