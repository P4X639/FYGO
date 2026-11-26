"""V0.11 — missions robustes (chantier A) : LLM simulé, moteur réel (fygo/agents.py, fygo/guardian.py).

A1. « étape exécutée » ≠ « résultat correct » : chaque nombre affirmé doit se retrouver dans une source indépendante de la
    rédaction (fygo/preuves.py), sinon « à vérifier » et jamais « terminée », quel que soit l'avis du relecteur.
A2. écriture atomique, fichier partiel jamais pris pour un livrable, annulation entre deux appels d'outil, détection de
    boucle, délai par étape, rapport final avec preuves (l'arrêt brutal réel par SIGKILL : tests/test_v011_sigkill.py).
A3. « compétences sans droits automatiques » : liste blanche par mission, contrôlée par le Guardian ; reprise après
    réduction des droits d'un rôle : les droits COURANTS s'appliquent.
"""
import json
import os
from decimal import Decimal
from pathlib import Path
from unittest import mock

from fygo import guardian as G
from fygo import preuves
from fygo.guardian import atomic_write, clean_partial, evidence_path
from tests.fake import tool_call
from tests.test_core import Base
from tests.test_missions_persist import Killed, MissionCase

GOAL = "Écris rapport.md qui donne le chiffre d'affaires total du fichier."


def scripted(steps_json, dev_calls, reviewer="VERDICT: OK — tout est correct"):
    """Planificateur → `steps_json` ; développeur → la suite `dev_calls` (une réponse par tour) ; relecteur → `reviewer`."""
    def script(p):
        sysmsg = p["messages"][0]["content"]
        if "planificateur" in sysmsg:
            return {"content": json.dumps(steps_json)}
        if "relecteur" in sysmsg:
            return {"content": reviewer}
        turn = sum(1 for m in p["messages"] if m["role"] == "tool")
        return dev_calls[turn] if turn < len(dev_calls) else {"content": "fait"}
    return script


DEV = [{"role": "developer", "task": "écrire rapport.md"}]


# --------------------------------------------------------------------------------------------------- A1
class TestClaimsUnit(Base):
    def test_extraction_ignores_ids_dates_cites_and_small_numbers(self):
        text = ("# 1. Rapport\n1. Le CA est de 12 345,67 € [ventes · doc.md #2/5].\n"
                "Mesuré le 2026-11-17 à 10:44 avec gpt-oss-20b (V0.10), trois points, voir https://x.org/a/77 et t42.csv.\n"
                "```\nx = 999\n```\nCroissance : 12,5 % ; 45 t/s ; 7 clients.")
        got = [c["nombre"] for c in preuves.claims(text)]
        self.assertEqual(got, ["12 345,67", "12,5 %", "45", "7"])

    def test_matching_precision_percent_and_thousands(self):
        c = lambda s: preuves.claims(f"Valeur : {s}.")[0]
        self.assertTrue(preuves._matches(c("12,3 kg"), Decimal("12.34")))          # arrondi à la précision écrite
        self.assertFalse(preuves._matches(c("12,4 kg"), Decimal("12.34")))
        self.assertTrue(preuves._matches(c("12,5 %"), Decimal("0.125")))           # proportion
        self.assertTrue(preuves._matches(c("1 234 €"), Decimal("1234")))
        self.assertFalse(preuves._matches(c("48 500 €"), Decimal("4850")))
        self.assertIn(Decimal("1234"), preuves.numbers_in("total : 1,234"))         # lecture anglaise retenue aussi


