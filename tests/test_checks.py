"""Non-régression des contrôles indépendants de livrables (fygo/checks.py, ADR-054), à partir des défauts réellement
observés : mission n°18 (fichier mal nommé, renvoi inventé), n°19 (renvoi Web au lieu d'un extrait, contresens validé par
le relecteur), n°13 (chiffres sans renvoi)."""
import json
import time
import unittest
from pathlib import Path

from fygo import checks
from fygo.system import System
from tests.fake import FakeLLM, make_cfg, tmpdir

G19 = ("Dans la base de connaissances python-docs, trouve comment fonctionne functools.lru_cache et comment vider son cache. "
       "Avec l outil externe d heure, relève l heure actuelle à Paris. Écris note.md en français : trois phrases sur lru_cache "
       "et cache_clear, chacune suivie du renvoi exact de l extrait utilisé, puis une ligne « Relevé à Paris : » avec l heure obtenue.")
G18 = ("Interroge la base de connaissances « defi-inference » (et le fichier BENCHMARKS.md des mesures réelles de cette machine). "
       "Rédige rapport.md en français (700 mots au plus) avec les rubriques Résumé, Méthode, Résultats, Limites, Recommandations : "
       "chaque chiffre porte le renvoi exact de son extrait ou l'adresse de sa source, et les recommandations sont trois expériences "
       "reproductibles sur cette machine.")
EXTRACTS = {("python-docs", "functools.txt", 8): "The decorated function has a cache_clear() function for clearing or invalidating the cache.",
            ("python-docs", "functools.txt", 9): "In general, the LRU cache should only be used when you want to reuse previously computed values. "
                                                  "Accordingly, it doesn't make sense to cache functions with side-effects, functions that need to "
                                                  "create distinct mutable objects on each call, or impure functions such as time() or random().",
            ("defi-inference", "BENCHMARKS.md", 1): "gpt-oss-20b Vulkan : 75,9 t/s en génération."}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir()
        self.fake = FakeLLM(self.judge)
        self.sys = System(make_cfg(self.tmp.name, self.fake.url))
        st = self.sys.store
        for (kb, name, n), text in EXTRACTS.items():
            st.execute("INSERT OR IGNORE INTO kb(name, description, created) VALUES(?,?,?)", (kb, "", time.time()))
            doc = st.rows("SELECT id FROM kb_docs WHERE kb=? AND name=?", (kb, name))
            did = doc[0]["id"] if doc else st.execute("INSERT INTO kb_docs(kb, source, name, sha256, ts, chars, license, url, meta) VALUES(?,?,?,?,?,?,?,?,?)",
                                                      (kb, "/x/" + name, name, name, time.time(), 1, "", "", "{}")).lastrowid
            st.execute("INSERT INTO kb_chunks(doc_id, kb, n, of, section, text, thash) VALUES(?,?,?,?,?,?,?)",
                       (did, kb, n, 27 if kb == "python-docs" else 22, "", text, f"{kb}{n}"))
        self.ws = Path(self.tmp.name) / "ws"
        self.ws.mkdir()

    def judge(self, p):
        claim = p["messages"][-1]["content"]
        if "fonctions pures comme time()" in claim:
            return {"content": "CONTREDITE\nl'extrait dit que time() est impure"}
        return {"content": "ÉTAYÉE\nconforme à l'extrait"}

    def tearDown(self):
        self.fake.close()
        self.sys.store.db.close()
        self.tmp.cleanup()


class TestRequirements(unittest.TestCase):
    def test_goal_is_read_without_a_model(self):
        r = checks.requirements(G18)
        self.assertEqual(r["files"], ["rapport.md"])                       # BENCHMARKS.md est une source, pas un livrable
        self.assertEqual((r["max_words"], r["counts"], r["counts_in"]), (700, {"expérience": 3}, {"expérience": "recommandations"}))
        self.assertEqual(r["headings"], ["Résumé", "Méthode", "Résultats", "Limites", "Recommandations"])
        self.assertTrue(r["every_number_cited"] and r["kb_refs_required"])
        r = checks.requirements(G19)
        self.assertEqual((r["files"], r["counts"], r["kbs"]), (["note.md"], {"phrase": 3}, ["python-docs"]))
        self.assertEqual(checks.requirements("Crée une illustration, format carré, fichier coupole.png. Puis écris fiche.md")["files"],
                         ["coupole.png", "fiche.md"])


