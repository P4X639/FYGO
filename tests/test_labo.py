"""Laboratoire de modèles (fygo/labo.py, /labo, /api/labo) et lecture du journal du llama-server (fygo/llmjournal.py)."""
import json
import time
from pathlib import Path

from fygo import labo
from fygo.llmjournal import parse
from tests.test_webauth import WebBase

JOURNAL = [
    (100.0, "1.00.000.000 I srv          load: spawning server instance with name=small on port 5000"),
    (104.0, "[5000] 0.04.020.000 I srv  server_run_i: model loaded"),
    (110.0, "[5000] 0.10.000.000 I slot print_timing: id  0 | task 7 | prompt eval time =     100.00 ms /   600 tokens (    0.17 ms per token,  6000.00 tokens per second)"),
    (110.0, "[5000] 0.10.000.001 I slot print_timing: id  0 | task 7 |        eval time =    1000.00 ms /   100 tokens (   10.00 ms per token,    70.00 tokens per second)"),
    (111.0, "[5000] 0.11.000.000 I slot print_timing: id  0 | task 8 |        eval time =    1000.00 ms /   100 tokens (   10.00 ms per token,    80.00 tokens per second)"),
    (112.0, "[5000] 0.12.000.000 I slot print_timing: id  0 | task 9 |        eval time =     100.00 ms /     5 tokens (   20.00 ms per token,    50.00 tokens per second)"),
    (900.0, "[5000] 15.00.000.000 I srv  handle_sleep: server is entering sleeping state"),
    (950.0, "[5000] 16.00.000.000 I srv  handle_sleep: server is exiting sleeping state"),
    (951.0, "[5000] 16.01.500.000 I srv    load_model: initializing, n_slots = 1"),
    (960.0, "2.00.000.000 I srv          tick: evicting idle LRU name=small for a queued request"),
    (961.0, "ligne quelconque sans intérêt"),
]


class TestJournal(WebBase):
    def test_parse(self):
        r = parse(JOURNAL)["modeles"]["small"]
        self.assertEqual(r["chargement_s"]["mediane"], 4.02)
        self.assertEqual(r["reveil_s"]["mediane"], 1.5)
        self.assertEqual((r["veilles"], r["evictions"], r["requetes"]), (1, 1, 3))
        self.assertEqual(r["generation_tps"]["n"], 2)            # génération de 5 jetons écartée (non significative)
        self.assertEqual(r["generation_tps"]["mediane"], 75.0)
        self.assertEqual(r["lecture_invite_tps"]["n"], 1)


class TestLabo(WebBase):
    def seed(self):
        st = self.sys.store
        for v in (70.0, 72.0, 74.0):
            st.bench_add("small", "vulkan", "generation_p0_n128", v, "t/s")
        st.score_set("big", "reasoning", 0.9, 10, None, "core:abc")
        rep = self.sys.cfg.data_dir / "reports"
        rep.mkdir(parents=True, exist_ok=True)
        (rep / "jour19-concurrence-test.json").write_text(json.dumps({"date": "2026-11-19 15:45:48", "max_tokens": 400, "modeles": {
            "small": {"niveaux": {"1": {"synthese": {"premier_jeton_median_s": 0.1, "premier_jeton_max_s": 0.2, "duree_requete_mediane_s": 4.1,
                                                     "debit_par_requete_median_tps": 75, "debit_agrege_median_tps": 74, "erreurs": 0}}}}}}))
        (rep / "labo-journal-llm.json").write_text(json.dumps(parse(JOURNAL) | {"date": time.time()}))
        (rep / "labo-stabilite-1.json").write_text(json.dumps({"ts": time.time(), "max_tokens": 256, "modeles": {
            "small": {"generation_tps": {"n": 5, "mediane": 75.0, "min": 74.0, "max": 76.0, "cv_pct": 1.0},
                      "premier_jeton_s": {"n": 5, "mediane": 0.1, "min": 0.09, "max": 0.12, "cv_pct": 9.0}},
            "big": {"saute": "non chargé (unloaded) : aucun chargement par ce banc"}}}))

    def test_payload_sources_and_dates(self):
        self.seed()
        d = labo.payload(self.sys)
        self.assertTrue(d["lecture_seule"])
        small = next(m for m in d["modeles"] if m["nom"] == "small")
        g = small["mesures"]["generation_tps"]
        self.assertTrue(any(x["source"].startswith("llama-bench") and x["n"] == 3 and x["cv_pct"] is not None for x in g))
        for lst in small["mesures"].values():
            for x in lst:
                self.assertTrue(x["source"])                     # chaque chiffre a sa source…
                self.assertIn("date", x)                         # … et sa date
        self.assertEqual(small["mesures"]["chargement_s"][0]["valeur"], 4.02)
        self.assertTrue(any(c["modele"] == "small" and c["n"] == 1 for c in d["concurrence"]))
        big = next(m for m in d["modeles"] if m["nom"] == "big")
        self.assertIn("non chargé", big["mesures"]["stabilite"][0]["note"])
        self.assertIn("generation_tps", d["mesures_absentes"]["big"])

    def test_api_and_page_read_only(self):
        self.seed()
        n0 = len(self.fake.requests)
        code, out, _ = self.req("GET", "/api/labo")
        self.assertEqual(code, 200)
        self.assertEqual({m["nom"] for m in out["modeles"]}, {"small", "big", "embed"})
        self.assertEqual(len(self.fake.requests), n0)            # aucune génération lancée par l'API
        code, html, h = self.req("GET", "/labo")
        self.assertEqual(code, 200)
        self.assertIn("/static/ui.js", html)
        self.assertNotIn("innerHTML", html)
        self.assertEqual(h.get("X-Frame-Options"), "DENY")
        self.assertEqual(self.req("POST", "/api/labo", {})[0] in (403, 404, 405), True)   # aucune écriture

    def test_api_empty_data(self):
        code, out, _ = self.req("GET", "/api/labo")
        self.assertEqual(code, 200)
        self.assertTrue(out["mesures_absentes"])

    def test_service_registered(self):
        import tomllib
        reg = tomllib.loads((Path(labo.__file__).parent / "services.toml").read_text())
        e = next(s for s in reg["service"] if s["id"] == "labo-modeles")
        self.assertEqual((e["maturite"], e["sonde"], e["url"]), ("experimental", "route", "/labo"))
        from fygo.portal import payload
        p = payload(self.sys)
        self.assertIn("labo-modeles", json.dumps(p, ensure_ascii=False))


class TestLaboSession(WebBase):
    ui = {"auth": "session"}

    def test_api_requires_session_when_identity_on(self):
        code, _, _ = self.req("GET", "/api/labo")
        self.assertIn(code, (401, 403))
