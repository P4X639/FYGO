"""FYGO Intelligence & Optimization : en-tête GGUF, comparaison d'inventaires, sources (flux, dédoublonnage, hôtes),
score explicable, reprise d'une exécution interrompue. Aucun accès réseau : les collecteurs sont remplacés."""
import json
import struct
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from fygo.intel import inventory as inv
from fygo.intel import sources as src
from fygo.intel.core import DEFAULT_WEIGHTS, Intel
from fygo.intel.db import IntelDB


def gguf(path: Path, kv: list[tuple[str, int, object]]) -> None:
    def s(x: str) -> bytes:
        b = x.encode()
        return struct.pack("<Q", len(b)) + b
    out = b"GGUF" + struct.pack("<IQQ", 3, 7, len(kv))
    for k, t, v in kv:
        out += s(k) + struct.pack("<I", t)
        if t == 8:
            out += s(v)
        elif t == 9:                                   # tableau de chaînes (vocabulaire)
            out += struct.pack("<IQ", 8, len(v)) + b"".join(s(x) for x in v)
        else:
            out += struct.pack(inv.GGUF_TYPES[t], v)
    path.write_bytes(out)


class TestInventory(unittest.TestCase):
    def test_gguf_header_skips_vocabulary(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "m-Q4_K_M.gguf"
            gguf(f, [("general.architecture", 8, "qwen3"), ("general.name", 8, "Essai"), ("qwen3.context_length", 4, 32768),
                     ("tokenizer.ggml.tokens", 9, ["a", "bb", "ccc"]), ("general.file_type", 4, 15)])
            h = inv.gguf_header(f)
            self.assertEqual((h["general.architecture"], h["qwen3.context_length"], h["general.file_type"]), ("qwen3", 32768, 15))
            self.assertEqual(h["tensors"], 7)
            (Path(d) / "x.gguf").write_bytes(b"NOPE")
            self.assertIn("erreur", inv.gguf_header(Path(d) / "x.gguf"))

    def test_quant_from_name(self):
        q = lambda n: inv.QUANT_RX.search(n).group(1).upper()
        self.assertEqual(q("Qwen3.6-35B-A3B-UD-Q4_K_M.gguf"), "UD-Q4_K_M")
        self.assertEqual(q("gpt-oss-20b-MXFP4.gguf"), "MXFP4")
        self.assertEqual(q("Qwen3-Embedding-0.6B-Q8_0.gguf"), "Q8_0")

    def test_diff_ignores_volatile_measures(self):
        a = {"materiel": {"cpu": "X"}, "modeles": [{"nom": "m", "taille_gio": 1}], "mesures": {"ram_libre": 1}}
        b = json.loads(json.dumps(a)) | {"mesures": {"ram_libre": 2}}
        self.assertEqual(inv.diff(a, b), [])
        self.assertEqual(inv.digest(a), inv.digest(b))
        b["modeles"].append({"nom": "n", "taille_gio": 2})
        b["materiel"]["cpu"] = "Y"
        ch = {c["chemin"]: c["type"] for c in inv.diff(a, b)}
        self.assertEqual(ch, {"materiel.cpu": "modifié", "modeles[n].nom": "ajouté", "modeles[n].taille_gio": "ajouté"})


class TestSources(unittest.TestCase):
    RSS = b"""<?xml version="1.0"?><rss><channel><item><title>Nouveau &lt;b&gt;moteur&lt;/b&gt; Vulkan</title>
    <link>https://exemple.org/a?utm_source=x</link><description>&lt;script&gt;alert(1)&lt;/script&gt;Inference plus rapide</description>
    <pubDate>Mon, 16 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>"""

    def test_feed_cleaned_and_normalized(self):
        e = src.parse_feed(self.RSS)[0]
        self.assertEqual(e["title"], "Nouveau moteur Vulkan")
        self.assertNotIn("alert", e["summary"])
        self.assertEqual(e["published"], "2026-11-16T10:00:00Z")
        self.assertEqual(src.norm_url(e["url"]), "exemple.org/a")
        self.assertEqual(src.norm_url("https://arxiv.org/abs/2611.01234v3"), "arxiv:2611.01234")
        self.assertIn("matériel AMD", src.domains(e["title"]))

    def test_entities_refused(self):
        with self.assertRaises(src.SourceError):
            src.parse_feed(b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "b">]><rss/>')

    def test_fetcher_allowlist_and_deny_terms(self):
        f = src.Fetcher({"exemple.org"}, ["fygo"])
        with self.assertRaises(src.SourceError):
            f.get("https://autre.org/x")
        with self.assertRaises(src.SourceError):
            f.get("https://exemple.org/search?q=fygo")
        with self.assertRaises(src.SourceError):
            f.get("http://exemple.org/x")

    def test_release_notes_trimmed(self):
        s = "fix vulkan speed (#1) Co-authored-by: A a@b.org Website: https://x macOS/iOS: ..."
        self.assertEqual(src.EMAIL.sub("[adresse]", src.RELEASE_ASSETS.split(s, 1)[0].strip()), "fix vulkan speed (#1) Co-authored-by: A [adresse]")


class FakeStore:
    def rows(self, sql, args=()):
        return [{"n": 0}]

    def event(self, *a, **k):
        pass


class TestIntel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = SimpleNamespace(data_dir=Path(self.tmp.name), get=lambda k, d=None: d)
        self.it = Intel(SimpleNamespace(cfg=cfg, store=FakeStore()), IntelDB(Path(self.tmp.name) / "intel.db"))
        self.it.busy = lambda: []

    def tearDown(self):
        self.tmp.cleanup()

    def test_dedup_by_url_and_title(self):
        a = src.item("actualite", "S1", "Big model released today", "https://a.org/x?utm_campaign=z")
        b = src.item("actualite", "S2", "Big model released today", "https://b.org/y")
        c = src.item("actualite", "S3", "Autre chose", "https://a.org/x")
        self.assertEqual(self.it.store([a]), (1, 0))
        self.assertEqual(self.it.store([b, c]), (0, 2))
        row = self.it.db.one("SELECT seen, data FROM items")
        self.assertEqual((row["seen"], row["data"]["sources"]), (3, ["S1", "S2", "S3"]))

    def test_score_unknown_counts_zero_and_coverage(self):
        crit = {k: {"score": None} for k in DEFAULT_WEIGHTS} | {"gains": {"score": 5}}
        self.assertEqual(Intel.score(crit, dict(DEFAULT_WEIGHTS)), (30.0, 30))
        full = {k: {"score": 5} for k in DEFAULT_WEIGHTS}
        self.assertEqual(Intel.score(full, dict(DEFAULT_WEIGHTS)), (100.0, 100))

    def test_weights_editable_and_bounded(self):
        w = self.it.set_weights({"gains": 500, "licence": 0})
        self.assertEqual((w["gains"], w["licence"], w["compatibilite"]), (100.0, 0.0, 25.0))
        with self.assertRaises(ValueError):
            self.it.set_weights({"inconnu": 3})

    def test_decision_kept_on_reanalysis(self):
        crit = {k: {"score": 3, "nature": "hypothèse", "pourquoi": ""} for k in DEFAULT_WEIGHTS}
        r = self.it.save_reco("k1", title="t", component="c", action="a", criteria=crit)
        self.it.db.execute("UPDATE recos SET status='rejetée' WHERE id=?", (r["id"],))
        self.assertFalse(self.it.save_reco("k1", title="t2", component="c", action="a", criteria=crit)["nouvelle"])
        self.assertEqual(self.it.db.one("SELECT status, title FROM recos")["status"], "rejetée")

    def test_missing_libs_absent_file(self):
        from fygo.intel.core import missing_libs
        self.assertEqual(missing_libs(Path(self.tmp.name) / "absente.so"), [])

    def test_newer(self):
        self.assertTrue(Intel.newer("b12483", "b12418"))
        self.assertFalse(Intel.newer("v0.13.3", "v0.13.3"))
        self.assertIsNone(Intel.newer("nightly", "b1"))

    def test_run_resumes_after_failure(self):
        calls = []
        self.it.inventory = lambda: calls.append("i") or {"sha": "x", "changements": [], "premier": True}
        self.it.collect = lambda: (_ for _ in ()).throw(RuntimeError("réseau"))
        self.it.analyze = lambda: calls.append("a") or {}
        self.it.summarize = lambda: {"etat": "en attente", "raisons": ["mission"]}
        self.it.base = lambda: {}
        r = self.it.run(trigger="minuterie", log=lambda m: None)
        self.assertEqual((r["etat"], r["phases"]["collecte"]["etat"], r["phases"]["resumes"]["etat"]), ("partiel", "erreur", "en attente"))
        self.it.collect = lambda: calls.append("c") or {}
        self.it.summarize = lambda: {"etat": "fait"}
        r2 = self.it.run(trigger="minuterie", log=lambda m: None)
        self.assertTrue(r2["reprise"])
        self.assertEqual(r2["etat"], "terminé")
        self.assertEqual(calls, ["i", "a", "c", "a"])        # inventaire non refait ; collecte reprise, puis la suite refaite
        self.assertEqual(self.it.run(trigger="minuterie", log=lambda m: None)["etat"], "déjà fait aujourd'hui")
        self.assertTrue((Path(self.tmp.name) / "reports" / f"intel-{time.strftime('%Y-%m-%d')}.md").exists())

    def test_morning_split_collect_then_synthesis(self):
        """6 h 15 : phases sans GPU (partiel) ; 7 h : reprise, résumés et synthèse ; ensuite « déjà fait »."""
        calls = []
        self.it.inventory = lambda: calls.append("i") or {"sha": "x", "changements": [], "premier": True}
        self.it.collect = lambda: calls.append("c") or {}
        self.it.analyze = lambda: calls.append("a") or {}
        self.it.summarize = lambda: calls.append("r") or {"etat": "fait"}
        self.it.base = lambda: calls.append("b") or {}
        r = self.it.run(("inventaire", "collecte", "analyse"), "minuterie", log=lambda m: None)
        self.assertEqual(r["etat"], "partiel")
        self.assertEqual(self.it.run(("collecte",), "manuel", log=lambda m: None)["etat"], "terminé")   # n'interfère pas
        r = self.it.run(trigger="reprise", log=lambda m: None)
        self.assertEqual((r["etat"], r["reprise"]), ("terminé", True))
        self.assertEqual(calls, ["i", "c", "a", "c", "r", "b"])
        self.assertEqual(self.it.run(trigger="reprise", log=lambda m: None)["etat"], "déjà fait aujourd'hui")

    def test_web_post_rules(self):
        from fygo.intel import web
        web._intel["i"] = self.it
        try:
            self.it.store([src.item("actualite", "S", "Titre", "https://a.org/1")])
            iid = self.it.db.one("SELECT id FROM items")["id"]
            hp = ("127.0.0.1", 8090)
            self.assertEqual(web.handle_post(None, "/api/intel/item", {"id": iid, "status": "lu"}, "https://autre.example", hp)[0], 403)
            self.assertEqual(web.handle_post(None, "/api/intel/item", {"id": iid, "status": "supprimé"}, None, hp)[0], 400)
            self.assertEqual(web.handle_post(None, "/api/intel/item", {"id": iid, "status": "intéressant"}, "http://127.0.0.1:8090", hp)[0], 200)
            self.assertEqual(self.it.db.one("SELECT status FROM items")["status"], "intéressant")
            self.assertEqual(web.handle_post(None, "/api/intel/item", {"id": 999, "status": "lu"}, None, hp)[0], 404)
            self.assertEqual(web.handle_post(None, "/api/intel/weights", {"poids": {"gains": "x"}}, None, hp)[0], 400)
            self.assertEqual(web.handle_post(None, "/api/intel/weights", {"defaut": True}, None, hp)[1]["poids"], {k: float(v) for k, v in DEFAULT_WEIGHTS.items()})
            self.assertEqual(web.handle_post(None, "/api/intel/inconnu", {}, None, hp)[0], 404)
        finally:
            web._intel.clear()


class TestBenchStats(unittest.TestCase):
    def test_stats_and_long_context(self):
        from fygo.intel import bench
        st = bench.stats([10, 11, 10.5, 10.2, 30])
        self.assertEqual((st["n"], st["mediane"], st["max"]), (5, 10.5, 30.0))
        self.assertLessEqual(st["ic95"][0], st["mediane"])
        self.assertIsNone(bench.stats([]))
        t1, p1 = bench.long_context()
        t2, p2 = bench.long_context()
        self.assertEqual((t1, p1), (t2, p2))                                        # déterministe : comparable d'une version à l'autre
        self.assertIn(f"port {p1}", t1)
        self.assertGreater(len(t1), 9000)

    def test_compare_only_beyond_noise(self):
        from fygo.intel import bench
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        it = SimpleNamespace(db=IntelDB(Path(tmp.name) / "i.db"))
        def add(gen, ok, cond=None):
            res = {"stats": {"generation_tps": bench.stats(gen), "premier_jeton_s": bench.stats([0.2] * len(gen))}, "gpu_pic_gio": 18}
            raw = {"qualite": [{"id": f"q{i}", "ok": o} for i, o in enumerate(ok)], "rag": []}
            return it.db.execute("INSERT INTO benches(ts, status, label, model, conditions, results, raw) VALUES(?,?,?,?,?,?,?)",
                                 (time.time(), "terminé", "t", "m", json.dumps(cond or {"modele": "m", "profil": "complet"}),
                                  json.dumps(res), json.dumps(raw))).lastrowid
        a = add([75.0, 75.2, 74.9, 75.1, 75.0], [True] * 10)
        same = add([75.3, 74.8, 75.1, 75.2, 74.9], [True] * 9 + [False])
        fast = add([82.0, 82.3, 81.9, 82.1, 82.2], [True] * 10)
        bad = add([60.0, 60.1, 59.8, 60.2, 60.0], [False] * 7 + [True] * 3, {"modele": "autre", "profil": "complet"})
        self.assertEqual(bench.mcnemar(2, 0), 0.5)                  # A/A mesuré le 18/11 : +2 questions = bruit
        self.assertEqual(bench.mcnemar(1, 4), 0.375)
        self.assertEqual(bench.compare(it, a, same)["mesures"]["generation_tps"]["verdict"], "pas de différence mesurable")
        self.assertEqual(bench.compare(it, a, same)["qualite"]["verdict"], "pas de différence mesurable")   # une question : bruit
        self.assertEqual(bench.compare(it, a, fast)["mesures"]["generation_tps"]["verdict"], "gain mesuré")
        c = bench.compare(it, a, bad)
        self.assertEqual((c["mesures"]["generation_tps"]["verdict"], c["qualite"]["verdict"]), ("perte mesurée", "perte mesurée"))
        self.assertTrue(any("modele" in w for w in c["avertissements"]))


class TestCandidate(unittest.TestCase):
    def test_binary_outside_upstream_refused(self):
        from fygo.intel.candidate import check_dir
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "llama-server").write_text("#!/bin/sh\n")
            with self.assertRaises(ValueError):
                check_dir(None, Path(d))                       # hors de ~/upstream : refusé, jamais exécuté
        with self.assertRaises(ValueError):
            check_dir(None, Path("~/upstream/absent-xyz"))


