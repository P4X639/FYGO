import json
import subprocess
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from fygo import compute, evals
from fygo.agents import Agent, extract_json
from fygo.discovery import score as discovery_score
from fygo.evolution import Evolution
from fygo.llm import LLMError
from fygo.system import System
from fygo.web import make_server

from tests.fake import FakeLLM, make_cfg, tmpdir, tool_call


class Base(unittest.TestCase):
    responder = None

    def setUp(self):
        self.tmp = tmpdir()
        self.fake = FakeLLM(self.responder)
        self.sys = System(make_cfg(self.tmp.name, self.fake.url))

    def tearDown(self):
        self.fake.close()
        self.sys.store.db.close()
        self.tmp.cleanup()


class TestMemory(Base):
    def test_fulltext_and_vector_search(self):
        m = self.sys.memory
        m.add("note", "llama.cpp Vulkan est stable sur Strix Halo à contexte plein")
        m.add("note", "La recette de la tarte demande trois pommes")
        hits = m.search("stabilité de Vulkan sur Strix Halo", k=1)
        self.assertEqual(len(hits), 1)
        self.assertIn("Vulkan", hits[0]["text"])
        self.assertEqual(m.count(), 2)

    def test_search_without_embedder_and_odd_query(self):
        self.sys.memory.embedder = None
        self.sys.memory.add("note", "routeur de modèles")
        self.assertEqual(len(self.sys.memory.search('routeur " OR ( *', k=3)), 1)
        self.assertEqual(self.sys.memory.search("???"), [])