class TestClaimsInMissions(Base):
    """Rejeu du défaut V0.10 n° 1 : relecteur favorable, chiffre faux ou sans source → jamais « terminée »."""

    def run_mission(self, dev_calls, goal=GOAL):
        self.fake.responder = scripted(DEV, dev_calls)
        return self.sys.orchestrator.run(goal)

    def claims_event(self, mid):
        rows = self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='claims' ORDER BY id DESC LIMIT 1", (mid,))
        return json.loads(rows[0]["data"]) if rows else None

    def test_number_without_any_source_is_to_verify_even_if_reviewer_says_ok(self):
        r = self.run_mission([tool_call("fs_write", {"path": "rapport.md", "content": "Le chiffre d'affaires total est de 48 500 €."})])
        self.assertEqual(r["status"], "needs_review")
        self.assertTrue(r["review"]["reviewer_ok"])                                  # le relecteur, lui, acceptait
        cl = self.claims_event(r["mission_id"])
        self.assertEqual((cl["a_verifier"], cl["affirmations"][0]["statut"]), (1, "à vérifier"))
        self.assertIn("chiffres retrouvés", r["review"]["text"])

    def test_number_computed_by_a_tool_is_found(self):
        r = self.run_mission([tool_call("py_run", {"code": "print(sum([20000, 28500]))"}),
                              tool_call("fs_write", {"path": "rapport.md", "content": "Le chiffre d'affaires total est de 48 500 €."})])
        self.assertEqual(r["status"], "done", r["review"]["text"])
        cl = self.claims_event(r["mission_id"])
        self.assertEqual(cl["affirmations"][0]["statut"], "retrouvé")
        self.assertTrue(cl["affirmations"][0]["source"].startswith("py_run"))

    def test_wrong_number_next_to_a_real_computation_is_caught(self):
        """Le cas réel : le calcul existe (48 500) mais le livrable affirme autre chose (45 800)."""
        r = self.run_mission([tool_call("py_run", {"code": "print(48500)"}),
                              tool_call("fs_write", {"path": "rapport.md", "content": "Le chiffre d'affaires total est de 45 800 €."})])
        self.assertEqual(r["status"], "needs_review")
        self.assertEqual(self.claims_event(r["mission_id"])["affirmations"][0]["nombre"], "45 800")

    def test_rereading_its_own_file_is_not_a_source(self):
        r = self.run_mission([tool_call("fs_write", {"path": "notes.txt", "content": "total 48500"}),
                              tool_call("fs_read", {"path": "notes.txt"}),
                              tool_call("fs_grep", {"pattern": "48500"}),
                              tool_call("fs_write", {"path": "rapport.md", "content": "Le chiffre d'affaires total est de 48 500 €."})])
        self.assertEqual(r["status"], "needs_review")
        self.assertEqual(self.claims_event(r["mission_id"])["a_verifier"], 1)

    def test_input_data_and_goal_are_sources(self):
        def prepare(ws):
            (ws / "donnees").mkdir()
            (ws / "donnees" / "ventes.csv").write_text("mois;ca\njanvier;20000\nfévrier;28500\ntotal;48500\n")
            # V0.22 : l'entrée est DÉCLARÉE dans le manifeste, comme le fait DocSpace.stage ; une entrée non déclarée est
            # désormais refusée (contrôle « entrees », docs/V022-MISSIONS.md)
            return {"origine": "test", "fichiers": [{"fichier": "ventes.csv", "sha256": "0" * 64}]}
        self.fake.responder = scripted(DEV, [tool_call("fs_write", {"path": "rapport.md", "content":
                                                                    "Total : 48 500 €, sur un objectif de 50 000 €."})])
        r = self.sys.orchestrator.run(GOAL + " Objectif annuel : 50000 €.", prepare=prepare)
        self.assertEqual(r["status"], "done", r["review"]["text"])

    def test_full_outputs_are_kept_outside_the_workspace(self):
        """Le journal ne garde que 500 caractères d'une sortie : un nombre au-delà doit quand même être retrouvé."""
        r = self.run_mission([tool_call("py_run", {"code": "print('x' * 3000); print(77123)"}),
                              tool_call("fs_write", {"path": "rapport.md", "content": "Total : 77 123 €."})])
        self.assertEqual(r["status"], "done", r["review"]["text"])
        ws = Path(r["workspace"])
        ev = evidence_path(ws)
        self.assertTrue(ev.is_file())
        self.assertNotIn(ev.resolve().parent, [ws.resolve(), *ws.resolve().parents][:1])   # hors de l'espace de travail
        self.assertIn("REFUSÉ", self.sys.guardian.child(ws).call("developer", "fs_read", {"path": f"../.preuves/{ws.name}.jsonl"}))

    def test_claims_can_be_made_non_blocking_by_configuration(self):
        self.sys.cfg.raw.setdefault("missions", {})["claims_blocking"] = False
        r = self.run_mission([tool_call("fs_write", {"path": "rapport.md", "content": "Le total est de 48 500 €."})])
        self.assertEqual(r["status"], "done")                                        # signalé, non bloquant
        self.assertEqual(self.claims_event(r["mission_id"])["a_verifier"], 1)


