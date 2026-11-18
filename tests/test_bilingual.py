"""Requête bilingue expérimentale (fygo/bilingual.py) : désactivée par défaut, délai, repli, cache, journal, concurrence.

Un faux routeur llama-server sert /models, /slots et /v1/chat/completions en flux ; il note les connexions fermées par
le client pour vérifier qu'une traduction abandonnée ne continue pas à produire des jetons.
"""
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fygo import bilingual as bi
from fygo.system import System
from tests.fake import FakeLLM, make_cfg, tmpdir

ROOT = Path(__file__).resolve().parent.parent


class FakeRouter:
    def __init__(self):
        self.status, self.busy = "loaded", False
        self.answer, self.first_delay, self.token_gap, self.tokens = "How do I add a knowledge base?", 0.0, 0.0, None
        self.chat_requests, self.aborted, self.written_after_abort = 0, [], 0
        self.concurrent, self.concurrent_max = 0, 0
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _json(self, obj):
                data = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path.startswith("/models"):
                    return self._json({"data": [{"id": "gpt-oss-20b", "status": {"value": outer.status}}]})
                if self.path.startswith("/slots"):
                    return self._json([{"id": 0, "is_processing": outer.busy}])
                self.send_response(404); self.end_headers()

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                outer.chat_requests += 1
                outer.concurrent += 1
                outer.concurrent_max = max(outer.concurrent_max, outer.concurrent)
                try:
                    self._stream()
                finally:
                    outer.concurrent -= 1

            def _stream(self):
                time.sleep(outer.first_delay)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                parts = [outer.answer] if outer.tokens is None else [f"w{i} " for i in range(outer.tokens)]
                closed_at = None
                for c in parts:
                    try:
                        self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": c}}]}) + "\n\n").encode())
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        closed_at = time.time()
                        break
                    time.sleep(outer.token_gap)
                if closed_at:
                    outer.aborted.append(closed_at)
                    return
                try:
                    self.wfile.write(b"data: [DONE]\n\n")
                except OSError:
                    pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


FR_DOC = ("# Ajouter une base\n\nPour ajouter une base documentaire au RAG, utilisez fygo kb create puis fygo kb add avec les "
          "fichiers à indexer. La base est cloisonnée.\n\n# Sauvegarde\n\nLa sauvegarde quotidienne copie la base de données.")
EN_DOC = ("# Knowledge bases\n\nTo add a knowledge base, run kb create and then kb add with the files to index; each base is "
          "isolated.\n\n# Quantization\n\nQuantization reduces model size and memory usage of language models.")