class TestMission19(Base):
    NOTE = ("Le décorateur lru_cache ne doit pas être utilisé pour des fonctions avec effets de bord ou des fonctions pures comme time() "
            "ou random(). [python-docs · functools.txt #9/27]\n\n"
            "Le décorateur fournit une fonction cache_clear() pour vider ou invalider le cache. [python-docs · functools.txt #8/27]\n\n"
            "Le cache conserve les références aux arguments. [docs.python.org/3/library/functools.html · functools]\n\n"
            "Relevé à Paris : 2026-11-17 10:44\n")

    def test_web_reference_and_misreading_are_blocking(self):
        (self.ws / "note.md").write_text(self.NOTE)
        r = checks.check(G19, self.ws, self.sys.store, brain=self.sys.brain)
        failed = {x["check"] for x in r["blocking"]}
        self.assertFalse(r["ok"])
        self.assertEqual(failed, {"renvois exigés", "affirmations étayées"})
        self.assertEqual([x["verdict"] for x in r["support"]], ["CONTREDITE", "ÉTAYÉE"])

    def test_correct_note_passes(self):
        (self.ws / "note.md").write_text(self.NOTE.replace("des fonctions pures", "des fonctions impures")
                                         .replace("[docs.python.org/3/library/functools.html · functools]", "[python-docs · functools.txt #8/27]"))
        r = checks.check(G19, self.ws, self.sys.store, brain=self.sys.brain)
        self.assertTrue(r["ok"], checks.summary(r))

    def test_invented_or_unprovided_reference(self):
        (self.ws / "note.md").write_text(self.NOTE.replace("#8/27", "#2/27"))
        r = checks.check(G19, self.ws, self.sys.store, provided={"[python-docs · functools.txt #9/27]"})
        self.assertIn("renvois réels", {x["check"] for x in r["blocking"]})
        (self.ws / "note.md").write_text(self.NOTE)
        r = checks.check(G19, self.ws, self.sys.store, provided={"[python-docs · functools.txt #9/27]"})
        self.assertIn("renvois fournis", {x["check"] for x in r["blocking"]})


class TestMission18And13(Base):
    REPORT = ("# Rapport\n## Résumé\nVulkan : 75,9 t/s [defi-inference · BENCHMARKS.md #1/22].\n## Méthode\nMesures.\n## Résultats\n"
              "Le débit atteint 75,9 t/s sur Vulkan [defi-inference · BENCHMARKS.md #1/22].\n## Limites\nAucune.\n## Recommandations\n"
              "1. A\n2. B\n3. C\n")

    def test_misnamed_deliverable(self):
        (self.ws / "report.md").write_text(self.REPORT)
        r = checks.check(G18, self.ws, self.sys.store)
        self.assertEqual([x["detail"] for x in r["blocking"]], ["rapport.md absent (trouvé à la place : report.md)"])

    def test_counts_headings_and_numbers(self):
        (self.ws / "rapport.md").write_text(self.REPORT)
        self.assertTrue(checks.check(G18, self.ws, self.sys.store)["ok"])
        (self.ws / "rapport.md").write_text(self.REPORT.replace("3. C\n", "3. C\n4. D\n").replace("## Limites\nAucune.\n", ""))
        failed = {x["detail"].split(" : ", 1)[1] for x in checks.check(G18, self.ws, self.sys.store)["blocking"]}
        self.assertEqual(failed, {"rubrique « Limites » absente", "4 expérience(s) dans la rubrique, 3 demandé(s)"})
        (self.ws / "rapport.md").write_text(self.REPORT.replace(" [defi-inference · BENCHMARKS.md #1/22]", ""))   # n°13 : aucun renvoi
        failed = {x["check"] for x in checks.check(G18, self.ws, self.sys.store)["blocking"]}
        # V0.11 : sans renvoi, les nombres du rapport ne se retrouvent plus dans aucune source (fygo/preuves.py)
        self.assertEqual(failed, {"renvois exigés", "chiffres sourcés", "chiffres retrouvés"})