# --------------------------------------------------------------------------------------------------- A2
class TestAtomicWrites(Base):
    def test_kill_during_write_leaves_previous_version_and_no_partial_deliverable(self):
        g = self.sys.guardian
        (g.ws / "a.txt").write_text("ancienne version complète")

        def killed(fd):
            raise Killed()                                   # arrêt brutal entre l'écriture des octets et le renommage
        with mock.patch.object(G.os, "fsync", killed):
            with self.assertRaises(Killed):
                g._t_fs_write("a.txt", "nouvelle version " * 1000)
        self.assertEqual((g.ws / "a.txt").read_text(), "ancienne version complète")
        # append coupé : même garantie (avant : ajout partiel en fin de fichier)
        with mock.patch.object(G.os, "fsync", killed):
            with self.assertRaises(Killed):
                g._t_fs_write("a.txt", " suite", append=True)
        self.assertEqual((g.ws / "a.txt").read_text(), "ancienne version complète")

    def test_leftover_temporary_files_are_hidden_reserved_and_cleaned(self):
        g = self.sys.guardian
        ws = g.ws / "mission-9"
        ws.mkdir()
        (ws / f"{G.TMP_PREFIX}rapport.md.123.456").write_text("moitié d'un rapp")     # ce que laisse un SIGKILL
        mid = self.sys.store.mission_create("x")
        self.sys.store.event("mission_start", {"workspace": str(ws)}, mid)
        self.assertEqual(self.sys.orchestrator.deliverables(mid)["fichiers"], [])
        self.assertIn("REFUSÉ", g.child(ws).call("developer", "fs_write", {"path": f"{G.TMP_PREFIX}x", "content": "y"}))
        self.assertEqual(clean_partial(ws), [f"{G.TMP_PREFIX}rapport.md.123.456"])
        self.assertEqual(list(ws.iterdir()), [])

    def test_atomic_write_append_and_size(self):
        p = self.sys.guardian.ws / "b.txt"
        self.assertEqual(atomic_write(p, "abc"), 3)
        self.assertEqual(atomic_write(p, "def", append=True), 6)
        self.assertEqual(p.read_text(), "abcdef")
        self.assertEqual([x.name for x in p.parent.iterdir() if x.name.startswith(G.TMP_PREFIX)], [])


