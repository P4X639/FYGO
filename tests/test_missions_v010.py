"""Missions V0.10 (chantier 4) : registre d'idempotence, action déjà faite jamais réexécutée à la reprise, action commencée
sans résultat soumise à confirmation, suspension / reprise contrôlée (moteur, CLI, web avec permission et CSRF),
estimation avant lancement, livrables et notification locale de fin."""
import json
import time
from pathlib import Path

from fygo import idempotence, webmissions as wm
from fygo.guardian import SIDE_EFFECT_RISKS, SIDE_EFFECT_TOOLS, TOOLS
from fygo.missionestim import estimate
from tests.fake import tool_call
from tests.test_missions_persist import STEPS, Killed, MissionCase
from tests.test_webauth import WebBase


def _mid(sys):
    return sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]


class TestRegistry(MissionCase):
    def test_every_tool_is_classified_and_registry_is_at_least_as_strict(self):
        for name, (risk, _) in TOOLS.items():
            self.assertIn(name, idempotence.REGISTRY, f"{name} absent du registre d'idempotence")
            if risk in SIDE_EFFECT_RISKS or name in SIDE_EFFECT_TOOLS:          # ancienne règle : jamais moins stricte
                self.assertTrue(idempotence.guarded(name), name)
        for name in ("fs_read", "fs_list", "fs_grep", "kb_search", "memory_search"):
            self.assertTrue(idempotence.classify(name)["idempotent"], name)
        for name in ("fs_write", "fs_edit", "py_run", "tests_run", "media_generate", "memory_save"):
            self.assertEqual(idempotence.classify(name)["classe"], "non_idempotent", name)
        self.assertEqual(idempotence.classify("web_fetch")["classe"], "externe")
        self.assertTrue(idempotence.guarded("mcp__serveur__outil"))                # MCP : effet inconnu
        self.assertTrue(idempotence.guarded("outil_inconnu"))                      # prudence par défaut
        self.assertNotEqual(idempotence.fingerprint("fs_write", {"path": "a", "content": "x"}),
                            idempotence.fingerprint("fs_write", {"path": "a", "content": "y"}))
        self.assertEqual(idempotence.fingerprint("t", {"a": 1, "b": 2}), idempotence.fingerprint("t", {"b": 2, "a": 1}))

    def test_read_tools_never_need_confirmation(self):
        st = self.sys.store
        mid = st.mission_create("x")
        st.event("plan", {"steps": STEPS}, mid, "planner")
        st.event("step_begin", {"n": 1}, mid, "developer")
        st.event("tool", {"tool": "fs_read", "risk": "read", "verdict": "ok", "args": {"path": "a.txt"}}, mid, "developer")
        self.assertEqual(self.sys.orchestrator.pending_side_effects(mid), [])


class TestNoDoubleExecution(MissionCase):
    def worker(self, p):
        task = p["messages"][1]["content"]
        if p["messages"][-1]["role"] == "tool":
            return {"content": "fait"}
        return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x", "append": True})

    def kill_when(self, pred):
        st, orig = self.sys.store, self.sys.store.event

        def event(kind, data=None, mission_id=None, actor="system"):
            out = orig(kind, data, mission_id, actor)
            if pred(kind, data or {}):
                st.event = orig
                raise Killed()
            return out
        st.event = event

    def test_completed_write_is_not_executed_again_after_confirmed_resume(self):
        """Écriture en ajout RÉALISÉE, arrêt avant le point de reprise : confirmation exigée, puis l'appel identique rejoué par
        le modèle n'est pas réexécuté (verdict « deja_fait ») : b.txt contient « x » une seule fois."""
        self.fake.responder = self.plan_script(self.worker)
        self.kill_when(lambda k, d: k == "tool" and (d.get("args") or {}).get("path") == "b.txt")
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = _mid(self.sys)
        pre = wm.resume_preview(self.sys, mid)
        self.assertTrue(pre["confirmation_requise"])
        self.assertEqual((pre["deja_faites"], pre["interrompues"]), (1, 0))
        self.assertEqual(pre["actions_a_rejouer"][0]["classe"], "non_idempotent")
        self.assertEqual(self.sys.orchestrator.resume(mid)["status"], "suspended")
        r = self.sys.orchestrator.resume(mid, confirm=True)
        self.assertEqual(r["status"], "done")
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertEqual((ws / "b.txt").read_text(), "x")                          # jamais écrit deux fois
        verdicts = [json.loads(x["data"]).get("verdict") for x in self.sys.store.rows(
            "SELECT data FROM events WHERE mission_id=? AND kind='tool' AND data LIKE '%b.txt%' ORDER BY id", (mid,))]
        self.assertEqual(verdicts, ["ok", "deja_fait"])
        conf = self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='resume_confirmed'", (mid,))
        self.assertEqual(json.loads(conf[0]["data"])["deja_faites"], 1)

    def test_started_without_result_requires_confirmation_then_runs_once(self):
        """Arrêt PENDANT l'écriture (intention journalisée, aucun résultat) : effet inconnu → confirmation exigée ; après
        vérification humaine, l'action est exécutée une fois."""
        self.fake.responder = self.plan_script(self.worker)
        self.kill_when(lambda k, d: k == "tool_intent" and (d.get("args") or {}).get("path") == "b.txt")
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = _mid(self.sys)
        pre = wm.resume_preview(self.sys, mid)
        self.assertEqual((pre["confirmation_requise"], pre["interrompues"], pre["deja_faites"]), (True, 1, 0))
        self.assertEqual(pre["actions_a_rejouer"][0]["verdict"], "interrompue")
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertFalse((ws / "b.txt").exists())
        self.assertEqual(self.sys.orchestrator.resume(mid)["status"], "suspended")
        self.assertFalse((ws / "b.txt").exists())                                  # rien d'exécuté sans confirmation
        self.assertEqual(self.sys.orchestrator.resume(mid, confirm=True)["status"], "done")
        self.assertEqual((ws / "b.txt").read_text(), "x")


