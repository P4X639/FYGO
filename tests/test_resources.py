"""Gestionnaire de ressources GPU (fygo/resources.py), simulation des politiques (fygo/ressim.py), et correction de la
scrutation `/slots` qui empêchait la mise en veille des modèles (fygo/route.py, V0.12)."""
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from fygo import resources as R
from fygo import ressim as S
from tests.fake import make_cfg, tmpdir
from tests.test_webauth import WebBase

GIB = 2**30


class FakeRouter:
    """Routeur llama-server minimal : GET /models (états imposés), GET /slots ; enregistre chaque requête."""

    def __init__(self, models: dict):
        self.models, self.hits = models, []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj, code=200):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                outer.hits.append(("GET", self.path))
                if self.path.startswith("/models") or self.path.startswith("/v1/models"):
                    return self._json({"data": [{"id": k, "status": {"value": v}, "memory": {"effective": {"n_ctx": 4096, "devices": [
                        {"kind": "device", "model": int(9 * GIB), "context": int(GIB), "compute": 0}]}}} for k, v in outer.models.items()]})
                if self.path.startswith("/slots"):
                    return self._json([{"id": 0, "is_processing": False}])
                return self._json({}, 404)

            def do_POST(self):
                outer.hits.append(("POST", self.path))
                return self._json({}, 404)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class TestSlotsPolling(unittest.TestCase):
    """GET /slots remet à zéro le compteur d'inactivité de l'instance (llama.cpp b12418) : une lecture d'état répétée
    ne doit pas l'appeler."""

    def setUp(self):
        self.tmp = tmpdir()
        self.router = FakeRouter({"small": "loaded", "big": "sleeping"})
        self.cfg = make_cfg(self.tmp.name, self.router.url)

    def tearDown(self):
        self.router.close()
        self.tmp.cleanup()

    def test_router_state_reads_models_only_by_default(self):
        from fygo.route import router_state
        st = router_state(self.cfg)
        self.assertEqual(st["small"]["etat"], "loaded")
        self.assertIsNone(st["small"]["occupe"])
        self.assertFalse([p for _, p in self.router.hits if p.startswith("/slots")])

    def test_router_state_slots_on_explicit_request(self):
        from fygo.route import router_state
        st = router_state(self.cfg, slots=True)
        self.assertIs(st["small"]["occupe"], False)
        self.assertEqual([p for _, p in self.router.hits if p.startswith("/slots")], ["/slots?model=small"])   # jamais un modèle endormi

    def test_dashboard_operations_never_polls_slots(self):
        from fygo.dashboard import operations
        from fygo.system import System
        s = System(self.cfg)
        try:
            for _ in range(3):                               # trois rafraîchissements du portail
                operations(s)
        finally:
            s.store.db.close()
        self.assertFalse([p for _, p in self.router.hits if p.startswith("/slots")])

    def test_inventory_never_writes_nor_polls_slots(self):
        with mock.patch.object(R, "journal_lines", return_value=[]):
            inv = R.inventory(self.cfg, procs={"routeur": None, "instances": {}}, gpu={}, mem={}, others=[])
        self.assertTrue(inv["lecture_seule"])
        self.assertEqual({m["nom"] for m in inv["modeles"]}, {"small", "big"})
        self.assertEqual(next(m for m in inv["modeles"] if m["nom"] == "small")["gpu_estime_gio"], 10.0)
        self.assertTrue(all(m == "GET" and p.startswith("/models") for m, p in self.router.hits), self.router.hits)


