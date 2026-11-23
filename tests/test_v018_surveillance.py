"""V0.18 — centre de surveillance : scénarios simulés (jamais de panne provoquée en production).

Chaque scénario de la mission : service arrêté, service lent, API indisponible, collecte échouée, erreur applicative,
modèle chargé inutilement, absence de mesures, journaux contenant des secrets fictifs, incident résolu, redémarrage d'un
service, sauvegarde ancienne, horodatage incorrect — plus rétention, export expurgé et lecture seule de l'API.
"""
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from fygo.store import Store
from fygo.surveillance import api as A
from fygo.surveillance.collector import Collector, fingerprint, gravity
from fygo.surveillance.redact import redact, redact_obj
from fygo.surveillance.store import SurvDB

T0 = 1795400000.0
UNITS = ("fygo-llm", "fygo-ui", "fygo-chat-adapter", "fygo-chat", "fygo-search")


class Cfg:
    def __init__(self, data: Path, extra: dict):
        self.data_dir, self.db_path = data, data / "fygo.db"
        self.raw = {"llm_server": {"port": 8080, "sleep_idle_seconds": 900, "profile": "auto"}, "surveillance": extra}

    def get(self, dotted, default=None):
        node = self.raw
        for p in dotted.split("."):
            if not isinstance(node, dict) or p not in node:
                return default
            node = node[p]
        return node


class FakeEnv:
    """Machine simulée : chaque scénario modifie ces attributs."""

    def __init__(self, base: Path):
        self.t = T0
        self.base = base
        self.units = {u: {"LoadState": "loaded", "ActiveState": "active", "SubState": "running", "MainPID": "100" + str(i),
                          "ExecMainStartTimestamp": "Mon 2026-11-23 10:00:00 CET", "NRestarts": "0", "Result": "success",
                          "MemoryCurrent": str(200 * 2**20), "UnitFileState": "enabled"} for i, u in enumerate(UNITS)}
        self.timers = {}
        self.http_map = {}                                   # url → réponse
        self.latency = 0.02
        self.down = set()
        self.journals = {}                                   # unité → [entrées]
        self.router = {"gpt-oss-20b": {"etat": "sleeping", "gpu_estime_gio": 11.6, "n_ctx": 8192}}
        self.procs = {"routeur": {"pid": 1, "port": 8080}, "instances": {}}
        self.meminfo = "MemTotal: 32000000 kB\nMemAvailable: 20000000 kB\nSwapTotal: 8000000 kB\nSwapFree: 7000000 kB\n"
        self.proc_stat = "cpu  100 0 100 800 0 0 0 0 0 0\n"
        self.free_gib = 500
        self.calls = []

    def now(self):
        return self.t

    def run(self, cmd, timeout=10):
        self.calls.append(cmd)
        if cmd[:4] == ["git", "-C", str(self.base), "merge-base"]:
            return ""
        return None

    def systemd(self, unit):
        name, kind = unit.rsplit(".", 1)
        if kind == "service" and name in self.units:
            return dict(self.units[name])
        if kind == "timer":
            return dict(self.timers.get(name, {"LoadState": "not-found", "ActiveState": "inactive", "UnitFileState": ""}))
        if kind == "service":
            return dict(self.timers.get(name + ":svc", {}))
        return {}

    def http(self, url, timeout=5.0, headers=None):
        self.calls.append(("GET", url))
        svc = next((u for u in UNITS if url == A_URLS[u]), None)
        if svc in self.down:
            return {"code": None, "latence_s": timeout, "erreur": "URLError"}
        if url in self.http_map:
            return self.http_map[url]
        body = json.dumps({"commit": "abc1234", "label": "FYGO OS 0.18"}).encode() if svc == "fygo-ui" else b"ok"
        return {"code": 200, "latence_s": self.latency, "corps": body}

    def read(self, path):
        p = str(path)
        if p == "/proc/meminfo":
            return self.meminfo
        if p == "/proc/stat":
            return self.proc_stat
        if p == "/proc/loadavg":
            return "0.50 0.40 0.30 1/100 1\n"
        try:
            return Path(path).read_text()
        except OSError:
            return None

    def glob(self, base, pattern):
        if str(base).startswith(("/sys", "/proc")):
            return []
        return sorted(Path(base).glob(pattern))

    def stat(self, path):
        try:
            return path.stat()
        except OSError:
            return None

    def disk(self, path):
        return {"total": 2000 * 2**30, "libre": self.free_gib * 2**30}

    def sqlite_ro(self, path):
        if not Path(path).exists():
            return None
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        c.row_factory = sqlite3.Row
        return c

    def journal(self, unit, after, since, grep, limit=500):
        ents = [e for e in self.journals.get(unit, []) if not after or e["ts"] > after]
        return ents, max([e["ts"] for e in ents], default=after)

    def git(self, root, *args):
        return "abc1234" if args[:1] == ("rev-parse",) or args[:1] == ("log",) else ("prod-avant-v017" if args[:1] == ("tag",) else None)

    def process_start(self, pid):
        return T0 - 3600

    def router_models(self, cfg):
        return dict(self.router)

    def llm_processes(self, port):
        return self.procs

    def self_usage(self):
        return {"cpu_s": 0.0, "rss_kio": 1000}