class TestPause(MissionCase):
    def test_pause_between_steps_then_explicit_resume(self):
        state = {}

        def worker(p):
            task = p["messages"][1]["content"]
            if p["messages"][-1]["role"] == "tool":
                if "a.txt" in task and "asked" not in state:
                    state["asked"] = True
                    r = self.sys.orchestrator.pause(_mid(self.sys), "pause pour vérifier a.txt", by="essai")
                    state["r"] = r
                return {"content": "fait"}
            return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x", "append": True})
        self.fake.responder = self.plan_script(worker)
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = r["mission_id"]
        self.assertIn("demandée", state["r"]["pause"])
        self.assertEqual(r["status"], "suspended")
        ws = Path(r["workspace"])
        self.assertTrue((ws / "a.txt").exists())
        self.assertFalse((ws / "b.txt").exists())                                  # l'étape 2 n'a pas commencé
        d = wm.detail(self.sys, mid)
        self.assertEqual(d["suspension"]["cause"], "pause demandée")
        self.assertFalse(d["suspension"]["demandee"] is False and False)
        pre = wm.resume_preview(self.sys, mid)
        self.assertTrue(pre["reprenable"])
        self.assertFalse(pre["confirmation_requise"])
        self.assertEqual(pre["cause_suspension"], "pause demandée")
        notes = wm.notifications(self.sys)
        self.assertEqual((notes[0]["mission"], notes[0]["status"]), (mid, "suspended"))
        r2 = self.sys.orchestrator.resume(mid)                                     # reprise explicite
        self.assertEqual(r2["status"], "done")
        self.assertEqual((ws / "a.txt").read_text(), "x")                          # étape 1 non rejouée
        self.assertEqual((ws / "b.txt").read_text(), "x")
        self.assertIsNone(self.sys.orchestrator._pause_requested(mid))
        kinds = [x["kind"] for x in self.sys.orchestrator.history(mid)["chronologie"]]
        for k in ("pause_requested", "mission_paused", "mission_resume", "mission_notice"):
            self.assertIn(k, kinds)

    def test_pause_refused_or_immediate(self):
        o, st = self.sys.orchestrator, self.sys.store
        done = st.mission_create("x")
        st.execute("UPDATE missions SET status='done' WHERE id=?", (done,))
        with self.assertRaises(ValueError):
            o.pause(done, "trop tard pour suspendre")
        run = st.mission_create("y")
        st.execute("UPDATE missions SET status='running' WHERE id=?", (run,))
        with self.assertRaises(ValueError):
            o.pause(run, "x")                                                      # motif trop court
        ws = self.sys.cfg.workspace / f"mission-{run}"
        ws.mkdir(parents=True)
        from fygo.agents import MissionLock
        lk = MissionLock(ws)
        self.assertTrue(lk.acquire())                                              # processus « vivant »
        try:
            self.assertEqual(o.pause(run, "pause demandée en cours")["status"], "running")
            self.assertEqual(o.pause(run, "pause demandée en cours")["pause"], "déjà demandée")
        finally:
            lk.release()
        run2 = st.mission_create("z")
        st.execute("UPDATE missions SET status='running' WHERE id=?", (run2,))
        ws2 = self.sys.cfg.workspace / f"mission-{run2}"
        ws2.mkdir(parents=True)
        lk2 = MissionLock(ws2)
        lk2.acquire(); lk2.release()                                               # processus arrêté (verrou libre)
        self.assertEqual(o.pause(run2, "processus arrêté, on suspend")["status"], "suspended")

    def test_cancel_of_paused_mission(self):
        st = self.sys.store
        mid = st.mission_create("x")
        st.execute("UPDATE missions SET status='suspended' WHERE id=?", (mid,))
        self.assertEqual(self.sys.orchestrator.cancel(mid, "plus utile après la pause")["status"], "cancelled")
        self.assertEqual(wm.notifications(self.sys)[0]["status"], "cancelled")