class TestBilingual(unittest.TestCase):
    def setUp(self, **bil):
        self.tmp = tmpdir()
        self.fake = FakeLLM()
        self.router = FakeRouter()
        self.make(**bil)

    def make(self, **bil):
        if getattr(getattr(self, "kb", None), "_bi", None):
            self.kb._bi.close()
        conf = {"enabled": False, "endpoint": "trad", "timeout_s": 0.6, **bil}
        self.sys = System(make_cfg(self.tmp.name, self.fake.url, **{"endpoints.trad": {"base_url": self.router.url},
                                                                      "knowledge.bilingual": conf}))
        self.kb = self.sys.knowledge
        if "docs" not in self.kb.names():
            self.kb.create("docs")
            for name, text in (("fr.md", FR_DOC), ("en.md", EN_DOC)):
                p = Path(self.tmp.name) / name
                p.write_text(text)
                self.kb.add("docs", p)

    def tearDown(self):
        if getattr(self.kb, "_bi", None):
            self.kb._bi.close()
        self.router.close()
        self.fake.close()
        self.sys.store.db.close()
        self.tmp.cleanup()

    def events(self):
        return [e["data"] for e in self.sys.store.events(limit=500) if e["kind"] == "kb_bilingual"]

    Q = "Comment ajouter une base de connaissances ?"

    # 1 et 7 — désactivée : chemin de production, classement inchangé, aucun appel ni journal
    def test_disabled_by_default_changes_nothing(self):
        self.assertFalse(System(make_cfg(self.tmp.name, self.fake.url)).cfg.get("knowledge.bilingual.enabled", False))
        a = self.kb.search(self.Q, None, k=6)
        b = self.kb.search(self.Q, None, k=6, bilingual=False)
        self.assertNotIn("bilingual", a)
        self.assertEqual([(h["id"], h["rrf"]) for h in a["hits"]], [(h["id"], h["rrf"]) for h in b["hits"]])
        self.assertEqual((self.router.chat_requests, self.events()), (0, []))
        self.kb.answer(self.Q, None, model="small")                      # la réponse non plus ne déclenche rien
        self.assertEqual(self.router.chat_requests, 0)

    def test_repo_config_keeps_option_disabled(self):
        from fygo.config import Config
        self.assertIs(Config(ROOT / "fygo.toml").get("knowledge.bilingual.enabled"), False)
        self.assertEqual(Config(ROOT / "fygo.toml").get("knowledge.bilingual.timeout_s"), 2.0)

    # 4 — traduction seulement en français
    def test_english_question_is_not_translated(self):
        r = self.kb.search("How do I add a knowledge base?", None, k=6, bilingual=True)
        self.assertEqual((r["bilingual"]["resultat"], self.router.chat_requests), ("inutile", 0))

    def test_detection(self):
        self.assertEqual(bi.detect(self.Q), "fr")
        self.assertEqual(bi.detect("What is the default timeout for each tool call?"), "en")
        cases = json.loads((ROOT / "evals" / "lang_cases.json").read_text())["cas"]
        self.assertEqual([q for lang, q in cases if lang == "fr" and bi.detect(q) == "en"], [])   # erreur coûteuse : aucune

    # activé : double requête, puis cache
    def test_french_question_is_doubled_then_cached(self):
        r = self.kb.search(self.Q, None, k=6, bilingual=True)
        self.assertEqual(r["bilingual"]["resultat"], "traduite")
        self.assertTrue(r["hits"] and all("cite" in h for h in r["hits"]))
        r2 = self.kb.search(self.Q, None, k=6, bilingual=True)
        self.assertEqual((r2["bilingual"]["resultat"], self.router.chat_requests), ("cache", 1))
        self.assertEqual([h["id"] for h in r["hits"]], [h["id"] for h in r2["hits"]])

    def test_enabled_by_configuration(self):
        self.sys.store.db.close()
        self.make(enabled=True)
        self.assertEqual(self.kb.search(self.Q, None, k=6)["bilingual"]["resultat"], "traduite")
        self.assertEqual(self.kb.search(self.Q, None, k=6, bilingual=False).get("bilingual"), None)   # l'appel prime

    # 2 — délai sur l'opération complète, repli
    def test_timeout_falls_back_within_two_seconds(self):
        self.sys.store.db.close()
        self.make(timeout_s=2.0)
        self.router.first_delay = 5
        plain = self.kb.search(self.Q, None, k=6, bilingual=False)
        t0 = time.time()
        r = self.kb.search(self.Q, None, k=6, bilingual=True)
        self.assertLess(time.time() - t0, 2.5)
        self.assertEqual((r["bilingual"]["resultat"], r["bilingual"]["motif"]), ("repli", "délai dépassé"))
        self.assertLessEqual(r["bilingual"]["trad_ms"], 2100)
        self.assertEqual([h["id"] for h in r["hits"]], [h["id"] for h in plain["hits"]])   # repli = résultat de production

    # test demandé : une traduction qui dépasse le délai ne continue pas à consommer des ressources
    def test_abandoned_translation_stops_generation(self):
        self.router.tokens, self.router.token_gap = 400, 0.02          # 8 s de génération si personne n'arrête
        t0 = time.time()
        r = self.kb.search(self.Q, None, k=6, bilingual=True)
        self.assertEqual(r["bilingual"]["motif"], "délai dépassé")
        time.sleep(0.5)
        self.assertEqual(len(self.router.aborted), 1, "la connexion doit être fermée par le client")
        self.assertLess(self.router.aborted[0] - t0, 0.6 + 0.5)           # arrêt au plus tard au jeton suivant le délai
        self.assertEqual(self.kb._bi.stats()["entrees"], 0)                # rien de partiel n'est mis en cache

    def test_second_concurrent_translation_falls_back_immediately(self):
        self.sys.store.db.close()
        self.make(timeout_s=2.0)
        self.router.first_delay = 1.0
        res = {}
        t = threading.Thread(target=lambda: res.setdefault("a", self.kb.search(self.Q, None, k=6, bilingual=True)))
        t.start()
        time.sleep(0.3)
        r = self.kb.search("Quelle est la sauvegarde quotidienne ?", None, k=6, bilingual=True)
        t.join(5)
        self.assertEqual(r["bilingual"]["motif"], "traduction en cours")
        self.assertLess(r["bilingual"]["trad_ms"], 50)
        self.assertEqual(res["a"]["bilingual"]["resultat"], "traduite")

    def test_busy_model_falls_back_immediately(self):
        self.router.busy = True
        r = self.kb.search(self.Q, None, k=6, bilingual=True)
        self.assertEqual((r["bilingual"]["motif"], self.router.chat_requests), ("modèle occupé", 0))
        self.assertLess(r["bilingual"]["trad_ms"], 300)

    def test_unloaded_model_is_not_loaded_for_translation(self):
        for st in ("unloaded", "sleeping", "loading"):
            self.router.status = st
            r = self.kb.search(self.Q, None, k=6, bilingual=True)
            self.assertEqual(r["bilingual"]["motif"], f"modèle {st}")
        self.assertEqual(self.router.chat_requests, 0)

    def test_unreachable_server_and_invalid_translation(self):
        self.router.answer = ""
        self.assertEqual(self.kb.search(self.Q, None, k=6, bilingual=True)["bilingual"]["motif"], "traduction invalide")
        self.router.close()
        r = self.kb.search(self.Q, None, k=6, bilingual=True)
        self.assertEqual(r["bilingual"]["resultat"], "repli")
        self.assertTrue(r["hits"])
        self.router = FakeRouter()                                         # pour tearDown

    # 3 — cache persistant, versionné, invalidable, sans la question en clair
    def test_cache_versioning_and_invalidation(self):
        self.kb.search(self.Q, None, k=6, bilingual=True)
        path = self.kb._bi.path
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertNotIn(self.Q.encode(), path.read_bytes())               # la question n'est pas stockée
        self.sys.store.db.close()
        self.make(cache_version=2)                                         # nouvelle version : l'ancienne entrée ne sert plus
        self.assertEqual(self.kb.search(self.Q, None, k=6, bilingual=True)["bilingual"]["resultat"], "traduite")
        b = self.kb._bi
        self.assertEqual((b.stats()["entrees"], b.stats()["obsoletes"]), (2, 1))
        self.assertEqual(b.purge(), 1)
        self.assertEqual(b.clear(), 1)
        self.assertEqual(b.stats()["entrees"], 0)

    # 5 — journal sans contenu
    def test_log_has_no_question_text(self):
        self.kb.search(self.Q, None, k=6, bilingual=True)
        self.router.busy = True
        self.kb.search("Quelle est la sauvegarde quotidienne ?", None, k=6, bilingual=True)
        ev = self.events()
        self.assertEqual(sum(e.get("etape") == "activation" for e in ev), 1)
        self.assertEqual(sorted(e.get("resultat") for e in ev if "resultat" in e), ["repli", "traduite"])
        j = self.kb._bi.journal()
        self.assertEqual((j["recherches"], j["resultats"], j["motifs_de_repli"]), (2, {"repli": 1, "traduite": 1}, {"modèle occupé": 1}))
        raw = json.dumps(ev, ensure_ascii=False)
        for secret in ("ajouter", "sauvegarde", "knowledge base", self.router.answer):
            self.assertNotIn(secret, raw)

    # 6 — concurrence
    def test_concurrent_searches(self):
        self.sys.store.db.close()
        self.make(timeout_s=2.0)
        self.router.token_gap = 0.05
        qs = [f"Comment ajouter la base numéro {i} ?" for i in range(6)] * 2
        out, errors = [], []
        self.kb.search("Quelle est la sauvegarde quotidienne ?", None, k=6, bilingual=True)   # crée self.kb._bi
        gen, live, peak, guard = self.kb._bi._generate, [0], [0], threading.Lock()

        def counted(q, deadline):
            with guard:
                live[0] += 1; peak[0] = max(peak[0], live[0])
            try:
                return gen(q, deadline)
            finally:
                with guard:
                    live[0] -= 1
        self.kb._bi._generate = counted

        def worker(q):
            try:
                r = self.kb.search(q, None, k=6, bilingual=True)
                out.append((q, r["bilingual"]["resultat"], bool(r["hits"])))
            except Exception as e:                                         # noqa: BLE001
                errors.append(repr(e))
        th = [threading.Thread(target=worker, args=(q,)) for q in qs]
        [t.start() for t in th]
        [t.join(15) for t in th]
        self.assertEqual(errors, [])
        self.assertEqual(len(out), 12)
        self.assertTrue(all(hits for _, _, hits in out))                  # toujours un résultat, traduit ou non
        self.assertTrue({r for _, r, _ in out} <= {"traduite", "cache", "repli"})
        self.assertEqual(peak[0], 1)                                       # jamais deux traductions à la fois
        self.assertEqual(self.kb._bi.stats()["entrees"], 1 + len({q for q, r, _ in out if r == "traduite"}))
        again = [self.kb.search(q, None, k=6, bilingual=True)["bilingual"]["resultat"] for q in {q for q, r, _ in out if r == "traduite"}]
        self.assertTrue(all(r == "cache" for r in again))

if __name__ == "__main__":
    unittest.main()
