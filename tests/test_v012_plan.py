"""V0.12 — plan présenté AVANT toute action sensible et approuvé (empreinte), LLM simulé, moteur réel.

Le plan (étapes, outils, droits) est enregistré et présenté ; la mission s'arrête (« suspendue », cause « plan à
approuver ») sans qu'aucun outil n'ait été appelé. Seule l'approbation de CE plan (empreinte) la lance ; une empreinte
fausse, ancienne ou un plan modifié après présentation sont refusés ; le chat ne peut pas approuver.
"""
import json

from tests.fake import tool_call
from tests.test_core import Base
from tests.test_v011_missions import scripted

PLAN = [{"role": "developer", "task": "écrire a.txt"}]


class TestPlanApproval(Base):
    def launch(self, steps=PLAN, **kw):
        self.fake.responder = scripted(steps, [tool_call("fs_write", {"path": "a.txt", "content": "x\n", "append": True})])
        return self.sys.orchestrator.run("Écris a.txt avec une ligne.", valider_plan=True, **kw)

    def tools(self, mid):
        return self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind IN ('tool','tool_intent')", (mid,))

    def test_plan_is_presented_before_any_action(self):
        r = self.launch()
        mid, v = r["mission_id"], r["plan"]
        self.assertEqual(r["status"], "suspended")
        self.assertEqual(self.tools(mid), [])                                  # aucun outil appelé
        self.assertFalse((self.sys.cfg.workspace / f"mission-{mid}" / "a.txt").exists())
        self.assertEqual(v["etapes"][0]["role"], "developer")
        self.assertIn("fs_write", v["etapes"][0]["outils_sensibles"])           # outil à effet signalé
        self.assertIn("write", v["etapes"][0]["droits"])
        self.assertTrue(v["sensible"])
        self.assertEqual(len(v["empreinte"]), 16)
        self.assertIn("approuver-plan", r["message"])

    def test_resume_without_approval_does_nothing(self):
        mid = self.launch()["mission_id"]
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "suspended")
        self.assertIsNotNone(r["plan"])
        self.assertEqual(self.tools(mid), [])
        r = self.sys.orchestrator.resume(mid, confirm=True)                    # --confirm (actions) n'approuve pas un plan
        self.assertEqual(r["status"], "suspended")
        self.assertEqual(self.tools(mid), [])

    def test_wrong_or_stale_fingerprint_is_refused(self):
        mid = self.launch()["mission_id"]
        with self.assertRaises(ValueError):
            self.sys.orchestrator.resume(mid, approve_plan="0" * 16)
        self.assertEqual(self.tools(mid), [])
        self.assertTrue(self.sys.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='plan_refused'", (mid,)))

    def test_plan_modified_after_presentation_is_not_approved(self):
        r = self.launch()
        mid, fp = r["mission_id"], r["plan"]["empreinte"]
        # quelqu'un (ou un bogue) élargit la liste blanche après la présentation : l'empreinte présentée ne la couvre plus
        row = self.sys.store.rows("SELECT id, data FROM events WHERE mission_id=? AND kind='mission_grant'", (mid,))[0]
        d = json.loads(row["data"])
        d["roles"]["developer"] = sorted(set(d["roles"]["developer"]) | {"net"})
        self.sys.store.execute("UPDATE events SET data=? WHERE id=?", (json.dumps(d), row["id"]))
        with self.assertRaises(ValueError):
            self.sys.orchestrator.resume(mid, approve_plan=fp)
        self.assertEqual(self.tools(mid), [])

    def test_approval_runs_the_mission_once(self):
        r = self.launch()
        mid, fp = r["mission_id"], r["plan"]["empreinte"]
        out = self.sys.orchestrator.resume(mid, approve_plan=fp, by="test")
        self.assertEqual(out["status"], "done")
        ws = self.sys.cfg.workspace / f"mission-{mid}"
        self.assertEqual((ws / "a.txt").read_text(), "x\n")
        ap = self.sys.store.rows("SELECT data, actor FROM events WHERE mission_id=? AND kind='plan_approved'", (mid,))
        self.assertEqual((json.loads(ap[0]["data"])["by"], ap[0]["actor"]), ("test", "human"))
        # rejouer l'approbation sur une mission finie : rien
        with self.assertRaises(ValueError):
            self.sys.orchestrator.resume(mid, approve_plan=fp)
        self.assertEqual((ws / "a.txt").read_text(), "x\n")

    def test_plan_without_sensitive_tool_is_not_stopped(self):
        self.sys.cfg.raw.setdefault("guardian", {}).setdefault("roles", {})["reviewer"] = ["read"]
        self.sys.cfg.raw["guardian"]["roles"]["security"] = ["read"]
        self.fake.responder = scripted([{"role": "security", "task": "relire"}], [])
        r = self.sys.orchestrator.run("Relis le projet sous l'angle sécurité.", valider_plan=True)
        self.assertEqual(r["status"], "done")
        ap = self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='plan_approved'", (r["mission_id"],))
        self.assertIn("automatique", json.loads(ap[0]["data"])["by"])

    def test_without_option_behaviour_is_unchanged(self):
        self.fake.responder = scripted(PLAN, [tool_call("fs_write", {"path": "a.txt", "content": "x\n"})])
        r = self.sys.orchestrator.run("Écris a.txt avec une ligne.")
        self.assertEqual(r["status"], "done")
        self.assertFalse(self.sys.store.rows("SELECT 1 FROM events WHERE kind='plan_pending'"))

    def test_config_switch_applies_to_every_mission(self):
        self.sys.cfg.raw.setdefault("missions", {})["plan_confirmation"] = True
        self.fake.responder = scripted(PLAN, [tool_call("fs_write", {"path": "a.txt", "content": "x\n"})])
        r = self.sys.orchestrator.run("Écris a.txt avec une ligne.")
        self.assertEqual(r["status"], "suspended")

    def test_cancel_while_waiting_for_approval(self):
        mid = self.launch()["mission_id"]
        self.assertEqual(self.sys.orchestrator.cancel(mid, "plan refusé par le propriétaire")["status"], "cancelled")
        with self.assertRaises(ValueError):
            self.sys.orchestrator.resume(mid, approve_plan="x")

    def test_web_detail_and_approval_checks(self):
        from fygo import webmissions as wm
        r = self.launch()
        mid, fp = r["mission_id"], r["plan"]["empreinte"]
        d = wm.detail(self.sys, mid)
        self.assertTrue(d["plan_approbation"]["en_attente"])
        self.assertEqual(d["suspension"]["cause"], "plan à approuver avant toute action")
        self.assertEqual(d["plan_etapes"][0]["etat"], "à venir")
        self.assertEqual(wm.resume_preview(self.sys, mid)["plan_a_approuver"]["empreinte"], fp)
        with self.assertRaises(ValueError):
            wm.approve_plan(self.sys, mid, fp, "APPROUVER 999", "test")          # confirmation d'une autre mission
        with self.assertRaises(ValueError):
            wm.approve_plan(self.sys, mid, "deadbeefdeadbeef", f"APPROUVER {mid}", "test")
        self.assertEqual(self.tools(mid), [])

    def test_history_lists_the_approval_events(self):
        r = self.launch()
        mid = r["mission_id"]
        self.sys.orchestrator.resume(mid, approve_plan=r["plan"]["empreinte"])
        kinds = [x["kind"] for x in self.sys.orchestrator.history(mid)["chronologie"]]
        self.assertLess(kinds.index("plan_pending"), kinds.index("plan_approved"))