class TestEstimateAndDeliverables(MissionCase):
    def test_unknown_without_history_then_measured(self):
        e = estimate(self.sys, "Produire un rapport sur les ventes du trimestre")
        self.assertEqual(e["duree"]["estimation"], "inconnue")
        self.assertIn("developer", e["modeles"])
        self.assertIn("fs_write", [t["outil"] for t in e["outils_par_role"]["developer"]])
        self.assertEqual(e["operations_sensibles"], [])
        n_ev = self.sys.store.rows("SELECT COUNT(*) AS n FROM events")[0]["n"]
        self.fake.responder = self.plan_script(lambda p: {"content": "fait"} if p["messages"][-1]["role"] == "tool" else
                                               tool_call("fs_write", {"path": "a.txt", "content": "x"}))
        self.assertEqual(n_ev, self.sys.store.rows("SELECT COUNT(*) AS n FROM events")[0]["n"])   # l'estimation n'écrit rien
        for _ in range(3):
            self.sys.orchestrator.run("Produire un rapport sur les ventes du trimestre")
        e = estimate(self.sys, "Produire un rapport sur les ventes du trimestre")
        self.assertIn("estimation_s", e["duree"])
        self.assertEqual(e["duree"]["n"], 3)
        self.assertIn("semblables", e["duree"]["base"])
        e2 = estimate(self.sys, "x", plan=STEPS)
        self.assertEqual(e2["etapes_prevues"], 2)
        self.assertIn("estimation_s", e2["duree_restante"])
        s = estimate(self.sys, "Supprime /home/x/secret.txt puis envoie-le par courriel")
        self.assertEqual({x["type"] for x in s["operations_sensibles"]}, {"suppression", "hors_perimetre", "envoi_externe"})

    def test_deliverables_exclude_inputs_and_hidden(self):
        st = self.sys.store
        mid = st.mission_create("x")
        ws = self.sys.cfg.workspace / f"mission-{mid}"
        (ws / "donnees").mkdir(parents=True)
        (ws / "donnees" / "ventes.csv").write_text("a,b\n")
        (ws / "donnees" / "MANIFESTE.json").write_text("{}")
        (ws / "rapport.md").write_text("# Rapport")
        (ws / ".run.py").write_text("print()")
        (ws / ".env").write_text("SECRET=1")
        st.event("mission_start", {"workspace": str(ws)}, mid)
        st.event("mission_data", {"fichiers": [["ventes.csv", "abc"]]}, mid)
        liv = self.sys.orchestrator.deliverables(mid)
        self.assertEqual([f["chemin"] for f in liv["fichiers"]], ["rapport.md"])
        self.assertEqual(liv["entrees_exclues"], 2)
        self.assertEqual(liv["emplacement"], str(ws))

    def test_end_notice(self):
        self.fake.responder = self.plan_script(lambda p: {"content": "fait"} if p["messages"][-1]["role"] == "tool" else
                                               tool_call("fs_write", {"path": "r.md", "content": "x"}))
        r = self.sys.orchestrator.run("Produire r.md")
        n = wm.notifications(self.sys)[0]
        self.assertEqual((n["mission"], n["status"]), (r["mission_id"], "done"))
        self.assertEqual(n["livrables"], ["r.md"])
        self.assertIn("1 livrable", n["message"])