class TestFetcherRetry(unittest.TestCase):
    def test_429_retried_once_then_raised(self):
        import io
        import urllib.error
        from unittest import mock
        f = src.Fetcher({"export.arxiv.org"}, [])
        f.retry_wait, f.pause = 0, {}
        err = lambda: urllib.error.HTTPError("https://export.arxiv.org/x", 429, "Too Many Requests", {}, io.BytesIO(b""))
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.side_effect = [b"<feed/>", b""]   # une vraie réponse finit par b"" (lecture complète, V0.14)
        with mock.patch("urllib.request.urlopen", side_effect=[err(), ok]) as u:
            self.assertEqual(f.get("https://export.arxiv.org/api/query?q=1"), b"<feed/>")
            self.assertEqual(u.call_count, 2)
        with mock.patch("urllib.request.urlopen", side_effect=[err(), err(), ok]) as u:
            with self.assertRaises(urllib.error.HTTPError):
                f.get("https://export.arxiv.org/api/query?q=2")
            self.assertEqual(u.call_count, 2)                      # une seule nouvelle tentative, jamais de boucle


from tests.test_core import Base as SystemBase  # noqa: E402


class TestVeilleBase(SystemBase):
    """Base veille-ia : versement avec provenance, hors choix automatique, retrait des éléments ignorés, garde-fou."""

    def setUp(self):
        super().setUp()
        get = self.sys.cfg.get
        self.exclude = ["veille-ia"]
        self.sys.cfg.get = lambda k, d=None: self.exclude if k == "knowledge.auto_exclude" else get(k, d)
        self.it = Intel(self.sys, IntelDB(Path(self.tmp.name) / "intel.db"))
        self.it.store([src.item("actualite", "Blog A", "Nouveau moteur d'inférence Vulkan publié", "https://a.org/1",
                                "Le moteur accélère la génération sur GPU AMD grâce à Vulkan.", "2026-11-17T08:00:00+00:00", nature="presse"),
                       src.item("actualite", "Blog B", "Sans intérêt", "https://b.org/2", "Texte quelconque assez long pour un extrait.")])
        self.it.db.execute("UPDATE items SET interest=80, summary_fr='Un moteur Vulkan plus rapide.' WHERE url='https://a.org/1'")
        self.it.db.execute("UPDATE items SET interest=5 WHERE url='https://b.org/2'")
        self.sys.knowledge.create("privee", "base documentaire privée")

    def test_sync_with_provenance_and_partition(self):
        r = self.it.base()
        self.assertEqual((r["etat"], r["ajoutes"], r["documents"]), ("fait", 1, 1))
        doc = self.sys.knowledge.documents("veille-ia")[0]
        self.assertEqual(doc["url"], "https://a.org/1")
        text = Path(doc["source"]).read_text()
        for part in ("Source : Blog A (presse)", "Publié le : 2026-11-17", "vu pour la première fois le", "Un moteur Vulkan plus rapide.",
                     "non vérifié"):
            self.assertIn(part, text)
        self.assertEqual(self.it.base()["inchanges"], 1)                 # incrémental
        self.assertEqual(self.sys.knowledge.auto_names(), ["privee"])    # hors choix automatique
        self.assertEqual({h["kb"] for h in self.sys.knowledge.search("moteur Vulkan", mode="lexical")["hits"]}, set())
        self.assertTrue(self.sys.knowledge.search("moteur Vulkan", "veille-ia", mode="lexical")["hits"])   # nommée : interrogeable
        self.it.db.execute("UPDATE items SET status='ignoré' WHERE url='https://a.org/1'")
        r = self.it.base()
        self.assertEqual((r["retires"], r["documents"]), (1, 0))

    def test_refused_without_auto_exclusion(self):
        self.exclude = []
        self.assertEqual(self.it.base()["etat"], "refusé")
        self.assertEqual(self.sys.knowledge.info("veille-ia")["docs"], 0)


if __name__ == "__main__":
    unittest.main()