A_URLS = {"fygo-llm": "http://127.0.0.1:8080/health", "fygo-ui": "http://127.0.0.1:8090/api/version",
          "fygo-chat-adapter": "http://127.0.0.1:8091/health", "fygo-chat": "http://127.0.0.1:8092/health",
          "fygo-search": "http://127.0.0.1:8888/healthz"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.data = d / "var"
        self.data.mkdir()
        self.backups = d / "backups"
        self.backups.mkdir()
        self.store = Store(self.data / "fygo.db")
        self.backup(T0 - 3 * 3600)
        full = self.backups / "fygo-full-20261123-100000"
        full.mkdir()
        (full / "MANIFEST.json").write_text("{}")
        os.utime(full, (T0 - 86400, T0 - 86400))
        self.env = FakeEnv(d)
        self.cfg = Cfg(self.data, {"sauvegardes": str(self.backups)})
        self.db = SurvDB(self.data / "surveillance.db")
        self.col = Collector(self.cfg, self.db, self.env, root=d)

    def tearDown(self):
        self.db.db.close()
        self.store.db.close()
        self.tmp.cleanup()

    def backup(self, mtime):
        f = self.backups / f"fygo-{int(mtime)}.db"
        f.write_text("x")
        os.utime(f, (mtime, mtime))

    def run_n(self, n=1, step=300):
        out = None
        for _ in range(n):
            out = self.col.run()
            self.env.t += step
        return out

    def ctl(self, name):
        return self.db.one("SELECT * FROM controles WHERE controle=?", (name,))

    def open_incidents(self, prefix=""):
        return [i for i in self.db.rows("SELECT * FROM incidents WHERE etat='ouvert'") if i["controle"].startswith(prefix)]

    def view(self):
        return A.View(SurvDB(self.data / "surveillance.db", readonly=True), 300, clock=lambda: self.env.t)


class Scenarios(Base):
    def test_etat_nominal_aucun_incident_et_aucun_chargement_de_modele(self):
        r = self.run_n(2)
        self.assertEqual(r["anomalies"], 0)
        self.assertEqual(self.open_incidents(), [])
        self.assertEqual(self.view().overview()["etat_global"], "ok")
        urls = [c[1] for c in self.env.calls if isinstance(c, tuple)]
        self.assertTrue(all(u.endswith(("/health", "/healthz", "/api/version")) for u in urls))      # jamais /v1/chat ni /slots

    def test_service_arrete_critique_immediat(self):
        self.run_n(1)
        self.env.units["fygo-chat"].update(ActiveState="failed", SubState="failed", Result="exit-code")
        self.env.down.add("fygo-chat")
        self.run_n(1)
        inc = self.open_incidents("service:fygo-chat")
        self.assertEqual({i["controle"] for i in inc}, {"service:fygo-chat:systemd", "service:fygo-chat:api"})
        self.assertTrue(all(i["niveau"] == "critique" and i["diagnostic"] and i["impact"] and i["seuil"] for i in inc))
        o = self.view().overview()
        self.assertEqual(o["etat_global"], "critique")
        self.assertIn("fygo-chat", o["services_indisponibles"])

    def test_service_lent_avertissement_apres_confirmation(self):
        self.env.latency = 3.5
        self.run_n(1)
        self.assertEqual(self.ctl("service:fygo-ui:api")["etat"], "avertissement")
        self.assertEqual(self.open_incidents("service:fygo-ui:api"), [])          # un seul passage lent : pas encore d'incident
        self.run_n(1)
        inc = self.open_incidents("service:fygo-ui:api")
        self.assertEqual(len(inc), 1)
        self.assertIn("lent", inc[0]["titre"])
        self.run_n(3)
        self.assertEqual(len(self.open_incidents("service:fygo-ui:api")), 1)    # anti-doublon : un seul incident ouvert
        self.assertEqual(self.db.one("SELECT occurrences FROM incidents")["occurrences"], 5)

    def test_api_indisponible_service_actif(self):
        self.env.http_map[A_URLS["fygo-search"]] = {"code": 503, "latence_s": 0.01, "corps": b""}
        self.run_n(1)
        self.assertEqual(self.ctl("service:fygo-search:api")["etat"], "critique")
        self.assertEqual(self.ctl("service:fygo-search:systemd")["etat"], "ok")
        self.assertEqual(len(self.open_incidents("service:fygo-search:api")), 1)

    def test_incident_resolu_apres_retour_a_la_normale(self):
        self.env.down.add("fygo-llm")
        self.run_n(1)
        self.env.down.clear()
        self.run_n(1)
        self.assertEqual(len(self.open_incidents("service:fygo-llm:api")), 1)    # un seul passage normal : encore ouvert
        self.run_n(1)
        inc = self.db.one("SELECT * FROM incidents WHERE controle='service:fygo-llm:api'")
        self.assertEqual(inc["etat"], "résolu")
        self.assertIsNotNone(inc["resolu"])
        ev = self.view().events(q="incident résolu")
        self.assertEqual(ev["total"], 1)
        self.env.down.add("fygo-llm")                                             # rechute : nouvel incident distinct
        self.run_n(1)
        self.assertEqual(self.db.one("SELECT COUNT(*) AS n FROM incidents WHERE controle='service:fygo-llm:api'")["n"], 2)

    def test_redemarrage_detecte_et_correle(self):
        self.run_n(1)
        self.env.units["fygo-ui"].update(MainPID="2222", ExecMainStartTimestamp="Mon 2026-11-23 11:00:00 CET", NRestarts="1")
        self.env.down.add("fygo-ui")
        self.run_n(1)
        dep = self.db.rows("SELECT * FROM deploiements WHERE service='fygo-ui'")
        self.assertEqual(len(dep), 1)
        self.assertIn("automatique", dep[0]["detail"])
        inc = self.open_incidents("service:fygo-ui:api")[0]
        self.assertEqual(json.loads(inc["contexte"])["deploiements_ou_redemarrages"][0]["service"], "fygo-ui")
        ev = self.view().events(service="fygo-ui")
        self.assertTrue(any("redémarré" in e["message"] and e["correlation"] for e in ev["evenements"]))

    def test_controle_disparu_clot_son_incident(self):
        self.env.router = {"gpt-oss-120b": {"etat": "loaded"}}
        self.env.procs = {"routeur": {"pid": 1, "port": 8080}, "instances": {"gpt-oss-120b": {"port": "41000", "gpu_gio": 60.0}}}
        self.env.journals["fygo-llm"] = [{"ts": T0 - 3 * 3600, "message": "[41000] launch_slot_: id 0", "priorite": 6}]
        self.run_n(2)
        self.assertEqual(len(self.open_incidents("modele:")), 1)
        self.env.router = {}                                                     # modèle retiré du routeur
        self.run_n(1)
        self.assertEqual(self.open_incidents("modele:"), [])
        self.assertIsNone(self.ctl("modele:gpt-oss-120b:inactif"))

    def test_regression_d_evaluation_posee_puis_levee(self):
        f = self.data / "assistant-validation.json"
        f.write_text(json.dumps({"passed": 10, "total": 10}))
        os.utime(f, (T0 - 100, T0 - 100))
        self.run_n(1)
        f.write_text(json.dumps({"passed": 8, "total": 10}))
        os.utime(f, (T0, T0))
        self.run_n(1)
        self.assertEqual(self.ctl("rag:eval:assistant-validation.json")["etat"], "avertissement")
        f.write_text(json.dumps({"passed": 9, "total": 10}))
        os.utime(f, (T0 + 50, T0 + 50))
        self.run_n(1)
        self.assertEqual(self.ctl("rag:eval:assistant-validation.json")["etat"], "ok")

    def test_trois_redemarrages_en_24h(self):
        for k in range(4):
            self.env.units["fygo-search"].update(MainPID=str(3000 + k), NRestarts=str(k),
                                                 ExecMainStartTimestamp=f"Mon 2026-11-23 1{k}:00:00 CET")
            self.run_n(1)
        self.assertEqual(self.ctl("service:fygo-search:redemarrages")["etat"], "avertissement")

    def test_collecte_observatoire_echouee(self):
        from fygo.intel.db import IntelDB
        from fygo.intel.observatoire import Observatoire
        idb = IntelDB(self.data / "intel.db")
        Observatoire(idb)
        idb.db.execute("INSERT INTO obs_collects(started, ended, sections, status) VALUES(?,?,?,?)", (T0 - 60, T0 - 30, '["tarifs"]', "échec"))
        idb.db.execute("INSERT INTO sources(name, last_ok, last_error, last_error_ts) VALUES('obs:tarifs:openrouter', ?, 'URLError', ?)",
                       (T0 - 4 * 86400, T0 - 30))
        idb.db.commit()
        self.run_n(1)
        self.assertEqual(self.ctl("observatoire:derniere_collecte")["etat"], "critique")
        self.assertEqual(self.ctl("observatoire:tarifs:fraicheur")["etat"], "avertissement")      # 96 h > 30 h
        self.assertIn("observatoire:derniere_collecte", {i["controle"] for i in self.open_incidents()})
        self.assertTrue(self.view().overview()["collectes_en_echec"])
        self.assertEqual(self.view().events(gravite="critique")["evenements"][0]["service"], "fygo-observatoire")

    def test_seuil_de_fraicheur_observatoire(self):
        from fygo.intel.db import IntelDB
        from fygo.intel.observatoire import Observatoire
        idb = IntelDB(self.data / "intel.db")
        Observatoire(idb)
        for name, age_h in (("obs:tarifs:a", 24.2), ("obs:github:a", 31), ("obs:benchmarks:a", 170), ("obs:modeles:a", 175)):
            idb.db.execute("INSERT INTO sources(name, last_ok) VALUES(?, ?)", (name, T0 - age_h * 3600))
        idb.db.commit()
        self.run_n(1)
        got = {s: self.ctl(f"observatoire:{s}:fraicheur")["etat"] for s in ("tarifs", "github", "benchmarks", "modeles")}
        # quotidien : 24,2 h normal (passage du jour fait), 31 h = collecte du jour manquée ; hebdomadaire : 170 h ≤ 174 h
        self.assertEqual(got, {"tarifs": "ok", "github": "avertissement", "benchmarks": "ok", "modeles": "avertissement"})

    def test_minuteur_en_echec(self):
        self.env.timers["fygo-backup"] = {"LoadState": "loaded", "ActiveState": "active", "UnitFileState": "enabled",
                                          "LastTriggerUSec": "Mon 2026-11-23 03:30:00 CET"}
        self.env.timers["fygo-backup:svc"] = {"Result": "exit-code", "ExecMainStatus": "1", "ActiveState": "failed"}
        self.run_n(2)
        self.assertEqual(self.ctl("minuteur:fygo-backup")["etat"], "avertissement")
        self.assertEqual(self.ctl("minuteur:fygo-observatoire")["etat"], "information")            # non installé : pas d'incident
        self.assertEqual(len(self.open_incidents("minuteur:")), 1)

    def test_erreur_applicative_regroupee(self):
        self.run_n(1)
        for i in range(5):
            self.store.event("ui_error", {"chemin": f"/api/x{i % 1}", "type": "KeyError"}, actor="web")
        self.run_n(1)
        ev = self.view().events(service="fygo-ui")["evenements"]
        grouped = [e for e in ev if "KeyError" in e["message"]]
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]["occurrences"], 5)
        self.assertIn("fygo.db events id=", grouped[0]["ref"])
        self.run_n(1)                                                             # relecture : rien de compté deux fois
        self.assertEqual(self.view().events(service="fygo-ui")["evenements"][0]["occurrences"], 5)

    def test_journal_systemd_regroupe_et_filtre(self):
        msgs = ["Traceback (most recent call last):", '  File "/x.py", line 3, in f', "BrokenPipeError: [Errno 32] Broken pipe",
                "BrokenPipeError: [Errno 32] Broken pipe", '      "erreurs": 0,']
        self.env.journals["fygo-ui"] = [{"ts": T0 - 100 + i, "message": m, "priorite": 6} for i, m in enumerate(msgs)]
        self.run_n(1)
        ev = [e for e in self.view().events(service="fygo-ui")["evenements"] if e["source"] == "journald"]
        self.assertEqual([(e["message"], e["occurrences"]) for e in ev], [("BrokenPipeError: [Errno 32] Broken pipe", 2)])
        self.assertTrue(ev[0]["ref"].startswith("journalctl --user -u fygo-ui"))

    def test_secrets_fictifs_jamais_stockes_ni_exportes(self):
        fake = ("auth failed Authorization: Bearer sk-test-FAKE0123456789abcdef api_key=FAKEKEY123 password=hunter2 "
                "cookie: fygo_session=abcdef0123456789 user jean.dupont@example.org token ghp_FAKEFAKEFAKEFAKEFAKE12")
        self.env.journals["fygo-chat-adapter"] = [{"ts": T0 - 10, "message": fake, "priorite": 3}]
        self.store.event("llm_error", {"model": "m", "error": "upstream said hf_FAKEFAKEFAKEFAKEFAKE and secret=xyz"})
        self.run_n(1)
        raw = b"".join(p.read_bytes() for p in self.data.glob("surveillance.db*"))
        for s in (b"sk-test-FAKE", b"FAKEKEY123", b"hunter2", b"abcdef0123456789", b"jean.dupont", b"ghp_FAKE", b"hf_FAKE", b"xyz"):
            self.assertNotIn(s, raw, s)
        v = self.view()
        for fmt in ("json", "csv"):
            _, body = v.export("evenements", fmt)
            self.assertIn("[masqué]", body)
            self.assertNotIn("hunter2", body)

    def test_modele_charge_inutilement(self):
        self.env.router = {"gpt-oss-120b": {"etat": "loaded", "gpu_estime_gio": 60, "n_ctx": 8192}}
        self.env.procs = {"routeur": {"pid": 1, "port": 8080}, "instances": {"gpt-oss-120b": {"port": "41000", "gpu_gio": 60.0, "ram_gio": 1.0}}}
        self.env.journals["fygo-llm"] = [{"ts": T0 - 3 * 3600, "message": "[41000] launch_slot_: id 0 | task 1", "priorite": 6}]
        self.run_n(2)
        c = self.ctl("modele:gpt-oss-120b:inactif")
        self.assertEqual(c["etat"], "avertissement")
        self.assertRegex(c["detail"], r"inactif depuis 18\d min")
        self.assertEqual(len(self.open_incidents("modele:")), 1)
        self.assertFalse([x for x in self.env.calls if isinstance(x, tuple) and "/v1/" in x[1]])     # aucun appel d'inférence

    def test_activite_inconnue_pas_un_zero(self):
        self.env.router = {"qwen": {"etat": "loaded"}}
        self.run_n(2)
        self.assertEqual(self.ctl("modele:qwen:inactif")["etat"], "inconnu")
        self.assertEqual(self.open_incidents("modele:"), [])

    def test_sauvegarde_ancienne(self):
        for f in self.backups.glob("fygo-1*.db"):
            f.unlink()
        self.backup(T0 - 40 * 3600)
        self.run_n(2)
        self.assertEqual(self.ctl("sauvegarde:quotidienne")["etat"], "avertissement")
        for f in self.backups.glob("fygo-1*.db"):
            f.unlink()
        self.backup(T0 - 80 * 3600)
        full = self.backups / "fygo-full-20261123-100000"
        os.utime(full, (T0 - 10 * 86400, T0 - 10 * 86400))
        self.run_n(1)
        self.assertEqual(self.ctl("sauvegarde:quotidienne")["etat"], "critique")
        self.assertEqual(self.ctl("sauvegarde:complete")["etat"], "avertissement")                 # complète de 10 jours

    def test_horloge_qui_recule(self):
        self.run_n(1)
        n = self.db.one("SELECT COUNT(*) AS n FROM mesures")["n"]
        self.env.t -= 3600
        self.run_n(1)
        self.assertEqual(self.ctl("horloge:recul")["etat"], "critique")
        self.assertEqual(self.db.one("SELECT COUNT(*) AS n FROM mesures")["n"], n)                   # aucune mesure mal datée
        self.assertEqual(len(self.open_incidents("horloge:")), 1)

    def test_journal_date_dans_le_futur(self):
        self.env.journals["fygo-search"] = [{"ts": T0 + 7200, "message": "ERROR future", "priorite": 3}]
        self.run_n(2)
        self.assertEqual(self.ctl("horloge:journaux")["etat"], "avertissement")

    def test_absence_de_mesures_jamais_zero(self):
        self.run_n(3)
        self.env.t += 3 * 3600                                                    # collecteur arrêté 3 h
        self.run_n(1)
        h = self.view().history("ressources.ram_disponible_gio", "24h")
        self.assertTrue(h["periodes_sans_mesure"])
        self.assertIn(None, [p[1] for p in h["points"]])                          # rupture explicite
        self.assertNotIn(0.0, [p[1] for p in h["points"]])
        self.assertTrue(self.view().events(q="période sans mesure")["total"])
        self.env.t += 3600                                                        # plus aucun passage
        fr = self.view().freshness()
        self.assertTrue(fr["perimee"])
        self.assertEqual(self.view().overview()["etat_global"], "inconnu")
        self.assertIsNone(self.db.one("SELECT * FROM mesures WHERE metrique='ressources.cpu_pct' AND ts=?", (T0,)))   # 1er passage : pas de %

    def test_capteur_absent_aucune_ligne(self):
        self.run_n(1)
        self.assertIsNone(self.db.one("SELECT * FROM mesures WHERE metrique='ressources.temp_cpu_c'"))
        self.assertEqual(self.ctl("ressources:temp_cpu_c")["etat"], "inconnu")