class TestOrchestratorDoesNotTrustTheReviewerAlone(Base):
    def judge(self, p):
        sysmsg = p["messages"][0]["content"]
        if "planificateur" in sysmsg:
            return {"content": json.dumps([{"role": "developer", "task": "écrire"}])}
        if "relecteur" in sysmsg:
            return {"content": "VERDICT: OK — tout est parfait"}
        return {"content": "fait"}

    def test_reviewer_ok_but_missing_deliverable_is_not_done(self):
        r = self.sys.orchestrator.run("Écris synthese.md avec trois points.")
        self.assertEqual(r["status"], "needs_review")
        self.assertEqual((r["review"]["reviewer_ok"], r["review"]["checks_ok"]), (True, False))
        self.assertIn("synthese.md absent", r["review"]["text"])
        ev = [json.loads(e["data"]) for e in self.sys.store.rows("SELECT data FROM events WHERE kind='checks'")]
        self.assertTrue(ev and not ev[0]["ok"])


class TestMemoryDocReference(Base):
    def test_doc_reference_resolves_in_memory(self):
        self.sys.store.execute("INSERT INTO memories(ts, kind, text, meta) VALUES(?,?,?,?)",
                               (time.time(), "doc", "Attention is all you need.", json.dumps({"name": "attention.pdf", "chunk": 3, "of": 52})))
        self.assertEqual(checks.resolve(self.sys.store, "[doc · attention.pdf #3/52]"), "Attention is all you need.")
        self.assertIsNone(checks.resolve(self.sys.store, "[doc · attention.pdf #4/52]"))


class TestPlan(Base):
    def test_explain_reads_the_real_rules(self):
        from fygo.plan import explain
        r = explain(self.sys, "Écris synthese.md avec trois recommandations")
        self.assertEqual((r["forme"], r["categorie"], r["exigences"]["files"]), ("mission", "agent", ["synthese.md"]))
        self.assertEqual(r["modele_retenu"], self.sys.brain.pick("agent", "quality", "tools").name)
        self.assertIn("Distant : non", r["decision"])
        r = explain(self.sys, "Résume ce courriel personnel avec mon IBAN")
        self.assertEqual((r["forme"], r["confidentiel"], r["pipeline"]), ("pipeline", True, "confidentiel"))
        self.assertIn("données confidentielles", r["decision"])
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='llm'")[0]["n"], 0)   # rien n'est généré

    def test_remote_is_refused_by_a_zero_budget(self):
        from fygo.plan import explain
        self.sys.cfg.raw["brain"] = {"mode": "hybrid"}
        self.sys.cfg.raw["budget"] = {"daily_eur": 0.0}
        self.sys.cfg.raw["endpoints"]["cloud"] = {"base_url": "http://127.0.0.1:9/v1", "remote": True, "provider": "payant"}
        self.sys.cfg.raw["models"]["cloud-xl"] = {"endpoint": "cloud", "capabilities": ["chat", "tools"], "price_in": 3.0, "price_out": 15.0}
        r = explain(self.sys, "Explique la relativité")
        self.assertEqual(len(r["distant"]), 1)
        self.assertIn("plafond", r["distant"][0]["refus_budget"])
        self.assertIn("refusé par le budget", r["decision"])


class TestRequirementsWording(unittest.TestCase):
    def test_infinitive_and_indefinite_forms(self):
        self.assertEqual(checks.requirements("Créer un fichier cache.md contenant deux phrases")["files"], ["cache.md"])
        self.assertEqual(checks.requirements("Rédiger notes.txt puis produire un fichier data.json")["files"], ["notes.txt", "data.json"])
        self.assertEqual(checks.requirements("Lis le fichier BENCHMARKS.md des mesures et réponds")["files"], [])