def fake_machine(root: Path, idle_child=True):
    """Arborescences /proc et /sys/class/drm factices : un routeur (port 8080), deux instances, un banc extérieur."""
    proc, drm = root / "proc", root / "drm" / "card1" / "device"
    drm.mkdir(parents=True)
    for k, v in {"vram_total": 96 * GIB, "vram_used": 86 * GIB, "gtt_total": 15 * GIB, "gtt_used": 2 * GIB}.items():
        (drm / f"mem_info_{k}").write_text(str(v))
    (root / "drm" / "card1-DP-1").mkdir()                  # connecteur : ignoré

    def p(pid, ppid, argv, rss_kib=1000, fds=()):
        d = proc / str(pid)
        (d / "fdinfo").mkdir(parents=True)
        (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
        (d / "status").write_text(f"Name:\tx\nPPid:\t{ppid}\nVmRSS:\t{rss_kib} kB\nRssAnon:\t{rss_kib} kB\nVmSwap:\t0 kB\n")
        (d / "comm").write_text(os.path.basename(argv[0])[:15] + "\n")
        for i, (cid, vram_kib, gtt_kib) in enumerate(fds):
            (d / "fdinfo" / str(i)).write_text(f"pos:\t0\ndrm-driver:\tamdgpu\ndrm-pdev:\t0000:67:00.0\ndrm-client-id:\t{cid}\n"
                                               f"drm-memory-vram:\t{vram_kib} KiB\ndrm-memory-gtt: \t{gtt_kib} KiB\n")
    srv = "/opt/llama/llama-server"
    p(100, 1, [srv, "--host", "127.0.0.1", "--port", "8080", "--models-preset", "/x.ini"], fds=[(1, 12, 2048)])
    p(200, 100, [srv, "--port", "40001", "--alias", "gpt-oss-120b", "--model", "/m/gpt-oss-120b.gguf"],
      fds=[(5, 60 * 2**20, 2**20), (5, 60 * 2**20, 2**20)])           # même client sur deux descripteurs : compté une fois
    p(300, 100, [srv, "--port", "40002", "--alias", "gpt-oss-20b", "--model", "/m/gpt-oss-20b.gguf"], rss_kib=8 * 2**20,
      fds=[(6, 11 * 2**20, 2**20)])
    p(400, 1, ["/usr/bin/python3", "bench.py"], fds=[(9, 7 * 2**20, 0)])                     # banc extérieur au routeur
    (proc / "meminfo").write_text("MemTotal:  32000000 kB\nMemAvailable: 16000000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
    return str(proc), str(root / "drm")


class TestMachine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proc, self.drm = fake_machine(Path(self.tmp.name))
        self.cfg = make_cfg(self.tmp.name, "http://127.0.0.1:9/v1")
        self.cfg.raw.setdefault("llm_server", {}).update({"port": 8080, "sleep_idle_seconds": 900, "memory_margin_mib": 16384})
        self.cfg.raw["creative"] = {"gpu_margin_gb": 4, "models": {"z": {"tasks": ["txt2img"], "memory_gb": 8}}}

    def tearDown(self):
        self.tmp.cleanup()

    def inv(self, now=10_000.0):
        procs = R.processes(8080, self.proc)
        others = R.gpu_processes(self.proc, exclude={100, 200, 300})
        journal = [(1000.0, "1.00.000.000 I srv load: spawning server instance with name=gpt-oss-120b on port 40001"),
                   (1100.0, "[40001] 0.01.000.000 I slot launch_slot_: id  0 | task 1 | processing task, is_child = 0"),
                   (9990.0, "[40002] 0.02.000.000 I slot release: id  0 | task 7 | stop processing: n_tokens = 10")]
        router = {"gpt-oss-120b": {"etat": "loaded", "gpu_estime_gio": 59.7}, "gpt-oss-20b": {"etat": "loaded", "gpu_estime_gio": 11.6},
                  "qwen3.6-35b-a3b": {"etat": "unloaded", "gpu_estime_gio": 21.3}}
        return R.inventory(self.cfg, now=now, router=router, procs=procs, journal=journal, gpu=R.gpu_memory(self.drm),
                           mem=R.ram(self.proc), others=others)

    def test_processes_and_drm(self):
        procs = R.processes(8080, self.proc)
        self.assertEqual(procs["routeur"]["pid"], 100)
        big = procs["instances"]["gpt-oss-120b"]
        self.assertEqual((big["pid"], big["port"], big["fichier"]), (200, "40001", "gpt-oss-120b.gguf"))
        self.assertAlmostEqual(big["gpu_gio"], 61.0, places=1)      # 60 VRAM + 1 GTT, une seule fois malgré deux descripteurs
        self.assertAlmostEqual(procs["instances"]["gpt-oss-20b"]["ram_gio"], 8.0, places=1)
        self.assertNotIn(400, [v["pid"] for v in procs["instances"].values()])

    def test_gpu_memory_and_other_consumers(self):
        g = R.gpu_memory(self.drm)
        self.assertEqual((g["vram_total_gio"], g["vram_libre_gio"]), (96.0, 10.0))
        others = R.gpu_processes(self.proc, exclude={100, 200, 300})
        self.assertEqual([(o["pid"], o["vram_gio"]) for o in others], [(400, 7.0)])

    def test_inventory_idle_and_anomaly(self):
        inv = self.inv()
        big = next(m for m in inv["modeles"] if m["nom"] == "gpt-oss-120b")
        small = next(m for m in inv["modeles"] if m["nom"] == "gpt-oss-20b")
        self.assertEqual(big["inactif_depuis_s"], 8900)
        self.assertIn("au-delà de la mise en veille", big["anomalie"])     # chargé, inactif depuis 2 h 28 : veille repoussée
        self.assertEqual(small["inactif_depuis_s"], 10)                    # port connu par le processus vivant, pas par le journal
        self.assertNotIn("anomalie", small)
        self.assertEqual(big["cout_rechargement_s"], 21.1)
        self.assertEqual(inv["autres_processus_gpu"][0]["pid"], 400)
        self.assertTrue(inv["constats"])

    def test_predict(self):
        inv = self.inv()
        self.assertEqual(R.predict(self.cfg, "image", inv)["gpu_gio"], 12.0)           # 8 déclarés + marge 4
        q = R.predict(self.cfg, "llm:qwen3.6-35b-a3b", inv)
        self.assertEqual((q["gpu_gio"], q["chargement_s"]), (21.3, 8.0))
        self.assertEqual(R.predict(self.cfg, "llm:gpt-oss-20b", inv)["gpu_gio"], 0.0)  # déjà chargé : rien de plus
        with self.assertRaises(ValueError):
            R.predict(self.cfg, "llm:inconnu", inv)

    def test_propose_unload_idle_never_executed(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("aucune requête ne doit partir")):
            r = R.propose(self.cfg, "image", self.inv())
        self.assertEqual(r["decision"], "liberer_puis_lancer")
        self.assertEqual([a["modele"] for a in r["actions"]], ["gpt-oss-120b"])          # pas le 20b, actif il y a 10 s
        self.assertFalse(r["execute"])
        self.assertTrue(all(a["execute"] is False and "NON ENVOYÉE" in a["requete"] for a in r["actions"]))

    def test_propose_queues_instead_of_refusing(self):
        r = R.propose(self.cfg, "image", self.inv(now=1150.0))                         # 120b utilisé il y a 50 s
        self.assertEqual(r["decision"], "attendre")
        self.assertEqual(r["actions"], [])
        self.assertIn("file d'attente", r["raisons"][-1])

    def test_propose_launch_when_room(self):
        inv = self.inv()
        inv["gpu"]["vram_libre_gio"] = 40.0
        self.assertEqual(R.propose(self.cfg, "image", inv)["decision"], "lancer")


class TestPolicy(unittest.TestCase):
    def test_choose_victims(self):
        c = lambda n, g, i, s: {"nom": n, "gio": g, "inactif_s": i, "cout_s": s}       # noqa: E731
        # un seul modèle suffit : le moins coûteux à recharger compte tenu de son inactivité
        v = R.choose_victims([c("20b", 12, 3000, 4), c("120b", 60, 3000, 21), c("qwen", 21, 200, 8)], 10)
        self.assertEqual([x["nom"] for x in v], ["20b"])
        # aucun ne suffit seul : ajout glouton
        v = R.choose_victims([c("a", 5, 3000, 4), c("b", 6, 3000, 4)], 10)
        self.assertEqual(sorted(x["nom"] for x in v), ["a", "b"])
        self.assertEqual(R.choose_victims([c("a", 5, 3000, 4)], 10), [])
        self.assertEqual(R.choose_victims([c("a", 5, 3000, 4)], 0), [])


def strat(name):
    return next(s for s in S.strategies() if s.nom.startswith(name))


class TestSimulation(unittest.TestCase):
    def test_poller_prevents_sleep(self):
        tr = [{"t": 0, "type": "llm", "modele": "gpt-oss-20b", "duree_s": 5}, {"t": 4000, "type": "llm", "modele": "gpt-oss-20b", "duree_s": 5}]
        a, b = S.run(tr, strat("A.")), S.run(tr, strat("B."))
        self.assertEqual((a["veilles"], a["reveils"], a["attente_llm_max_s"]), (0, 0, 4.0))   # premier chargement seulement
        self.assertEqual((b["veilles"], b["reveils"]), (2, 1))           # endormi 900 s après chaque requête, réveillé une fois
        self.assertGreater(a["gio_h_inactifs"], b["gio_h_inactifs"])

    def test_refusal_vs_queue_vs_unload(self):
        # 120b + 20b chargés, 8 Gio pris hors routeur après coup : 10 Gio libres (< 12) comme le 20/11
        tr = [{"t": 0, "type": "llm", "modele": "gpt-oss-20b", "duree_s": 5},
              {"t": 10, "type": "llm", "modele": "gpt-oss-120b", "duree_s": 600},
              {"t": 20, "type": "externe", "duree_s": 99999, "gio": 11.0},
              {"t": 300, "type": "image", "duree_s": 33},                    # 120b occupé : rien à décharger
              {"t": 1000, "type": "llm", "modele": "gpt-oss-20b", "duree_s": 5}]
        a, b, d = S.run(tr, strat("A.")), S.run(tr, strat("B.")), S.run(tr, strat("D."))
        self.assertEqual(a["images_refusees"], 1)
        self.assertEqual(b["images_refusees"], 1)
        # D : le 20b, inactif depuis près de 5 min, est déchargé ; l'image part tout de suite ; le 20b sera rechargé (4 s)
        self.assertEqual((d["images_refusees"], d["dechargements_image"], d["image_attente_moyenne_s"]), (0, 1, 0.0))
        # sans modèle inactif à décharger, D met l'image en file au lieu de la refuser : fin du 120b + 120 s d'inactivité
        d = S.run([tr[1], dict(tr[2], gio=26.0), tr[3]], strat("D."))
        self.assertEqual((d["images_refusees"], d["dechargements_image"]), (0, 1))
        self.assertGreater(d["image_attente_moyenne_s"], 400)

    def test_no_unload_of_recently_used_model(self):
        tr = [{"t": 0, "type": "llm", "modele": "gpt-oss-120b", "duree_s": 10},
              {"t": 5, "type": "externe", "duree_s": 99999, "gio": 25.0},
              {"t": 60, "type": "image", "duree_s": 33}]                       # 120b inactif depuis 46 s seulement
        d = S.run(tr, strat("D."))
        self.assertEqual(d["dechargements_image"], 1)
        self.assertGreaterEqual(d["image_attente_moyenne_s"], 120 - 50)

    def test_router_lru_eviction_and_margin(self):
        tr = [{"t": 0, "type": "llm", "modele": "gpt-oss-20b", "duree_s": 5},
              {"t": 100, "type": "llm", "modele": "qwen3.6-35b-a3b", "duree_s": 5},
              {"t": 200, "type": "llm", "modele": "gpt-oss-120b", "duree_s": 5}]
        r = S.run(tr, strat("B."))
        # 1,3 + 12,5 + 21,3 + 59,7 > 96 − 16 : le 20b (LRU) part, puis qwen3.6 (1,3 + 21,3 + 59,7 > 80 encore)
        self.assertEqual(r["evictions_lru"], 2)
        self.assertEqual(r["chargements"], 3)
        r = S.run(tr[:1] + [dict(tr[2], t=100)], strat("B."))             # 20b + 120b tiennent ensemble (73,5 ≤ 80)
        self.assertEqual(r["evictions_lru"], 0)

    def test_trace_from_journal(self):
        L = [(100.0, "1.00.000.000 I srv load: spawning server instance with name=gpt-oss-20b on port 5000"),
             (101.0, "1.00.000.000 I srv load: spawning server instance with name=embed on port 5001"),
             (110.0, "[5000] 0.10.000.000 I slot print_timing: id  0 | task 7 | prompt eval time =     500.00 ms /   600 tokens (x)"),
             (110.0, "[5000] 0.10.000.001 I slot print_timing: id  0 | task 7 |        eval time =    1500.00 ms /   100 tokens (x)"),
             (120.0, "[5001] 0.01.000.000 I slot launch_slot_: id  0 | task 1 | processing task, is_child = 0"),
             (120.4, "[5001] 0.01.400.000 I slot launch_slot_: id  0 | task 2 | processing task, is_child = 0"),
             (130.0, "[5001] 0.11.000.000 I slot launch_slot_: id  0 | task 3 | processing task, is_child = 0")]
        tr = S.trace_from_journal(L)
        self.assertEqual([(e["modele"], e["t"], e["duree_s"]) for e in tr],
                         [("gpt-oss-20b", 108.0, 2.0), ("embed", 120.0, 0.45), ("embed", 130.0, 0.05)])

    def test_scenarios_and_compare(self):
        sc = S.scenarios()
        self.assertEqual(set(sc), {"conversation", "rag", "donnees", "image_apres_qwen", "simultane", "image_apres_mission_120b", "journee_mixte"})
        res = {n: {r["strategie"][:2]: r for r in S.compare(v)} for n, v in sc.items()}
        m = res["image_apres_mission_120b"]
        self.assertEqual(m["A."]["images_refusees"], m["A."]["images"])     # le cas réel : tout refusé tant que le 120b reste éveillé
        self.assertEqual(m["D."]["images_refusees"], 0)
        self.assertEqual(m["E."]["images_refusees"], 0)
        for n, r in res.items():                                             # la veille agressive recharge plus que la veille actuelle
            self.assertGreaterEqual(r["C."]["reveils"], r["B."]["reveils"], n)


class TestCli(unittest.TestCase):
    def test_simulate_json(self):
        from fygo.__main__ import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["resources", "simuler", "--json"]), 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(len(out["rag"]), 5)


class TestApi(WebBase):
    def test_api_read_only(self):
        with mock.patch.object(R, "journal_lines", return_value=[]):
            R._CACHE.clear()
            n0 = len(self.fake.requests)
            code, out, _ = self.req("GET", "/api/ressources")
        self.assertEqual(code, 200)
        self.assertTrue(out["lecture_seule"])
        self.assertEqual(out["mode"], "proposition")
        self.assertIn("proposition_image", out)
        self.assertEqual(len(self.fake.requests), n0)                        # aucune génération, aucun POST
        self.assertIn(self.req("POST", "/api/ressources", {})[0], (403, 404, 405))


class TestApiSession(WebBase):
    ui = {"auth": "session"}

    def test_requires_session(self):
        code, _, _ = self.req("GET", "/api/ressources")
        self.assertIn(code, (401, 403))


if __name__ == "__main__":
    unittest.main()