class Stockage(Base):
    def test_retention_et_agregats(self):
        self.run_n(1)
        self.db.execute("INSERT INTO mesures VALUES('x', ?, 1)", (T0 - 9 * 86400,))
        self.db.execute("INSERT INTO evenements(empreinte, service, gravite, message, premiere, derniere, occurrences) "
                        "VALUES('old','s','information','m',?,?,1)", (T0 - 40 * 86400, T0 - 40 * 86400))
        self.db.commit()
        out = self.db.purge(T0)
        self.assertEqual((out["mesures"], out["evenements"]), (1, 1))
        self.env.t = T0 + 7200
        self.run_n(1)
        self.db.aggregate_hours(self.env.t)
        self.assertTrue(self.db.one("SELECT * FROM mesures_h WHERE metrique='ressources.ram_disponible_gio'"))
        self.assertEqual(self.view().history("ressources.ram_disponible_gio", "7j")["pas_s"], 3600)

    def test_cout_d_un_passage(self):
        r = self.run_n(1)
        self.assertLess(r["ecritures"], 400)
        row = self.db.one("SELECT * FROM runs")
        self.assertIsNotNone(row["duree_s"])
        self.assertIn("durees_s", json.loads(row["note"]))

    def test_api_lecture_seule(self):
        self.run_n(1)
        ro = SurvDB(self.data / "surveillance.db", readonly=True)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("DELETE FROM runs")
        code, body = A.handle_get(self.cfg, "/api/surveillance/historique", {"metrique": ["x"], "periode": ["1an"]})
        self.assertEqual(code, 400)
        for sec in ("vue", "services", "ressources", "modeles", "rag", "observatoire", "missions", "securite", "evenements",
                    "incidents", "metriques"):
            self.assertEqual(A.handle_get(self.cfg, "/api/surveillance/" + sec, {})[0], 200, sec)
        self.assertEqual(A.handle_get(self.cfg, "/api/surveillance/inconnue", {})[0], 404)
        r = A.handle_get(self.cfg, "/api/surveillance/export", {"type": ["incidents"], "format": ["csv"]})
        self.assertEqual(r[2], "text/csv")

    def test_ntfy_prepare_mais_inactif(self):
        self.env.down.add("fygo-llm")
        r = self.run_n(1)
        self.assertEqual(r["notifications"]["envoyees"], 0)
        self.assertIn("inactives", r["notifications"]["raison"])
        self.assertFalse([c for c in self.env.calls if isinstance(c, list) and "ntfy" in " ".join(c)])