class TestReclassify(Base):
    def test_reclassification_is_traced_and_keeps_evidence(self):
        mid = self.sys.store.mission_create("Écris note.md")
        self.sys.store.event("review", {"ok": True, "text": "VERDICT: OK"}, mid, "reviewer")
        self.sys.store.mission_finish(mid, "done", "résultat")
        orch = self.sys.orchestrator
        with self.assertRaises(ValueError):
            orch.reclassify(mid, "needs_review", "")                        # motif obligatoire
        r = orch.reclassify(mid, "needs_review", "contrôles indépendants en échec a posteriori")
        self.assertEqual((r["from"], r["to"]), ("done", "needs_review"))
        row = self.sys.store.rows("SELECT status, result FROM missions WHERE id=?", (mid,))[0]
        self.assertEqual((row["status"], row["result"]), ("needs_review", "résultat"))
        kinds = [e["kind"] for e in self.sys.store.events(mid)]
        self.assertIn("review", kinds)                                       # la preuve d'origine reste
        self.assertIn("mission_reclassified", kinds)


class TestValidationDefects(Base):
    """Défauts de validation relevés le 17/11 (missions 14, 20, 21)."""

    def test_declared_shortfall_is_left_to_a_human(self):
        g = "Avec l'outil git, relève les trois derniers commits. Écris note.md : la liste des trois commits."
        (self.ws / "note.md").write_text("# Note\n## Commits\n1. 9e9af48 état initial\n")
        self.assertFalse(checks.check(g, self.ws, self.sys.store)["ok"])                       # n°14 : écart non dit → échec
        (self.ws / "note.md").write_text("# Note\n## Commits\nLe dépôt ne contient qu'un seul commit.\n1. 9e9af48 état initial\n")
        r = checks.check(g, self.ws, self.sys.store)
        self.assertTrue(r["ok"])
        self.assertIn("à trancher", r["unverifiable"][0]["detail"])

    def test_judge_is_not_an_author_and_is_the_fastest_good_one(self):
        (self.ws / "note.md").write_text(TestMission19.NOTE)
        checks.check(G19, self.ws, self.sys.store, brain=self.sys.brain, authors={"small"})
        judged = {p["model"] for p in self.fake.requests if "contrôles une citation" in p["messages"][0]["content"]}
        self.assertEqual(judged, {"big"})
        self.fake.requests.clear()
        for m in ("small", "big"):                              # qualité mesurée égale : le plus rapide (coût) l'emporte
            self.sys.store.score_set(m, "extraction", 1.0, 3, None, "core")
        checks.check(G19, self.ws, self.sys.store, brain=self.sys.brain, authors=set())
        judged = {p["model"] for p in self.fake.requests if "contrôles une citation" in p["messages"][0]["content"]}
        self.assertEqual(judged, {"small"})                     # sans auteur à écompte-tiers : le moins coûteux à qualité égale


class TestRepairAfterChecks(Base):
    """Un échec des contrôles déclenche la reprise, avec le motif ; la reprise réussie mène à `done`."""

    def judge(self, p):
        sysmsg, user = p["messages"][0]["content"], p["messages"][-1]["content"]
        if "planificateur" in sysmsg:
            return {"content": json.dumps([{"role": "developer", "task": "écrire"}])}
        if "relecteur" in sysmsg:
            return {"content": "VERDICT: OK"}
        if "Un relecteur a refusé" in user:
            self.repair_prompt = user
            ws = Path(self.tmp.name) / "var" / "workspace"
            target = sorted(ws.glob("mission-*"))[-1] / "synthese.md"
            target.write_text("# Synthèse\n- un\n- deux\n- trois\n")
            return {"content": "corrigé : synthese.md écrit"}
        return {"content": "fait"}

    def test_failed_checks_trigger_a_repair_that_can_succeed(self):
        r = self.sys.orchestrator.run("Écris synthese.md avec trois points.")
        self.assertIn("synthese.md absent", self.repair_prompt)
        self.assertEqual((r["status"], r["review"]["checks_ok"], r["review"]["repairs"]), ("done", True, 1))