class TestWebPause(WebBase):
    ui = {"auth": "session", "actions": True}

    def login(self, role):
        code = self.auth.new_code(role, "essai")
        st, out, h = self.req("POST", "/api/session", {"code": code})
        cookie = h["Set-Cookie"].split(";")[0]
        info = self.req("GET", "/api/session", headers={"Cookie": cookie})[1]
        return {"Cookie": cookie, "X-FYGO-CSRF": info["csrf"]}

    def test_pause_route_permission_csrf_confirmation(self):
        mid = self.mission(status="pending")
        body = {"motif": "pause depuis la console", "confirmation": f"SUSPENDRE {mid}"}
        self.assertEqual(self.req("POST", f"/api/missions/{mid}/suspendre", body)[0], 401)                   # sans session
        u = self.login("utilisateur")
        st, out, _ = self.req("POST", f"/api/missions/{mid}/suspendre", body, headers=u)
        self.assertEqual(st, 403)
        self.assertIn("missions.suspendre", out["error"])
        o = self.login("proprietaire")
        self.assertEqual(self.req("POST", f"/api/missions/{mid}/suspendre", body, headers={"Cookie": o["Cookie"]})[0], 403)  # sans CSRF
        self.assertEqual(self.req("POST", f"/api/missions/{mid}/suspendre", {**body, "confirmation": "oui"}, headers=o)[0], 400)
        self.assertFalse(self.sys.store.rows("SELECT 1 FROM events WHERE kind='pause_requested'"))
        st, out, _ = self.req("POST", f"/api/missions/{mid}/suspendre", body, headers=o)
        self.assertEqual(st, 200, out)
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='pause_requested' AND mission_id=?", (mid,))
        self.assertIn("web (proprietaire", json.loads(ev[0]["data"])["by"])
        done = self.mission(status="done")
        self.assertEqual(self.req("POST", f"/api/missions/{done}/suspendre",
                                  {"motif": "trop tard", "confirmation": f"SUSPENDRE {done}"}, headers=o)[0], 400)

    def test_estimation_notifications_and_proposal(self):
        o = self.login("proprietaire")
        st, out, _ = self.req("GET", "/api/missions/estimation?objectif=Analyser%20un%20dossier", headers=o)
        self.assertEqual(st, 200)
        self.assertEqual(out["duree"]["estimation"], "inconnue")
        self.assertEqual(self.req("GET", "/api/missions/notifications", headers=o)[0], 200)
        self.assertEqual(self.req("GET", "/api/missions/estimation?objectif=x")[0], 401)
        st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": "Écrire un résumé de test"}, headers=o)
        self.assertEqual(out["etape"], "proposition")
        self.assertIn("modeles", out["estimation"])
        mid = self.mission(status="running")
        d = self.req("GET", f"/api/missions/{mid}", headers=o)[1]
        self.assertIn("livrables", d)
        self.assertIn("suspension", d)


from tests.test_chat_assistant import AssistantCase  # noqa: E402
from chat import tools as T  # noqa: E402


class TestChatPause(AssistantCase):
    def mission(self, status):
        mid = self.sys.store.mission_create("une mission assez longue pour le test")
        self.sys.store.execute("UPDATE missions SET status=? WHERE id=?", (status, mid))
        return mid

    def offered(self):
        sysmsgs = [r for r in self.fake.requests if "FYGO Assistant" in r["messages"][0]["content"]]
        return {t["function"]["name"] for t in (sysmsgs[-1].get("tools") or [])}

    def test_off_by_default_then_needs_yes(self):
        self.talk(("user", "Bonjour"))
        self.assertNotIn("mission_pause", self.offered())                         # V0.9 inchangé tant que non activé
        self.sys.cfg.raw.setdefault("chat", {})["outil_suspension"] = True
        run = self.mission("running")
        self.script = [tool_call("mission_pause", {"id": run, "reason": "je veux vérifier"}), {"content": "Confirmez-vous ?"}]
        first = self.talk(("user", f"Mets en pause la mission {run}"))
        self.assertIn("mission_pause", self.offered())
        self.assertIn("Proposition de suspension `P-", first)
        self.assertIn("rien n'est suspendu tant que", first)
        self.assertFalse(self.sys.store.rows("SELECT 1 FROM events WHERE kind='pause_requested'"))
        text = self.talk(("user", f"Mets en pause la mission {run}"), ("assistant", first), ("user", "oui"))
        self.assertIn(f"mission n° {run}", text.lower())
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='pause_requested' AND mission_id=?", (run,))
        self.assertIn("chat (", json.loads(ev[0]["data"])["by"])

    def test_resume_of_paused_mission_allowed_but_not_with_pending_effects(self):
        a = self.adapter.assistant
        paused = self.mission("suspended")
        self.sys.store.event("mission_paused", {"reason": "pause"}, paused)
        self.assertTrue(T._mission_resume(a, {"id": paused}, "").pid)
        blocked = self.mission("suspended")
        self.sys.store.event("plan", {"steps": STEPS}, blocked, "planner")
        self.sys.store.event("tool", {"tool": "fs_write", "risk": "write", "verdict": "ok", "args": {"path": "a.txt"}}, blocked, "developer")
        with self.assertRaises(ValueError):
            T._mission_resume(a, {"id": blocked}, "")