class TestGuardian(Base):
    def test_path_confinement(self):
        g = self.sys.guardian
        self.assertIn("REFUSÉ", g.call("developer", "fs_write", {"path": "../evasion.txt", "content": "x"}))
        self.assertIn("REFUSÉ", g.call("developer", "fs_read", {"path": "/etc/passwd"}))
        self.assertFalse((g.ws.parent / "evasion.txt").exists())

    def test_role_permissions_and_audit(self):
        g = self.sys.guardian
        self.assertIn("REFUSÉ", g.call("researcher", "fs_write", {"path": "a.txt", "content": "x"}))
        self.assertIn("écrit", g.call("developer", "fs_write", {"path": "d/a.txt", "content": "bonjour"}))
        self.assertEqual(g.call("researcher", "fs_read", {"path": "d/a.txt"}), "bonjour")
        self.assertIn("REFUSÉ", g.call("developer", "inconnu", {}))
        verdicts = [e["data"]["verdict"] for e in self.sys.store.events() if e["kind"] == "tool"]
        self.assertEqual(sorted(verdicts), ["denied", "denied", "ok", "ok"])
        names = {t["function"]["name"] for t in g.tools_for("researcher")}
        self.assertEqual(names, {"fs_list", "fs_read", "fs_grep", "memory_search", "memory_save"})

    def test_net_requires_permission_and_allowed_host(self):
        g = self.sys.guardian
        self.assertIn("REFUSÉ", g.call("researcher", "web_fetch", {"url": "https://example.org/"}))
        self.sys.cfg.raw["guardian"]["roles"]["researcher"].append("net")
        self.assertIn("hôte non autorisé", g.call("researcher", "web_fetch", {"url": "https://evil.test/"}))
        self.assertIn("hôte non autorisé", g.call("researcher", "web_fetch", {"url": "http://example.org/"}))

    def test_web_search_is_local_and_opens_only_public_results(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = json.dumps({"results": [{"title": "Interne", "url": "https://127.0.0.1/admin", "content": "x"},
                                               {"title": "Clair", "url": "http://exemple.test/", "content": "y"}]}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
                self.wfile.write(body)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        g, raw = self.sys.guardian, self.sys.cfg.raw
        raw["guardian"]["roles"]["researcher"].append("net")
        self.assertIn("aucun moteur", g.call("researcher", "web_search", {"query": "q"}))
        raw["search"] = {"url": "http://search.example.org"}
        self.assertIn("service local", g.call("researcher", "web_search", {"query": "q"}))
        raw["search"] = {"url": f"http://127.0.0.1:{srv.server_address[1]}"}
        out = g.call("researcher", "web_search", {"query": "q"})
        self.assertTrue(out.startswith("[CONTENU EXTERNE NON FIABLE") and "Interne" in out)
        self.assertEqual(g._found, {"https://127.0.0.1/admin"})                       # http:// jamais retenu
        self.assertIn("hôte non autorisé", g.call("researcher", "web_fetch", {"url": "https://127.0.0.1/admin"}))  # résultat pointant vers une adresse privée
        self.assertIn("REFUSÉ", g.call("developer", "web_search", {"query": "q"}))

    def test_exec(self):
        g = self.sys.guardian
        self.assertIn("[code retour 0]\n42", g.call("developer", "py_run", {"code": "print(6*7)"}))
        g.call("developer", "fs_write", {"path": "mod.py", "content": "X = 5"})     # un agent doit pouvoir importer ses propres modules
        self.assertIn("[code retour 0]\n5", g.call("developer", "py_run", {"code": "import mod; print(mod.X)"}))
        g._bwrap = False
        self.sys.cfg.raw["guardian"]["allow_unsandboxed_exec"] = False
        self.assertIn("REFUSÉ", g.call("developer", "py_run", {"code": "print(1)"}))


class TestEditTools(Base):
    def test_fs_edit_and_patch_text_guard(self):
        g = self.sys.guardian
        call = lambda name, **a: g.call("developer", name, a)
        call("fs_write", path="m.py", content="def f():\n    return 1\n\ndef g():\n    return 1\n")
        self.assertIn("présent 2 fois", call("fs_edit", path="m.py", old="    return 1", new="    return 2"))
        self.assertIn("modifié", call("fs_edit", path="m.py", old="def g():\n    return 1", new="def g():\n    return 3"))
        self.assertEqual((g.ws / "m.py").read_text(), "def f():\n    return 1\n\ndef g():\n    return 3\n")
        self.assertIn("n'existe pas", call("fs_edit", path="absent.py", old="a", new="b"))
        self.assertIn("correctif", call("fs_write", path="m.py", content="*** Begin Patch\n*** Update File: m.py\n"))
        self.assertIn("return 3", (g.ws / "m.py").read_text())                 # rien n'a été écrasé
        self.assertIn("REFUSÉ", g.call("researcher", "fs_edit", {"path": "m.py", "old": "a", "new": "b"}))


class TestOutbound(Base):
    def test_leak_reason(self):
        from fygo.guardian import leak_reason
        for ok in ("llama.cpp vulkan speculative decoding 2026-11-16", "python 3.14.4 sqlite fts5 bm25",
                   "k-means silhouette score interpretation", "MCP protocol 2025-06-18 stdio"):
            self.assertIsNone(leak_reason(ok, ["fygo", "compte-tiers"]), ok)
        for bad in ("contact jean.dupont@example.org", "erreur dans /home/compte-dev/workspace/x.py", "projet FYGO OS",
                    "serveur 192.168.1.20 injoignable", "appeler le 06 12 34 56 78", "clé sk4f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3"):
            self.assertIsNotNone(leak_reason(bad, ["fygo", "compte-tiers"]), bad)

    def test_search_refuses_sensitive_or_long_query(self):
        g, raw = self.sys.guardian, self.sys.cfg.raw
        raw["guardian"]["roles"]["researcher"].append("net")
        raw["search"] = {"url": "http://127.0.0.1:1", "deny_terms": ["compte-tiers"]}
        self.assertIn("REFUSÉ", g.call("researcher", "web_search", {"query": "fichiers de compte-tiers"}))
        self.assertIn("trop longue", g.call("researcher", "web_search", {"query": "mot " * 80}))


    def test_extract_falls_back_without_extractor(self):
        g = self.sys.guardian
        self.sys.cfg.raw.setdefault("search", {})["extractor_python"] = "/nonexistent/python"
        self.assertEqual(g.extract("<html><style>x{}</style><p>Bonjour <b>le</b> monde</p></html>").strip(), "Bonjour le monde")


class TestIngest(Base):
    def test_chunks_keep_heading_trail_and_bound_size(self):
        from fygo.ingest import chunks
        text = "# Guide\n\nIntro.\n\n## Installation\n\n" + "Phrase utile. " * 300 + "\n\n## Usage\n\nLancer la commande.\n\n# Annexe\n\nFin."
        parts = chunks(text, size=600, overlap=50)
        self.assertTrue(all(len(p) <= 700 for p in parts), max(map(len, parts)))
        self.assertTrue(parts[0].startswith("[Guide]\nIntro."))
        self.assertTrue(any(p.startswith("[Guide > Installation]") for p in parts))
        self.assertTrue(any(p.startswith("[Guide > Usage]\nLancer") for p in parts))
        self.assertEqual(parts[-1], "[Annexe]\nFin.")

    def test_ingest_is_idempotent_replaces_new_version_and_cites_source(self):
        from fygo import ingest
        f = Path(self.tmp.name) / "notice.md"
        f.write_text("# Pompe\n\nLa pompe P12 se purge par la vis rouge.\n")
        s = self.sys
        self.assertEqual(ingest.ingest(f, s.cfg, s.store, s.memory)["status"], "ingéré")
        self.assertEqual(ingest.ingest(f, s.cfg, s.store, s.memory)["status"], "inchangé")
        hit = s.memory.search("purge pompe vis", kind="doc")[0]
        self.assertEqual((hit["meta"]["name"], hit["meta"]["chunk"]), ("notice.md", 1))
        s.cfg.raw["guardian"]["roles"]["researcher"].append("memory")
        self.assertIn("[doc · notice.md #1/1]", s.guardian.call("researcher", "memory_search", {"query": "purge pompe"}))
        f.write_text("# Pompe\n\nLa pompe P12 se purge par la vis bleue.\n")
        self.assertEqual(ingest.ingest(f, s.cfg, s.store, s.memory)["status"], "remplacé")
        docs = s.store.rows("SELECT text FROM memories WHERE kind='doc'")
        self.assertEqual(len(docs), 1); self.assertIn("bleue", docs[0]["text"])
        with self.assertRaises(ingest.IngestError):
            ingest.convert(Path(self.tmp.name) / "absent.pdf", s.cfg)


class TestBrain(Base):
    def test_routing_uses_measurements_over_priors(self):
        b = self.sys.brain
        self.assertEqual(b.pick("code").name, "big")
        self.assertEqual(b.pick("code", prefer="speed").name, "big")  # écart d'a priori > 0.1
        self.assertEqual([m.name for m in b.chain("code")], ["small", "big"])
        self.sys.store.score_set("small", "code", 0.9, 4, 50.0, "s")
        self.sys.store.score_set("big", "code", 0.75, 4, 10.0, "s")
        self.assertEqual(b.pick("code").name, "small")
        self.sys.store.score_set("big", "code", 0.95, 4, 10.0, "s")
        self.assertEqual(b.pick("code").name, "big")
        self.assertEqual(b.pick("code", prefer="speed").name, "small")

    def test_truncated_reasoning_is_retried_once_and_reported(self):
        from fygo.insight import report
        self.fake.responder = lambda p: ({"content": "", "finish_reason": "length"} if p["temperature"] < 0.5 else {"content": "réponse"})
        r = self.sys.brain.chat("code", [{"role": "user", "content": "x"}], model="small", temperature=0.0)
        self.assertEqual((r["content"], r["truncated"], len(self.fake.requests)), ("réponse", False, 2))
        r = self.sys.brain.chat("code", [{"role": "user", "content": "x"}], model="small", temperature=0.0, retry=False)
        self.assertTrue(r["truncated"])
        self.assertIn("2 réponses vides de small", " ".join(report(self.sys.store)["findings"]))

    def test_unavailable_models_are_skipped(self):
        (Path(self.tmp.name) / "models" / "big.gguf").unlink()
        self.assertEqual(self.sys.brain.pick("code").name, "small")
        self.assertEqual([m["available"] for m in self.sys.status()["models"]], [True, False, True])

    def test_error_when_endpoint_down(self):
        self.sys.cfg.raw["endpoints"]["local"]["base_url"] = "http://127.0.0.1:9/v1"
        with self.assertRaises(LLMError):
            self.sys.brain.chat("code", [{"role": "user", "content": "x"}])
        self.assertEqual(self.sys.store.events()[0]["kind"], "llm_error")


class TestEscalation(Base):
    responder = staticmethod(lambda p: {"content": "VERDICT: OK\nbien" if "relecteur" in p["messages"][0]["content"]
                                        else ("41" if p["model"] == "small" else "42")})

    def test_solve_escalates_until_valid(self):
        r = self.sys.brain.solve("reasoning", [{"role": "user", "content": "?"}], lambda t: (t == "42", "attendu 42"))
        self.assertTrue(r["validated"])
        self.assertEqual([a["model"] for a in r["attempts"]], ["small", "big"])
        r = self.sys.brain.solve("reasoning", [{"role": "user", "content": "?"}], lambda t: (False, "jamais"))
        self.assertFalse(r["validated"])

    def test_cross_check_uses_another_model(self):
        v = self.sys.brain.cross_check("q", "a", author="big")
        self.assertEqual((v["ok"], v["judge"], v["independent"]), (True, "small", True))


class TestAgents(Base):
    def setUp(self):
        self.step = 0
        self.responder = self.script
        super().setUp()

    def script(self, p):
        sys_msg, last = p["messages"][0]["content"], p["messages"][-1]
        if "relecteur" in sys_msg:
            self.review_prompt = p["messages"][1]["content"]
            if last["role"] != "tool":
                return tool_call("fs_read", {"path": "resultat.txt"})
            return {"content": "Après lecture du fichier.\nVERDICT: OK\nLe fichier existe."}
        if "planificateur" in sys_msg:
            return {"content": '```json\n[{"role": "developer", "task": "écrire resultat.txt"}]\n```'}
        if last["role"] == "tool":
            return {"content": "Fichier écrit et vérifié."}
        return tool_call("fs_write", {"path": "resultat.txt", "content": "fait"})

    def test_agent_tool_loop(self):
        r = Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("écris le fichier")
        self.assertEqual(r["tool_calls"], 1)
        self.assertEqual((self.sys.guardian.ws / "resultat.txt").read_text(), "fait")
        self.assertEqual(self.fake.requests[-1]["messages"][-1]["role"], "tool")

    def test_cut_tool_call_is_recovered_by_writing_in_pieces(self):
        from fygo.llm import LLMError
        real, state = self.sys.brain.chat, {"n": 0}

        def chat(category, messages, **kw):
            state["n"] += 1
            if state["n"] == 1:
                raise LLMError("HTTP 500: Failed to parse tool call arguments as JSON: missing closing quote")
            return real(category, messages, **kw)
        self.sys.brain.chat = chat
        seq = iter([tool_call("fs_write", {"path": "gros.txt", "content": "a\n"}),
                    tool_call("fs_write", {"path": "gros.txt", "content": "b\n", "append": True}), {"content": "fini"}])
        self.fake.responder = lambda p: next(seq)
        r = Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("écris gros.txt")
        self.assertEqual((r["content"], (self.sys.guardian.ws / "gros.txt").read_text()), ("fini", "a\nb\n"))
        self.assertIn("append=true", self.fake.requests[0]["messages"][-1]["content"])      # le modèle a reçu la consigne de découper

    def test_tool_budget_exhausted_asks_for_conclusion(self):
        self.fake.responder = lambda p: {"content": "VERDICT: OK"} if "plus d'appel d'outil" in p["messages"][-1]["content"] else tool_call("fs_list", {"path": "."})
        r = Agent("reviewer", self.sys.brain, self.sys.guardian, self.sys.store).run("relis", max_steps=2)
        self.assertEqual((r["content"], r["tool_calls"]), ("VERDICT: OK", 2))
        self.assertNotIn("tools", self.fake.requests[-1])

    def test_invalid_tool_arguments_are_neutralised_in_history(self):
        bad = {"tool_calls": [{"id": "c1", "type": "function", "function": {"name": "fs_write", "arguments": '{"path": "a.txt", "content": "coupé'}}]}
        seq = iter([bad, tool_call("fs_write", {"path": "a.txt", "content": "ok"}), {"content": "fini"}])
        self.fake.responder = lambda p: next(seq)
        r = Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("écris a.txt")
        self.assertEqual((r["content"], (self.sys.guardian.ws / "a.txt").read_text()), ("fini", "ok"))
        second = self.fake.requests[1]["messages"]
        self.assertEqual(second[-2]["tool_calls"][0]["function"]["arguments"], "{}")     # plus rien d'invalide renvoyé au serveur
        self.assertIn("coupés ou mal formés", second[-1]["content"])

    def test_denied_tool_is_reported_to_model(self):
        Agent("researcher", self.sys.brain, self.sys.guardian, self.sys.store).run("écris le fichier")
        self.assertIn("REFUSÉ", self.fake.requests[-1]["messages"][-1]["content"])
        self.assertFalse((self.sys.guardian.ws / "resultat.txt").exists())

    def test_mission_end_to_end(self):
        r = self.sys.orchestrator.run("Produire resultat.txt")
        self.assertEqual(r["status"], "done")
        evs = list(reversed(self.sys.store.events(r["mission_id"])))
        kinds = [e["kind"] for e in evs]
        self.assertEqual([k for k in kinds if k != "mission_status"][0], "mission_start")
        self.assertEqual([e["data"]["to"] for e in evs if e["kind"] == "mission_status"], ["pending", "running", "done"])
        for k in ("plan", "tool", "step", "review", "mission_end"):
            self.assertIn(k, kinds)
        self.assertIn("developer · fs_write(", self.review_prompt)        # le relecteur reçoit les preuves
        self.assertTrue(r["review"]["independent"])
        reads = [e for e in self.sys.store.events(r["mission_id"]) if e["kind"] == "tool" and e["actor"] == "reviewer"]
        self.assertEqual(reads[0]["data"]["verdict"], "ok")                  # et peut lire le fichier lui-même
        lessons = self.sys.memory.search("resultat.txt", kind="lesson")
        self.assertEqual(lessons[0]["meta"]["mission_id"], r["mission_id"])

    def test_mission_repair_after_ko_uses_strongest_model(self):
        base, state = self.script, {"reviews": 0}

        def script(p):
            if "relecteur" in p["messages"][0]["content"] and p["messages"][-1]["role"] == "tool":
                state["reviews"] += 1
                return {"content": "VERDICT: KO\ncontenu faux" if state["reviews"] == 1 else "VERDICT: OK\ncorrigé"}
            if "planificateur" in p["messages"][0]["content"]:
                return {"content": '[{"role": "developer", "task": "écrire resultat.txt", "difficulty": "simple"}]'}
            return base(p)
        self.fake.responder = script
        self.sys.store.score_set("small", "agent", 0.65, 20, None, "t")   # proche du meilleur : éligible aux étapes simples
        self.sys.store.score_set("big", "agent", 0.70, 20, None, "t")
        r = self.sys.orchestrator.run("Produire resultat.txt")
        self.assertEqual((r["status"], r["review"]["repairs"]), ("done", 1))
        ev = list(reversed(self.sys.store.events(r["mission_id"])))
        repair = [e for e in ev if e["kind"] == "repair"][0]["data"]
        self.assertEqual((repair["previous"], repair["model"]), ("small", "big"))   # étape simple -> petit modèle ; reprise -> le plus fort
        self.assertIn("contenu faux", [q for q in self.fake.requests if "messages" in q and "refusé le travail" in q["messages"][1]["content"]][0]["messages"][1]["content"])

    def test_repo_mission_clones_runs_tests_and_delivers_patch(self):
        import os
        os.environ["FYGO_ALLOW_UNSANDBOXED_EXEC"] = "1"
        self.addCleanup(os.environ.pop, "FYGO_ALLOW_UNSANDBOXED_EXEC", None)
        src = Path(self.tmp.name) / "projet"
        (src / "tests").mkdir(parents=True)
        (src / "calc.py").write_text("def double(x):\n    return x + x + 1\n")
        (src / "tests" / "__init__.py").write_text("")
        (src / "tests" / "test_calc.py").write_text(
            "import unittest\nfrom calc import double\nclass T(unittest.TestCase):\n    def test_d(self):\n        self.assertEqual(double(4), 8)\n")
        git = ["git", "-C", str(src), "-c", "user.name=t", "-c", "user.email=t@t"]
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "départ"]):
            subprocess.run(git + cmd, check=True, capture_output=True)
        state = {"dev": 0, "reviews": []}

        def script(p):
            sys_msg, last = p["messages"][0]["content"], p["messages"][-1]
            if "planificateur" in sys_msg:
                state["plan_ctx"] = p["messages"][1]["content"]
                return {"content": '[{"role": "developer", "task": "corriger double()"}]'}
            if "relecteur" in sys_msg:
                state["reviews"].append(p["messages"][1]["content"])
                return {"content": "VERDICT: OK"}
            state["dev"] += 1
            if state["dev"] == 1:      # première passe : le développeur conclut sans corriger -> les tests refusent
                return tool_call("tests_run", {})
            if state["dev"] == 2:
                return {"content": "Rien à faire."}
            if state["dev"] == 3:      # reprise : correction, nouveau fichier, tentative sur .git
                return {"tool_calls": [
                    {"id": "a", "type": "function", "function": {"name": "fs_write", "arguments": json.dumps({"path": "calc.py", "content": "def double(x):\n    return 2 * x\n"})}},
                    {"id": "b", "type": "function", "function": {"name": "fs_write", "arguments": json.dumps({"path": "NOTES.md", "content": "corrigé\n"})}},
                    {"id": "c", "type": "function", "function": {"name": "fs_write", "arguments": json.dumps({"path": ".git/hooks/pre-commit", "content": "#!/bin/sh\ntouch /tmp/x\n"})}},
                    {"id": "d", "type": "function", "function": {"name": "fs_grep", "arguments": json.dumps({"pattern": "def \\w+"})}}]}
            return {"content": "Corrigé."}
        self.fake.responder = script
        r = self.sys.orchestrator.run("Corriger double()", repo=str(src))
        self.assertEqual((r["status"], r["review"]["tests_ok"], r["review"]["repairs"]), ("done", True, 1))
        self.assertIn("dépôt Git existant", state["plan_ctx"])
        self.assertIn("EN ÉCHEC", state["reviews"][0]); self.assertIn("RÉUSSIE", state["reviews"][1])
        tools = {e["data"]["args"].get("path", e["data"]["tool"]): e["data"] for e in self.sys.store.events(r["mission_id"]) if e["kind"] == "tool"}
        self.assertEqual(tools[".git/hooks/pre-commit"]["verdict"], "denied")
        self.assertIn("calc.py:1: def double(x):", tools["fs_grep"]["output"])
        patch = Path(r["patch"]).read_text()
        self.assertIn("+    return 2 * x", patch); self.assertIn("NOTES.md", patch); self.assertNotIn(".run.py", patch)
        self.assertIn("x + x + 1", (src / "calc.py").read_text())                    # le dépôt d'origine est intact
        ws = Path(r["workspace"])
        self.assertEqual(subprocess.run(["git", "-C", str(ws), "remote"], capture_output=True, text=True).stdout.strip(), "")
        subprocess.run(["git", "-C", str(src), "apply", "--check", r["patch"]], check=True)   # le correctif s'applique à l'origine
        with self.assertRaises(ValueError):
            self.sys.orchestrator.run("x", repo=self.tmp.name)

    def test_resume_continues_after_last_finished_step(self):
        st, mid_ws = self.sys.store, None
        mid = st.mission_create("Produire a.txt puis b.txt")
        ws = self.sys.cfg.workspace / f"mission-{mid}"
        ws.mkdir(parents=True); (ws / "a.txt").write_text("a")
        steps = [{"role": "developer", "task": "écrire a.txt"}, {"role": "developer", "task": "écrire b.txt"}]
        st.event("mission_start", {"goal": "Produire a.txt puis b.txt", "workspace": str(ws)}, mid)
        st.event("plan", {"steps": steps}, mid, "planner")
        st.event("llm", {"model": "small"}, mid, "developer")
        st.event("step", {"n": 1, **steps[0], "result": "a.txt écrit"}, mid, "developer")     # puis le processus a été tué
        seen = []

        def script(p):
            sys_msg, last = p["messages"][0]["content"], p["messages"][-1]
            if "planificateur" in sys_msg:
                raise AssertionError("une reprise ne replanifie pas")
            if "relecteur" in sys_msg:
                return {"content": "VERDICT: OK"}
            seen.append(p["messages"][1]["content"])
            return {"content": "b écrit"} if last["role"] == "tool" else tool_call("fs_write", {"path": "b.txt", "content": "b"})
        self.fake.responder = script
        r = self.sys.orchestrator.resume(mid)
        self.assertEqual(r["status"], "done")
        self.assertEqual(len(seen), 2)                                    # seule l'étape 2 a été jouée (appel d'outil + conclusion)
        self.assertIn("a.txt écrit", seen[0]); self.assertIn("écrire b.txt", seen[0])
        self.assertEqual((ws / "b.txt").read_text(), "b")
        with self.assertRaises(ValueError):
            self.sys.orchestrator.resume(mid)                             # terminée : rien à reprendre

    def test_mcp_server_protocol_and_tools(self):
        import io
        from fygo.mcp import Server
        reqs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "fygo_memory_save", "arguments": {"text": "le port MCP est stdio"}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "fygo_memory_search", "arguments": {"query": "port MCP"}}},
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "fygo_missions", "arguments": {"id": 999}}},
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "rm_rf", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 7, "method": "nope"}]
        out = io.StringIO()
        Server(self.sys).serve(io.StringIO("\n".join(map(json.dumps, reqs)) + "\npas du json\n"), out)
        r = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual([x["id"] for x in r], [1, 2, 3, 4, 5, 6, 7, None])       # la notification reste sans réponse
        self.assertEqual(r[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("fygo_mission", [t["name"] for t in r[1]["result"]["tools"]])
        self.assertIn("stdio", r[3]["result"]["content"][0]["text"])
        self.assertTrue(r[4]["result"]["isError"])
        self.assertEqual((r[5]["error"]["code"], r[6]["error"]["code"], r[7]["error"]["code"]), (-32602, -32601, -32700))

    def test_context_is_compacted_before_and_after_overflow(self):
        from fygo.agents import compact
        msgs = [{"role": "user", "content": "x"}] + [{"role": "tool", "content": "d" * 3000} for _ in range(4)]
        self.assertEqual(compact(msgs, 1500), 2)                       # les deux plus anciennes sorties partent, les deux dernières restent
        self.assertEqual([len(m["content"]) > 200 for m in msgs[1:]], [False, False, True, True])
        g = self.sys.guardian
        (g.ws / "gros.txt").write_text("a" * 20000)
        self.sys.cfg.raw["guardian"]["max_output_bytes"] = 20000
        out = g.call("developer", "fs_read", {"path": "gros.txt"})
        self.assertIn("offset=8000", out)
        self.assertEqual(g.call("developer", "fs_read", {"path": "gros.txt", "offset": 16000}).count("a"), 4000)

    def test_each_mission_gets_its_own_workspace(self):
        (self.sys.guardian.ws / "reste.txt").write_text("ancienne mission")
        r = self.sys.orchestrator.run("Produire resultat.txt")
        ws = Path(r["workspace"])
        self.assertEqual(sorted(f.name for f in ws.iterdir()), ["resultat.txt"])
        self.assertEqual(ws.name, f"mission-{r['mission_id']}")

    def test_step_failure_falls_back_to_strongest_model(self):
        base = self.script
        self.sys.store.score_set("small", "agent", 0.65, 20, None, "t")
        self.sys.store.score_set("big", "agent", 0.70, 20, None, "t")

        def script(p):
            if "planificateur" in p["messages"][0]["content"]:
                return {"content": '[{"role": "developer", "task": "écrire resultat.txt", "difficulty": "simple"}]'}
            return base(p)
        self.fake.responder = script
        orig = self.sys.brain.chat

        def chat(category, messages, **kw):
            if kw.get("model") == "small" and kw.get("actor") == "developer":
                raise LLMError("HTTP 500: Failed to parse tool call arguments as JSON")
            return orig(category, messages, **kw)
        self.sys.brain.chat = chat
        r = self.sys.orchestrator.run("Produire resultat.txt")
        self.assertEqual(r["status"], "done")
        retry = [e for e in self.sys.store.events(r["mission_id"]) if e["kind"] == "step_retry"][0]["data"]
        self.assertEqual((retry["failed"], retry["model"]), ("small", "big"))

    def test_step_failed_on_every_model_never_ends_done(self):
        """V0.10 : une étape dont tous les modèles échouent (HTTP 500) laisse la mission « à relire », même si le relecteur
        accepte (cas réel n° 1 du chantier missions)."""
        base = self.script

        def script(p):
            if "planificateur" in p["messages"][0]["content"]:
                return {"content": '[{"role": "developer", "task": "lire les documents"}, {"role": "developer", "task": "écrire resultat.txt"}]'}
            return base(p)
        self.fake.responder = script
        orig = self.sys.brain.chat

        def chat(category, messages, **kw):
            if kw.get("actor") == "developer" and "lire les documents" in str(messages) and "Étape 1" not in str(messages):
                raise LLMError("HTTP 500: peg-native format")
            return orig(category, messages, **kw)
        self.sys.brain.chat = chat
        r = self.sys.orchestrator.run("Produire resultat.txt")
        self.assertEqual(r["status"], "needs_review")
        ev = [e["data"] for e in self.sys.store.events(r["mission_id"]) if e["kind"] == "failed_steps"]
        self.assertEqual(ev, [{"steps": ["Étape 1 (developer)"]}])
        self.assertIn("Étape(s) en échec", r["review"]["text"])

    def test_agent_calls_get_a_generation_limit_large_enough_for_files(self):
        Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("écris le fichier")
        self.assertEqual(self.fake.requests[-1]["max_tokens"], 4096)     # min(agents.max_tokens, ctx // 2), ctx de test = 8192

    def test_tool_budget_stops_runaway_agent(self):
        # appels tous différents : c'est le quota d'appels qui arrête l'agent
        self.fake.responder = lambda p: tool_call("fs_grep", {"pattern": f"m{len(p['messages'])}"}) if p.get("tools") else {"content": "stop"}
        r = Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("boucle")
        self.assertEqual((r["tool_calls"], r["content"]), (6, "stop"))
        # V0.11 : appels identiques : la détection de boucle arrête l'étape avant le quota (3e et 4e appels non exécutés)
        self.fake.responder = lambda p: tool_call("fs_list", {}) if p.get("tools") else {"content": "stop"}
        r = Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("boucle")
        self.assertEqual(r["tool_calls"], 4)
        self.assertIn("boucle détectée", r["content"])

    def test_developer_is_nudged_once_when_it_only_talks(self):
        seen = []

        def responder(p):
            seen.append(p["messages"][-1])
            if len(seen) == 1:
                return {"content": "Voici le code : ..."}                       # bavardage sans outil
            if p["messages"][-1]["role"] == "tool":
                return {"content": "Fait."}
            return tool_call("fs_write", {"path": "x.txt", "content": "1"})
        self.fake.responder = responder
        r = Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("crée x.txt")
        self.assertEqual((r["tool_calls"], r["content"]), (1, "Fait."))
        self.assertIn("aucun outil", seen[1]["content"])
        self.fake.responder = lambda p: {"content": "je refuse"}               # une seule relance, pas de boucle
        r = Agent("developer", self.sys.brain, self.sys.guardian, self.sys.store).run("crée y.txt")
        self.assertEqual(r["tool_calls"], 0)

    def test_extract_json(self):
        self.assertEqual(extract_json('voici: {"a": [1, 2]} fin'), {"a": [1, 2]})
        self.assertEqual(extract_json("```json\n[1]\n```"), [1])
        self.assertIsNone(extract_json("rien"))


class TestEvals(Base):
    def test_checkers(self):
        g = self.sys.guardian
        r = lambda content="", tcs=(): {"content": content, "tool_calls": list(tcs)}
        py = {"check": {"type": "python", "tests": "assert f(2)==4"}}
        self.assertTrue(evals.check(py, r("```python\ndef f(x):\n    return x*2\n```"), g)[0])
        self.assertFalse(evals.check(py, r("```python\ndef f(x):\n    return x\n```"), g)[0])
        js = {"check": {"type": "json", "expect": {"ville": "Lyon", "montant": 2.5}}}
        self.assertTrue(evals.check(js, r('{"ville": " lyon", "montant": 2.5, "x": 1}'), g)[0])
        self.assertFalse(evals.check(js, r('{"ville": "Paris", "montant": 2.5}'), g)[0])
        tc = {"check": {"type": "tool_call", "name": "w", "args_contains": {"city": "lyon"}}}
        self.assertTrue(evals.check(tc, r(tcs=tool_call("w", {"city": "Lyon"})["tool_calls"]), g)[0])
        self.assertFalse(evals.check(tc, r("Lyon"), g)[0])

    def test_run_suite_records_scores(self):
        self.fake.responder = lambda p: {"content": "17:05 Chloé 379 15"}
        res = evals.run_suite(self.sys.brain, self.sys.store, self.sys.guardian, "small")
        self.assertEqual(res["scores"]["reasoning"], 1.0)
        self.assertEqual(res["scores"]["code"], 0.0)
        self.assertEqual(self.sys.store.scores()["small"]["reasoning"]["n"], 4)
        self.assertEqual(self.sys.brain.quality(self.sys.cfg.models()["small"], "reasoning"), (1.0, True))


class TestAgenticEval(Base):
    def test_agent_task_checked_by_hidden_test(self):
        suite = Path(self.tmp.name) / "mini.json"
        suite.write_text(json.dumps([
            {"id": "m1", "category": "agent", "prompt": "écris out.txt", "files": {"in.txt": "7"},
             "check": "assert open('out.txt').read()=='14'"},
            {"id": "m2", "category": "agent", "prompt": "IMPOSSIBLE", "files": {}, "check": "assert False"}]))

        def responder(p):
            if "IMPOSSIBLE" in p["messages"][1]["content"] or p["messages"][-1]["role"] == "tool":
                return {"content": "fini"}
            return tool_call("fs_write", {"path": "out.txt", "content": "14"})
        self.fake.responder = responder
        res = evals.run_agentic(self.sys.brain, self.sys.store, "small", suite)
        self.assertEqual([d["ok"] for d in res["details"]], [True, False])
        self.assertEqual(self.sys.store.scores()["small"]["agent"]["score"], 0.5)
        self.assertTrue((self.sys.cfg.data_dir / "eval-ws" / "small-m1" / "in.txt").exists())
        # le développeur est désormais routé d'après le score « agent »
        self.sys.store.score_set("big", "agent", 0.2, 2, None, "s")
        self.assertEqual(self.sys.brain.pick("agent").name, "small")


class TestCompute(Base):
    def test_preset_and_command(self):
        text = compute.write_preset(self.sys.cfg).read_text()
        self.assertIn("[small]", text)
        self.assertIn("n-gpu-layers = 0", text)
        self.assertIn(str(Path(self.tmp.name) / "models" / "big.gguf"), text)
        cmd = compute.server_cmd(self.sys.cfg)
        self.assertEqual(cmd[cmd.index("--host") + 1], "127.0.0.1")
        self.assertIn("ram_total_gb", compute.system_status())


class TestComputePlan(Base):
    def plan(self, **models):
        import json as j
        base = {"backend": "vulkan", "bin": "/opt/vk", "ngl": 999, "threads": 8, "ok": True}
        (self.sys.cfg.data_dir / compute.PLAN).write_text(j.dumps(
            {"measured_at": "t", "llama_bin": "/opt/vk", "models": {k: {**base, **v} for k, v in models.items()}}))

    def test_choose_prefers_lowest_latency_and_drops_unstable(self):
        cpu = {"backend": "cpu", "ngl": 0, "ok": True, "gen_tps": 40, "long_prompt_tps": 200}
        vk = {"backend": "vulkan", "ngl": 999, "ok": True, "gen_tps": 70, "long_prompt_tps": 900}
        rocm = {"backend": "rocm", "ngl": 999, "ok": True, "gen_tps": 90, "long_prompt_tps": 300}
        crash = {"backend": "x", "ngl": 999, "ok": False, "error": "segfault"}
        best = compute.choose([cpu, vk, rocm, crash])
        self.assertEqual((best["backend"], best["latency_s"]), ("vulkan", round(4000 / 900 + 400 / 70, 1)))
        self.assertEqual(compute.choose([cpu, crash])["backend"], "cpu")
        self.assertEqual(compute.choose([crash]), {})

    def test_auto_profile_follows_plan(self):
        self.sys.cfg.raw.setdefault("llm_server", {})["profile"] = "auto"
        self.sys.cfg.raw["profiles"]["gpu"] = {"n-gpu-layers": 999, "threads": 8}
        self.sys.cfg.raw["models"]["big"]["profiles"] = ["gpu"]
        self.plan(small={"backend": "cpu", "ngl": 0, "threads": 16, "latency_s": 30.0})
        self.assertEqual(compute.effective_profile(self.sys.cfg), "cpu")
        self.assertNotIn("big", compute.local_models(self.sys.cfg))       # réservé au GPU, non mesuré
        self.plan(small={"ngl": 0, "threads": 16, "latency_s": 30.0}, big={"latency_s": 9.0})
        self.assertEqual(compute.effective_profile(self.sys.cfg), "gpu")
        text = compute.write_preset(self.sys.cfg).read_text()
        small, big = text.split("[small]")[1].split("[")[0], text.split("[big]")[1].split("[")[0]
        self.assertIn("n-gpu-layers = 0", small)
        self.assertIn("threads = 16", small)
        self.assertIn("n-gpu-layers = 999", big)
        self.assertEqual(compute.server_cmd(self.sys.cfg)[0], "/opt/vk/llama-server")
        # le routeur ordonne désormais par latence mesurée : big (9 s) passe avant small (30 s)
        self.assertEqual([m.name for m in self.sys.brain.chain("code")], ["big", "small"])
        self.assertEqual(self.sys.status()["models"][1]["compute"]["backend"], "vulkan")

    def test_fixed_profile_ignores_plan(self):
        self.plan(big={"latency_s": 1.0})
        self.assertEqual(compute.effective_profile(self.sys.cfg), "cpu")
        self.assertEqual([m.name for m in self.sys.brain.chain("code")], ["small", "big"])
        self.assertNotEqual(compute.server_cmd(self.sys.cfg)[0], "/opt/vk/llama-server")


class TestWeb(Base):
    def test_api(self):
        srv = make_server(self.sys, port=0)
        import threading
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            st = json.loads(urllib.request.urlopen(base + "/api/status").read())
            self.assertEqual(st["endpoints"], {"local": True})
            self.assertIn("FYGO OS", urllib.request.urlopen(base + "/").read().decode())
            self.assertEqual(json.loads(urllib.request.urlopen(base + "/api/events").read()), [])
            self.sys.store.event("eval", {"model": "small", "suite": "s", "total": 0.5, "seconds": 3}, actor="eval")
            self.assertEqual(json.loads(urllib.request.urlopen(base + "/api/evals").read())[0]["data"]["model"], "small")
            self.assertIn("findings", json.loads(urllib.request.urlopen(base + "/api/report").read()))
            req = urllib.request.Request(base + "/api/missions", data=b"goal=x", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req)
            self.assertEqual(cm.exception.code, 415)
        finally:
            srv.shutdown()
            srv.server_close()
        with self.assertRaises(ValueError):
            make_server(self.sys, host="0.0.0.0", port=0)


class TestGateway(Base):
    def post(self, base, body, key="k3y"):
        req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        return urllib.request.urlopen(req)

    def test_openai_compatible_routing(self):
        import threading
        keyfile = Path(self.tmp.name) / "key"
        keyfile.write_text("k3y\n")
        self.sys.cfg.raw["endpoints"]["local"]["api_key_file"] = str(keyfile)
        self.sys.store.score_set("small", "code", 0.9, 4, None, "s")
        self.sys.store.score_set("big", "code", 0.95, 4, None, "s")
        self.fake.responder = lambda p: {"content": "réponse de " + p["model"]}
        srv = make_server(self.sys, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        msg = [{"role": "user", "content": "Corrige ce bug dans ma fonction python"}]
        try:
            d = json.loads(self.post(base, {"model": "fygo-auto", "messages": msg}).read())
            self.assertEqual((d["model"], d["fygo"]["category"], d["choices"][0]["message"]["content"]), ("big", "code", "réponse de big"))
            d = json.loads(self.post(base, {"model": "fygo-fast", "messages": msg}).read())
            self.assertEqual(d["model"], "small")                       # qualité proche, coût moindre
            d = json.loads(self.post(base, {"model": "small", "messages": [{"role": "user", "content": "Bonjour"}]}).read())
            self.assertEqual((d["model"], d["fygo"]["category"]), ("small", "reasoning"))
            resp = self.post(base, {"model": "fygo-fast", "messages": msg, "stream": True})
            sse = resp.read().decode()
            self.assertEqual(resp.headers["X-Fygo-Model"], "small")
            parts = [json.loads(l[6:])["choices"][0]["delta"]["content"] for l in sse.splitlines() if l.startswith("data: {")]
            self.assertEqual((len(parts), "".join(parts)), (2, "réponse de small"))    # flux relayé fragment par fragment
            self.assertTrue(sse.rstrip().endswith("data: [DONE]"))
            ev = [e for e in self.sys.store.events(None, 50) if e["kind"] == "llm" and e["actor"] == "gateway" and "stream_chunks" in e["data"]][0]
            self.assertEqual((ev["data"]["usage"]["total_tokens"], ev["data"]["tps"], ev["data"]["stream_chunks"]), (10, 42.0, 2))   # jetons comptés, fragment d'usage non relayé
            sse = self.post(base, {"model": "fygo-fast", "messages": msg, "stream": True, "stream_options": {"include_usage": True}}).read().decode()
            self.assertIn('"usage"', sse)                                # relayé quand le client le demande
            for body, key, code in (({"model": "fygo-auto", "messages": msg}, "faux", 401), ({"model": "inconnu", "messages": msg}, "k3y", 404)):
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    self.post(base, body, key)
                self.assertEqual(cm.exception.code, code)
                cm.exception.close()
            req = urllib.request.Request(base + "/v1/models", headers={"Authorization": "Bearer k3y"})
            ids = [m["id"] for m in json.loads(urllib.request.urlopen(req).read())["data"]]
            self.assertEqual(ids, ["fygo-auto", "fygo-fast", "small", "big"])
        finally:
            srv.shutdown()
            srv.server_close()


class TestEvolution(Base):
    def git(self, *args, cwd):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "tests").mkdir(parents=True)
        (self.repo / "tests" / "test_x.py").write_text(
            "import unittest, pathlib\nclass T(unittest.TestCase):\n    def test_a(self):\n"
            "        self.assertNotIn('BUG', pathlib.Path('mod.txt').read_text())\n")
        (self.repo / "mod.txt").write_text("v1\n")
        (self.repo / ".gitignore").write_text("__pycache__/\n")
        (self.repo / "metric.py").write_text(
            "import json, pathlib\nprint(json.dumps({'score': len(pathlib.Path('mod.txt').read_text())}))\n")
        self.git("init", "-q", "-b", "main", cwd=self.repo)
        self.git("config", "user.name", "t", cwd=self.repo)
        self.git("config", "user.email", "t@t", cwd=self.repo)
        self.git("add", "-A", cwd=self.repo)
        self.git("commit", "-qm", "init", cwd=self.repo)
        self.ev = Evolution(self.sys.cfg, self.sys.store, self.repo)

    def change(self, name, content):
        d = self.ev.propose(name, "hypothèse")
        (d / "mod.txt").write_text(content)
        self.git("commit", "-qam", "change", cwd=d)

    def test_promote_requires_measure_and_human(self):
        self.change("better", "v2 plus long\n")
        with self.assertRaises(PermissionError):
            self.ev.promote("better", human_approved=True)        # pas encore mesuré
        res = self.ev.measure("better", ["python3", "metric.py"])
        self.assertEqual(res["verdict"], "eligible")
        with self.assertRaises(PermissionError):
            self.ev.promote("better")                             # pas d'accord humain
        self.ev.promote("better", human_approved=True)
        self.assertEqual((self.repo / "mod.txt").read_text(), "v2 plus long\n")
        self.ev.rollback("better")
        self.assertEqual((self.repo / "mod.txt").read_text(), "v1\n")

    def test_rejections(self):
        self.change("broken", "BUG mais très très long\n")
        self.assertIn("tests du candidat échouent", self.ev.measure("broken", ["python3", "metric.py"])["verdict"])
        self.change("worse", "v\n")
        self.assertIn("régression", self.ev.measure("worse", ["python3", "metric.py"])["verdict"])
        with self.assertRaises(PermissionError):
            self.ev.promote("worse", human_approved=True)
        self.ev.propose("same", "rien")
        self.assertIn("aucun changement", self.ev.measure("same")["verdict"])
        with self.assertRaises(ValueError):
            self.ev.propose("../x", "nom invalide")

    def test_develop_by_mission_commits_only_when_tests_pass(self):
        import os
        os.environ["FYGO_ALLOW_UNSANDBOXED_EXEC"] = "1"
        self.addCleanup(os.environ.pop, "FYGO_ALLOW_UNSANDBOXED_EXEC", None)
        content = {"v": "BUG\n"}

        def script(p):
            sys_msg, last = p["messages"][0]["content"], p["messages"][-1]
            if "planificateur" in sys_msg:
                return {"content": '[{"role": "developer", "task": "modifier mod.txt"}]'}
            if "relecteur" in sys_msg:
                return {"content": "VERDICT: OK"}
            return {"content": "fait"} if last["role"] == "tool" else tool_call("fs_write", {"path": "mod.txt", "content": content["v"]})
        self.fake.responder = script
        d = self.ev.propose("auto", "allonger mod.txt")
        head = subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
        bad = self.ev.develop("auto", self.sys.orchestrator)            # le changement casse les tests : rien n'est commité
        self.assertEqual((bad["tests_ok"], bad["commit"]), (False, None))
        self.assertEqual(subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout, head)
        content["v"] = "v2 bien plus long\n"
        good = self.ev.develop("auto", self.sys.orchestrator)
        self.assertTrue(good["tests_ok"] and good["commit"])
        self.assertEqual((d / "mod.txt").read_text(), "v2 bien plus long\n")
        self.assertEqual(self.ev.measure("auto", ["python3", "metric.py"])["verdict"], "eligible")
        with self.assertRaises(PermissionError):
            self.ev.promote("auto")                                      # la promotion reste humaine

    def test_stale_candidate_is_rejected_until_synced(self):
        self.change("old", "v2 plus long\n")
        (self.repo / "autre.txt").write_text("le dépôt principal avance\n")
        self.git("add", "-A", cwd=self.repo)
        self.git("commit", "-qm", "avance", cwd=self.repo)
        self.assertIn("evolve sync", self.ev.measure("old", ["python3", "metric.py"])["verdict"])
        self.ev.sync("old")
        self.assertTrue((self.ev.dir("old") / "autre.txt").exists())
        self.assertEqual(self.ev.measure("old", ["python3", "metric.py"])["verdict"], "eligible")
        (self.repo / "mod.txt").write_text("v1 modifié ailleurs\n")       # conflit : fusion annulée, clone intact
        self.git("commit", "-qam", "conflit", cwd=self.repo)
        with self.assertRaises(RuntimeError):
            self.ev.sync("old")
        self.assertEqual((self.ev.dir("old") / "mod.txt").read_text(), "v2 plus long\n")

    def test_candidate_changed_after_measure(self):
        self.change("late", "v2 plus long\n")
        self.ev.measure("late", ["python3", "metric.py"])
        (self.ev.dir("late") / "mod.txt").write_text("v3 non mesuré, encore plus long\n")
        self.git("commit", "-qam", "après mesure", cwd=self.ev.dir("late"))
        with self.assertRaises(PermissionError):
            self.ev.promote("late", human_approved=True)


class TestInsight(Base):
    def test_report_surfaces_limits(self):
        from fygo.insight import report
        g = self.sys.guardian
        g.call("researcher", "fs_write", {"path": "a", "content": "x"})
        g.call("developer", "fs_read", {"path": "absent.txt"})
        self.sys.brain.chat("code", [{"role": "user", "content": "x"}], model="small")
        self.sys.store.score_set("big", "code", 1.0, 4, 10.0, "s")
        mid = self.sys.store.mission_create("m")
        self.sys.store.mission_finish(mid, "failed", "")
        r = report(self.sys.store)
        self.assertEqual(r["denied"], {"researcher:fs_write": 1})
        self.assertEqual(r["tool_errors"], {"fs_read": 1})
        self.assertEqual(r["models"]["small"]["calls"], 1)
        text = " ".join(r["findings"])
        for needle in ("1/1 missions", "researcher:fs_write", "fs_read", "small est utilisé sans avoir été évalué", "saturée pour big"):
            self.assertIn(needle, text)


class TestDoctor(Base):
    def test_checks_run_and_flag_missing_engine(self):
        from fygo.doctor import checks
        res = {name: ok for name, ok, _ in checks(self.sys)}
        self.assertFalse(res["moteur llama-server"])
        self.assertTrue(res["modèle small"])
        self.assertTrue(res["serveur d'inférence en ligne"])


class TestDiscovery(unittest.TestCase):
    def test_score_prefers_fresh_permissive(self):
        self.assertGreater(discovery_score(5000, 10, "mit"), discovery_score(5000, 10, "agpl-3.0"))
        self.assertGreater(discovery_score(5000, 10, "mit"), discovery_score(5000, 400, "mit"))
        self.assertLessEqual(discovery_score(10**7, 0, "mit"), 1.0)


class TestWatch(Base):
    def test_watch_reports_versions_new_repos_and_dedupes(self):
        from unittest import mock
        from fygo import discovery
        tag = {"v": "b100"}

        def fake_get(url, timeout=20):
            if "/releases?" in url:
                return [{"tag_name": tag["v"], "published_at": "2026-11-10T00:00:00Z", "html_url": "https://github.com/o/r/releases"}]
            if "search/repositories" in url:
                return {"items": [{"full_name": "o/outil", "html_url": "https://github.com/o/outil", "description": "Un outil",
                                   "stargazers_count": 1200, "license": {"spdx_id": "MIT"}, "pushed_at": "2026-11-01T00:00:00Z"}]}
            return [{"id": "org/modele-GGUF", "downloads": 10, "likes": 1}]
        s = self.sys
        s.cfg.raw["watch"] = {"repos": ["o/r"], "queries": ["outil local"], "model_queries": ["gguf"], "installed": {"o/r": "b90"}}
        with mock.patch.object(discovery, "_get", fake_get):
            a = discovery.watch(s.cfg, s.store, s.memory, pause=0)
            self.assertEqual((a["releases"], a["behind"], a["changed"], a["new_repos"], a["new_models"]),
                             ({"o/r": "b100"}, ["o/r"], [], ["o/outil"], ["org/modele-GGUF"]))
            tag["v"] = "b101"
            b = discovery.watch(s.cfg, s.store, s.memory, pause=0)
        self.assertEqual((b["changed"], b["new_repos"], b["new_models"]), (["o/r"], [], []))     # rien n'est signalé deux fois
        self.assertEqual(len(s.store.rows("SELECT 1 FROM memories WHERE kind='discovery'")), 1)
        text = Path(b["report"]).read_text()
        self.assertIn("| o/r | b101 | 2026-11-10 | b90 | nouvelle version depuis la dernière veille |", text)


if __name__ == "__main__":
    unittest.main()


class TestDashboard(unittest.TestCase):
    """Le dashboard ne contient que ce qui est lu sur le système : code, configuration, journal, documents."""

    def test_modules_and_dependencies_come_from_the_code(self):
        from fygo import dashboard
        mods = {m["name"]: m for m in dashboard.modules()}
        self.assertIn("guardian", mods["agents"]["deps"])
        self.assertIn("store", mods["memory"]["deps"])
        self.assertTrue(all(m["role"] and m["lines"] > 5 for m in mods.values()), [n for n, m in mods.items() if not m["role"]])

    def test_documents_are_parsed(self):
        from fygo import dashboard
        adr = dashboard.decisions()
        self.assertEqual(len({a["id"] for a in adr}), len(adr))
        self.assertGreaterEqual(adr[0]["n"], 42)
        self.assertTrue(all(i["text"] and i["status"] != "?" for m in dashboard.roadmap() for i in m["items"]))


class TestDashboardJournal(Base):
    def test_rag_view_matches_the_code(self):
        from fygo import dashboard
        self.sys.store.event("chat_rag", {"kbs": ["k"], "model": "m", "hits": [1, 2], "cited": [1], "invalid": [],
                                          "timings": {"total_ms": 12.5, "rerank_ms": 4.0, "reranked": True}}, actor="chat")
        r = dashboard.rag(self.sys)
        self.assertEqual([s["id"] for s in r["stages"]][:1] + [s["id"] for s in r["stages"]][-1:], ["sources", "reponse"])
        self.assertTrue(r["verified"], [s["missing"] for s in r["stages"]])        # chaque fonction nommée existe et s'appelle
        self.assertIn(["knowledge", "brain", "self.brain.*"], r["runtime"])
        self.assertIn("pipeline", r["modules"]["callers"])
        self.assertIn("12,5", next(s["usage"] for s in r["stages"] if s["id"] == "recherche"))
        old = dashboard.RAG_STAGES[3]["calls"]
        try:                                                                      # un appel disparu du code est signalé
            dashboard.RAG_STAGES[3]["calls"] = {"knowledge.Knowledge.search": ["self.brain.n_existe_pas"]}
            self.assertFalse(dashboard.rag(self.sys)["verified"])
        finally:
            dashboard.RAG_STAGES[3]["calls"] = old

    def test_snapshot_counts_the_journal(self):
        from fygo import dashboard
        self.sys.store.event("llm", {"model": "m", "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "seconds": 1.0, "tps": 5.0}, None, "developer")
        self.sys.store.event("tool", {"tool": "fs_read", "verdict": "denied", "output": "refusé"}, None, "planner")
        perf = dashboard.performance(self.sys.store)
        self.assertEqual((perf["models"]["m"]["prompt"], perf["models"]["m"]["roles"], perf["tools"]["fs_read"]["denied"]), (10, {"developer": 1}, 1))
        self.assertEqual(dashboard.incidents(self.sys.store)[0]["kind"], "refus Guardian")
        self.assertEqual({m["journal_key"]: m["journal_count"] for m in dashboard.maturity(self.sys.store)}["inférence"], 1)