class TestLoopTimeoutCancel(MissionCase):
    def test_identical_call_repeated_is_refused_then_step_fails(self):
        self.sys.cfg.raw.setdefault("missions", {})["max_repairs"] = 0
        self.fake.responder = scripted(DEV, [tool_call("fs_read", {"path": "x.txt"})] * 10)
        r = self.sys.orchestrator.run(GOAL)
        mid = r["mission_id"]
        self.assertEqual(r["status"], "needs_review")
        loops = [json.loads(x["data"]) for x in self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='loop_detected'", (mid,))]
        self.assertEqual([x["n"] for x in loops], [1, 2])
        executed = self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE mission_id=? AND kind='tool' AND actor='developer'", (mid,))[0]["n"]
        self.assertEqual(executed, 2)                                  # les appels 3 et 4 n'ont pas été exécutés
        self.assertIn("boucle détectée", r["review"]["text"] + str(self.sys.orchestrator.report(mid)["etapes"]) + r["result"])

    def test_rereading_after_a_change_is_not_a_loop(self):
        calls = []
        for i in range(3):
            calls += [tool_call("fs_read", {"path": "a.txt"}), tool_call("fs_write", {"path": "a.txt", "content": f"v{i}"})]
        self.fake.responder = scripted(DEV, calls)
        self.sys.cfg.raw["guardian"]["max_tool_calls_per_run"] = 20
        r = self.sys.orchestrator.run("Écris a.txt en trois versions successives.")
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE mission_id=? AND kind='loop_detected'",
                                             (r["mission_id"],))[0]["n"], 0)

    def test_step_deadline(self):
        self.sys.cfg.raw.setdefault("missions", {})["step_timeout_s"] = -1
        self.fake.responder = scripted(DEV, [tool_call("fs_write", {"path": "rapport.md", "content": "x"})])
        r = self.sys.orchestrator.run(GOAL)
        self.assertEqual(r["status"], "needs_review")
        self.assertTrue(self.sys.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='step_timeout'", (r["mission_id"],)))
        self.assertIn("en échec", json.dumps(self.sys.orchestrator.report(r["mission_id"])["etapes"], ensure_ascii=False))

    def test_cancel_is_applied_between_two_tool_calls_of_the_same_step(self):
        state = {}

        def dev(p):
            turn = sum(1 for m in p["messages"] if m["role"] == "tool")
            if turn == 0:
                return tool_call("fs_write", {"path": "a.txt", "content": "x"})
            if turn == 1:
                mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
                state["r"] = self.sys.orchestrator.cancel(mid, "annulation pendant l'étape")
                return tool_call("fs_write", {"path": "c.txt", "content": "ne doit pas exister"})
            return {"content": "fait"}
        self.fake.responder = self.plan_script(dev)
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
        self.assertEqual(r["status"], "cancelled")
        ws = Path(r["workspace"])
        self.assertTrue((ws / "a.txt").exists())
        self.assertFalse((ws / "c.txt").exists())                     # avant la V0.11 : écrit, l'annulation attendait l'étape 2

    def test_final_report_with_evidence(self):
        self.fake.responder = scripted(DEV, [tool_call("py_run", {"code": "print(48500)"}),
                                             tool_call("fs_write", {"path": "rapport.md", "content": "Total : 48 500 € et 3,2 % de hausse."})])
        r = self.sys.orchestrator.run(GOAL)
        base = Path(r["workspace"]).parent / f"mission-{r['mission_id']}-rapport"
        rep = json.loads(base.with_suffix(".json").read_text())
        self.assertEqual(rep["statut"], "needs_review")
        statuts = {a["nombre"]: a["statut"] for a in rep["affirmations_chiffrees"]["affirmations"]}
        self.assertEqual(statuts, {"48 500": "retrouvé", "3,2 %": "à vérifier"})
        md = base.with_suffix(".md").read_text()
        self.assertIn("| rapport.md | 3,2 % | à vérifier | — |", md)
        self.assertEqual(rep["livrables"][0]["chemin"], "rapport.md")
        self.assertIn("developer", rep["droits"]["roles"])


# --------------------------------------------------------------------------------------------------- A3
class TestMissionGrant(MissionCase):
    from tests.test_missions_persist import TestInterruption as _TI
    kill_when = _TI.kill_when
    def tools(self, mid, path=None):
        out = [json.loads(x["data"]) for x in self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='tool' ORDER BY id", (mid,))]
        return [d for d in out if path is None or d.get("args", {}).get("path") == path]

    def test_grant_contains_only_plan_roles_and_reviewer(self):
        self.fake.responder = self.plan_script(self.worker)
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt")
        gr = json.loads(self.sys.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='mission_grant'", (r["mission_id"],))[0]["data"])
        self.assertEqual(set(gr["roles"]), {"developer", "reviewer"})
        self.assertEqual(r["status"], "done")
        g = self.sys.guardian.child(r["workspace"])
        g.grant = {"roles": gr["roles"], "bases": gr["bases"]}
        self.sys.cfg.raw["guardian"]["roles"]["analyst"] = ["read", "write", "exec"]
        out = g.call("analyst", "fs_write", {"path": "z.txt", "content": "x"}, r["mission_id"])    # rôle hors du plan
        self.assertIn("REFUSÉ", out)
        self.assertFalse((Path(r["workspace"]) / "z.txt").exists())

    def worker(self, p):
        task = p["messages"][1]["content"]
        if p["messages"][-1]["role"] == "tool":
            return {"content": "fait"}
        return tool_call("fs_write", {"path": "b.txt" if "b.txt" in task else "a.txt", "content": "x", "append": True})

    def test_explicit_rights_restrict_the_plan(self):
        self.fake.responder = self.plan_script(self.worker)
        r = self.sys.orchestrator.run("Produire a.txt puis b.txt", droits=["read"])
        self.assertEqual(r["status"], "needs_review")
        self.assertTrue(all(d["verdict"] == "denied" for d in self.tools(r["mission_id"])))
        self.assertFalse((Path(r["workspace"]) / "a.txt").exists())

    def test_resume_after_rights_reduction_uses_current_rights(self):
        self.fake.responder = self.plan_script(self.worker)
        self.kill_when(lambda k, d: k == "step" and d.get("n") == 1)
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
        self.sys.cfg.raw["guardian"]["roles"]["developer"] = ["read"]                 # le propriétaire réduit le rôle
        r = self.sys.orchestrator.resume(mid)
        b = self.tools(mid, "b.txt")
        self.assertEqual([d["verdict"] for d in b], ["denied"])
        self.assertIn("permission « write »", b[0]["output"])
        self.assertFalse((Path(r["workspace"]) / "b.txt").exists())

    def test_rights_added_after_creation_are_not_granted_on_resume(self):
        def worker(p):
            if p["messages"][-1]["role"] == "tool":
                return {"content": "fait"}
            if "b.txt" in p["messages"][1]["content"]:
                return tool_call("web_fetch", {"url": "https://example.org/"})
            return tool_call("fs_write", {"path": "a.txt", "content": "x"})
        self.fake.responder = self.plan_script(worker)
        self.kill_when(lambda k, d: k == "step" and d.get("n") == 1)
        with self.assertRaises(Killed):
            self.sys.orchestrator.run("Produire a.txt puis b.txt")
        mid = self.sys.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"]
        self.sys.cfg.raw["guardian"]["roles"]["developer"].append("net")             # droit ajouté APRÈS la création
        with mock.patch("urllib.request.build_opener", side_effect=AssertionError("aucune requête ne doit partir")):
            self.sys.orchestrator.resume(mid)
        net = [d for d in self.tools(mid) if d["tool"] == "web_fetch"]
        self.assertEqual(len(net), 1)
        self.assertIn("permission « net »", net[0]["output"])

    def test_research_only_plan_gets_no_write_through_repair(self):
        def script(p):
            sysmsg = p["messages"][0]["content"]
            if "planificateur" in sysmsg:
                return {"content": json.dumps([{"role": "researcher", "task": "chercher"}])}
            if "relecteur" in sysmsg:
                return {"content": "VERDICT: KO — incomplet"}
            if "développeur" in sysmsg:
                return tool_call("fs_write", {"path": "x.txt", "content": "réparation"}) if p["messages"][-1]["role"] != "tool" else {"content": "fait"}
            return {"content": "rien trouvé"}
        self.fake.responder = script
        r = self.sys.orchestrator.run("Cherche des informations sur le sujet donné.")
        self.assertEqual(r["status"], "needs_review")
        self.assertTrue(self.sys.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='repair_skipped'", (r["mission_id"],)))
        self.assertFalse((Path(r["workspace"]) / "x.txt").exists())

    def test_bases_grant_never_widens_role_access(self):
        class KB:
            def names(self):
                return ["publique", "privee", "rh"]
        g = self.sys.guardian.child(self.sys.cfg.workspace / "mission-77")
        g.knowledge = KB()
        self.sys.cfg.raw["knowledge"] = {"access": {"researcher": ["publique", "privee"]}}
        g.grant = {"roles": {"researcher": ["kb"]}, "bases": ["publique", "rh"]}
        self.assertEqual(g.kb_allowed("researcher"), ["publique"])                     # rh : accordée mais pas au rôle
        g.grant = {"roles": {"researcher": ["kb"]}, "bases": ["*"]}
        self.assertEqual(g.kb_allowed("researcher"), ["publique", "privee"])

    def test_old_mission_without_grant_gets_one_from_its_plan_on_resume(self):
        st = self.sys.store
        mid = st.mission_create("Produire a.txt puis b.txt")
        ws = self.sys.cfg.workspace / f"mission-{mid}"
        st.event("mission_start", {"goal": "Produire a.txt puis b.txt", "workspace": str(ws)}, mid)
        st.event("plan", {"steps": [{"role": "developer", "task": "écrire a.txt"}, {"role": "developer", "task": "écrire b.txt"}]}, mid, "planner")
        self.fake.responder = self.plan_script(self.worker)
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "done")
        gr = json.loads(st.rows("SELECT data FROM events WHERE mission_id=? AND kind='mission_grant'", (mid,))[0]["data"])
        self.assertIn("antérieure", gr["origine"])