class Redaction(unittest.TestCase):
    def test_motifs(self):
        for txt, secret in (("Bearer abcdefgh12345678", "abcdefgh1234"), ("api_key=zzzq", "zzzq"), ("password: p@ss", "p@ss"),
                            ("sk-abcdefghijkl", "abcdefghijkl"), ("eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.c2lnbmF0dXJlX2Zha2U", "eyJzdWIi"),
                            ("https://u:pw99@host/x", "pw99"), ("mail x.y@exemple.fr", "x.y@"), ("?token=abcq&x=1", "abcq"),
                            ("id 0123456789abcdef0123456789abcdef", "0123456789abcdef")):
            self.assertNotIn(secret, redact(txt), txt)
        self.assertEqual(redact("n_tokens = 512"), "n_tokens = 512")               # nombre seul : pas un secret
        self.assertEqual(redact_obj({"api_key": "v", "n": 1})["api_key"], "[masqué]")

    def test_empreinte_et_gravite(self):
        self.assertEqual(fingerprint("s", "timeout after 3.2 s on port 41000"), fingerprint("s", "timeout after 5.9 s on port 41231"))
        self.assertNotEqual(fingerprint("a", "x"), fingerprint("b", "x"))
        self.assertEqual(gravity("Out of memory: killed", 6), "critique")
        self.assertEqual(gravity("making room for prompt cache", 6), "information")
        self.assertEqual(gravity("ValueError: bad", 6), "avertissement")


class Branchement(unittest.TestCase):
    def test_route_cli_portail(self):
        root = Path(__file__).resolve().parents[1]
        web = (root / "fygo/web.py").read_text()
        self.assertIn('u.path == "/surveillance"', web)
        self.assertIn("/api/surveillance/", web)
        self.assertIn('"surveillance"', (root / "fygo/__main__.py").read_text())
        self.assertTrue((root / "fygo/surveillance.html").exists())
        self.assertIn('id = "surveillance"', (root / "fygo/services.toml").read_text())
        unit = (root / "deploy/fygo-surveillance.timer").read_text()
        self.assertIn("INSTALLÉE le 23/11/2026", unit)
        self.assertIn("NoNewPrivileges=yes", (root / "deploy/fygo-surveillance.service").read_text())


if __name__ == "__main__":
    unittest.main()