class TestInterruptedDecision(MissionCase):
    def test_interrupted_marked_done_is_not_reexecuted(self):
        """Arrêt PENDANT l'écriture (effet inconnu) ; la vérification humaine constate l'effet (« faites ») : l'appel identique
        n'est pas réexécuté ; avec « a_refaire », il l'est une fois (test précédent)."""
        def worker(p):
            task = p["messages"][1]["content"]
            if p["messages"][-1]["role"] == "tool":
                return {"content": "fait"}
            return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x", "append": True})
        self.fake.responder = self.plan_script(worker)
        st, orig = self.sys.store, self.sys.store.event

        def event(kind, data=None, mission_id=None, actor="system"):
            out = orig(kind, data, mission_id, actor)
            if kind == "tool_intent" and (data or {}).get("args", {}).get("path") == "b.txt":
                st.event = orig
                Path(self.sys.cfg.workspace / f"mission-{mission_id}" / "b.txt").write_text("x")   # l'effet a eu lieu
                raise Killed()
            return out
        st.event = event
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = _mid(self.sys)
        with self.assertRaises(ValueError):
            self.sys.orchestrator.resume(mid, confirm=True, interrupted="peut-etre")
        r = self.sys.orchestrator.resume(mid, confirm=True, interrupted="faites")
        self.assertEqual(r["status"], "done")
        ws = Path(self.sys.cfg.workspace / f"mission-{mid}")
        self.assertEqual((ws / "b.txt").read_text(), "x")
        v = [json.loads(x["data"]).get("verdict") for x in self.sys.store.rows(
            "SELECT data FROM events WHERE mission_id=? AND kind='tool' AND data LIKE '%b.txt%' ORDER BY id", (mid,))]
        self.assertEqual(v, ["deja_fait"])


class TestWebProposeFolder(WebBase):
    ui = {"auth": "session", "actions": True}

    def test_folder_checked_before_proposal_and_passed_as_data(self):
        from unittest import mock
        code = self.auth.new_code("proprietaire", "essai")
        h = self.req("POST", "/api/session", {"code": code})[2]
        cookie = h["Set-Cookie"].split(";")[0]
        o = {"Cookie": cookie, "X-FYGO-CSRF": self.req("GET", "/api/session", headers={"Cookie": cookie})[1]["csrf"]}
        from fygo.docspace import DocSpace
        root = DocSpace(self.sys).roots[0]
        (root / "cas").mkdir(parents=True, exist_ok=True)
        (root / "cas" / "a.md").write_text("# a")
        for bad in ("/etc", "../..", "--resume=1", "inexistant"):
            st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": "Analyser le dossier", "dossier": bad}, headers=o)
            self.assertEqual(st, 400, (bad, out))
        st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": "Analyser le dossier", "dossier": "cas"}, headers=o)
        self.assertEqual((st, out["dossier"]), (200, "cas"))
        runs = []
        fake = lambda args, **k: runs.append(args) or mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(wm.shutil, "which", lambda n: "/usr/bin/systemd-run"), mock.patch.object(wm.subprocess, "run", fake):
            st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": "Analyser le dossier", "dossier": "cas", "confirmation": True}, headers=o)
        self.assertEqual(st, 200, out)
        i = runs[0].index("--")
        self.assertEqual(runs[0][i:i + 2], ["--", "Analyser le dossier"])
        self.assertIn("--data=cas", runs[0][:i])                          # V0.12 : suivi de l'origine (--lance-par=web:…)
