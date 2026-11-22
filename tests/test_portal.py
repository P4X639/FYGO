"""Portail FYGO OS (ADR-078) : registre validé, découverte d'un service ajouté, états, sécurité des déclarations, routes."""
import http.server
import json
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from fygo import portal
from fygo.version import ROOT
from tests.test_core import Base
from fygo.web import make_server

GOOD = '''[[service]]
id = "{id}"
nom = "Service fictif"
description = "Déclaré par un fichier de fygo/services.d."
categorie = "veille"
maturite = "experimental"
acces = "local"
limites = "Aucune connue (service fictif)."
{extra}
'''


def write(d, name, text):
    p = Path(d) / name
    p.write_text(text)
    return p


class TestRegistry(unittest.TestCase):
    def test_real_registry_is_valid_and_honest(self):
        ok, rej = portal.load()
        self.assertEqual(rej, [], rej)
        self.assertGreaterEqual(len(ok), 40)
        ids = [s["id"] for s in ok]
        self.assertEqual(len(ids), len(set(ids)))
        for s in ok:
            if s.get("doc"):
                self.assertTrue((ROOT / s["doc"]).exists(), s["doc"])
            if s["maturite"] == "prevu":                       # rien de prévu ne se présente comme utilisable
                self.assertNotIn("url", s)
                self.assertNotIn("commande", s)
            if "url" not in s:                                # une fonction sans interface ne se présente pas comme une page
                self.assertNotEqual(s.get("vue"), "interface", s["id"])
        self.assertTrue({"portail", "tableau-de-bord", "fygo-chat", "a-propos", "supervision-missions"} <= set(ids))
        for cat in {s["categorie"] for s in ok}:
            self.assertIn(cat, portal.CATEGORIES)
        self.assertTrue(set(portal.CATEGORIES) <= {s["categorie"] for s in ok}, "catégorie annoncée sans service")

    def test_cli_commands_exist(self):
        """Chaque commande `python3 -m fygo X` du registre correspond à une sous-commande réelle."""
        # V0.10 : sous-commandes lues dans l'aide réelle (certaines sont déclarées hors de __main__.py, ex. data, report-doc)
        import subprocess, sys
        helptext = subprocess.run([sys.executable, "-m", "fygo", "--help"], cwd=ROOT, capture_output=True, text=True).stdout
        subs = set(re.search(r"\{([a-z,-]+)\}", helptext).group(1).split(","))
        ok, _ = portal.load()
        for s in ok:
            for m in re.findall(r"python3 -m fygo ([a-z-]+)", s.get("commande", "")):
                self.assertIn(m, subs, s["id"])
            for m in re.findall(r"(scripts/[A-Za-z0-9_.-]+)", s.get("commande", "")):
                self.assertTrue((ROOT / m).exists(), m)

    def test_added_service_is_discovered_then_disappears(self):
        with tempfile.TemporaryDirectory() as d:
            extra = write(d, "fictif.toml", GOOD.format(id="service-fictif", extra='url = "/dashboard/veille"\nvue = "interface"\nsonde = "route"'))
            ok, rej = portal.load([portal.REGISTRY, extra])
            self.assertEqual(rej, [])
            self.assertIn("service-fictif", [s["id"] for s in ok])
            self.assertEqual(next(s for s in ok if s["id"] == "service-fictif")["source"], "fictif.toml")
            extra.unlink()
            ok, _ = portal.load([portal.REGISTRY] + sorted(Path(d).glob("*.toml")))
            self.assertNotIn("service-fictif", [s["id"] for s in ok])

    def test_dangerous_declarations_rejected(self):
        bad = {
            'url = "javascript:alert(1)"': "schéma",
            'url = "https://exemple.com/"': "schéma",
            'url = "http://exemple.com:80/"': "hôte",
            'url = "http://192.168.1.10:8080/"': "hôte",
            'url = "http://user:pw@127.0.0.1:8090/"': "identifiants",
            'url = "http://127.0.0.1/"': "port",
            'url = "//exemple.com/x"': "chemin",
            'url = "/a\\"><script>"': "chemin",
            'url = "data:text/html,x"': "schéma",
            'sonde = "http://10.0.0.1:80/"': "hôte",
            'sonde = "systemd:sshd.service"': "unité",
            'sonde = "systemd:fygo-x.service; rm -rf /"': "unité",
            'version = "javascript:x"': "schéma",
            'doc = "../../etc/passwd"': "document",
            'pirate = "x"': "inconnus",
        }
        with tempfile.TemporaryDirectory() as d:
            for i, (line, why) in enumerate(bad.items()):
                p = write(d, f"b{i}.toml", GOOD.format(id=f"mauvais-{i}", extra=line))
                ok, rej = portal.load([p])
                self.assertEqual(ok, [], line)
                self.assertEqual(len(rej), 1, line)
                self.assertIn(why, rej[0]["raison"], (line, rej[0]["raison"]))

    def test_structural_rejections(self):
        with tempfile.TemporaryDirectory() as d:
            cases = [
                GOOD.format(id="Majuscule", extra=""),
                GOOD.format(id="x" * 50, extra=""),
                GOOD.replace('categorie = "veille"', 'categorie = "inexistante"').format(id="cat-x", extra=""),
                GOOD.replace('maturite = "experimental"', 'maturite = "prevu"').format(id="prevu-x", extra='url = "/dashboard"'),
                GOOD.format(id="long-x", extra='commande = "' + "a" * 300 + '"'),
                GOOD.format(id="ctrl-x", extra='commande = "a\\u0007b"'),
                GOOD.format(id="type-x", extra="commande = 3"),
                '[autre]\nx = 1\n',
                'ceci n\'est pas du TOML [[',
            ]
            for i, t in enumerate(cases):
                ok, rej = portal.load([write(d, f"s{i}.toml", t)])
                self.assertEqual(ok, [], t[:60])
                self.assertTrue(rej, t[:60])
            a = write(d, "a.toml", GOOD.format(id="double", extra=""))
            b = write(d, "b.toml", GOOD.format(id="double", extra='commande = "autre"'))
            ok, rej = portal.load([a, b])
            self.assertEqual(len(ok), 1)
            self.assertEqual(ok[0]["source"], "a.toml")               # pas d'écrasement par un second fichier
            self.assertIn("déjà déclaré", rej[0]["raison"])


class TestStates(unittest.TestCase):
    def services(self, d, extra):
        return [portal.REGISTRY.parent / "x"], write(d, "s.toml", extra)

    def test_states_and_probes(self):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("H", (http.server.BaseHTTPRequestHandler,), {
            "do_GET": lambda self: (self.send_response(200), self.send_header("Content-Length", "15"), self.end_headers(),
                                    self.wfile.write(b'{"version":"9"}')), "log_message": lambda *a: None}))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        closed = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        dead = closed.server_address[1]
        closed.server_close()                                         # port libéré : personne n'écoute
        text = "".join([
            GOOD.format(id="vivant", extra=f'url = "http://127.0.0.1:{port}/"\nsonde = "http://127.0.0.1:{port}/health"\nversion = "http://127.0.0.1:{port}/v"'),
            GOOD.format(id="disparu", extra=f'url = "http://127.0.0.1:{dead}/"\nsonde = "http://127.0.0.1:{dead}/health"'),
            GOOD.format(id="unite-arretee", extra='sonde = "systemd:fygo-watch.timer"\ncommande = "python3 -m fygo watch"'),
            GOOD.format(id="unite-active", extra='sonde = "systemd:fygo-llm.service"'),
            GOOD.format(id="ligne-de-commande", extra='commande = "python3 -m fygo report"'),
            GOOD.replace('maturite = "experimental"', 'maturite = "prevu"').format(id="a-venir", extra=""),
            GOOD.format(id="page", extra='url = "/dashboard"\nsonde = "route"\nversion = "fygo"'),
        ])
        try:
            with tempfile.TemporaryDirectory() as d:
                p = write(d, "s.toml", text)
                calls = []

                def units(names):
                    calls.append(names)
                    return {"fygo-watch.timer": "inactive", "fygo-llm.service": "active"}
                with mock.patch.object(portal, "_units", units):
                    data = portal.payload(paths=[p])
            st = {s["id"]: s for s in data["services"]}
            self.assertEqual(st["vivant"]["etat"], "actif")
            self.assertEqual(st["vivant"]["version"], "9")
            self.assertEqual(st["disparu"]["etat"], "arrete")
            self.assertEqual(st["unite-arretee"]["etat"], "arrete")
            self.assertEqual(st["unite-active"]["etat"], "actif")
            self.assertEqual(st["ligne-de-commande"]["etat"], "sans-interface")
            self.assertEqual(st["a-venir"]["etat"], "prevu")
            self.assertEqual(st["page"]["etat"], "non-verifie")             # V0.11 : page non demandée ≠ active
            self.assertNotIn("dév.", st["page"]["version"])             # V0.16 : version en production · commit en service
            from fygo.version import info as vinfo
            self.assertIn(vinfo()["commit"], st["page"]["version"])
            self.assertEqual(calls, [["fygo-llm.service", "fygo-watch.timer"]])   # une seule interrogation, unités déclarées
        finally:
            srv.shutdown()
            srv.server_close()

    def test_cache_limits_probes(self):
        portal._cache.update(t=0.0, data=None)
        n = []
        with mock.patch.object(portal, "probe", lambda ss, v, base=None, cfg=None: (n.append(1), {s["id"]: {"etat": "inconnu", "detail": "", "version": None} for s in ss})[1]):
            portal.payload(now=1000.0)
            portal.payload(now=1010.0)
            self.assertEqual(len(n), 1)                               # 10 s plus tard : cache
            portal.payload(now=1000.0 + portal.CACHE_S + 1)
            self.assertEqual(len(n), 2)
        portal._cache.update(t=0.0, data=None)

    def test_probes_only_declared_and_bounded(self):
        ss = [{"id": f"s{i}", "maturite": "production", "sonde": f"http://127.0.0.1:{20000 + i}/h"} for i in range(40)]
        seen = []
        with mock.patch.object(portal, "_http", lambda u: (seen.append(u), (False, "x"))[1]), mock.patch.object(portal, "_units", lambda n: {}):
            portal.probe(ss, "v")
        self.assertEqual(len(seen), portal.MAX_PROBES)
        self.assertTrue(set(seen) <= {s["sonde"] for s in ss})


class TestRoutes(Base):
    def test_portal_routes_and_links(self):
        srv = make_server(self.sys, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        get = lambda p: urllib.request.urlopen(base + p, timeout=30)
        try:
            with mock.patch.object(portal, "_units", lambda n: {}), mock.patch.object(portal, "_http", lambda u: (False, "test")), \
                    mock.patch.object(portal, "_version", lambda u: None):
                portal._cache.update(t=0.0, data=None)
                home = get("/").read().decode()
                self.assertIn("/api/portal", home)
                self.assertNotIn("innerHTML", home)                    # les textes du registre ne sont jamais interprétés
                data = json.loads(get("/api/portal").read())
                portal._cache.update(t=0.0, data=None)
            self.assertEqual(data["rejets"], [])
            self.assertIn("Nouvelle mission", get("/supervision").read().decode())     # ancienne page d'accueil conservée
            self.assertIn("À propos de FYGO", get("/a-propos").read().decode())
            self.assertIn("À propos de FYGO", get("/dashboard/decouvrir").read().decode())
            for p in ("/dashboard", "/dashboard/veille", "/dashboard/innovations", "/dashboard/optimisation", "/dashboard/inventaire",
                      "/dashboard/bancs", "/portail"):
                self.assertEqual(get(p).status, 200, p)
            # chaque page de fygo-ui déclarée « route » est réellement servie
            for s in data["services"]:
                if s.get("sonde") == "route" and s.get("url", "").startswith("/") and s.get("vue") != "api":
                    self.assertEqual(get(s["url"].split("#")[0]).status, 200, s["id"])
            # chaque page contrôlée par le projet ramène au portail, et ses liens internes existent
            for p in ("/dashboard", "/dashboard/veille", "/a-propos", "/supervision"):
                html = get(p).read().decode()
                self.assertRegex(html, r'href="/"', p)
                for link in set(re.findall(r'href="(/[^"#]*)', html)):
                    self.assertEqual(get(link).status, 200, (p, link))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()


class TestDependencies(unittest.TestCase):
    """V0.9 : dépendances, prérequis, actions principales."""

    def svc(self, **kw):
        return portal.validate({"id": "aa", "nom": "A", "description": "d", "categorie": "veille", "maturite": "production", "acces": "local",
                                "limites": "l", **kw})

    def test_dependency_validation(self):
        self.assertEqual(self.svc(depend="bb, cc")["depend"], "bb, cc")
        for bad in ("aa", "B", "bb;cc", "../x", ",".join("x%d" % i for i in range(9)), "bb,,cc"):
            with self.assertRaises(portal.Invalid, msg=bad):
                self.svc(depend=bad)
        for bad in ("0", "x", "10"):
            with self.assertRaises(portal.Invalid):
                self.svc(accueil=bad)

    def test_stopped_or_missing_dependency_makes_unavailable(self):
        ss = [self.svc(sonde="route", depend="bb"), {**self.svc(sonde="systemd:fygo-x.service"), "id": "bb", "nom": "B"},
              {**self.svc(sonde="route", depend="disparu"), "id": "cc"}, {**self.svc(sonde="route", depend="bb"), "id": "dd"}]
        with mock.patch.object(portal, "_units", lambda n: {"fygo-x.service": "inactive"}):
            st = portal.probe(ss, "v")
        self.assertEqual((st["aa"]["etat"], st["bb"]["etat"], st["cc"]["etat"]), ("indisponible", "arrete", "indisponible"))
        self.assertIn("B (arrêté)", st["aa"]["detail"])
        self.assertEqual(st["cc"]["dependances"], [{"id": "disparu", "nom": "disparu", "etat": "absent"}])
        with mock.patch.object(portal, "_units", lambda n: {"fygo-x.service": "active"}):
            # dépendance active : plus d'« indisponible » ; la page elle-même, non demandée, reste « non vérifiée » (V0.11)
            self.assertEqual(portal.probe(ss, "v")["aa"]["etat"], "non-verifie")

    def test_real_registry_dependencies_exist_and_home_listed(self):
        ok, _ = portal.load()
        ids = {s["id"] for s in ok}
        for s in ok:
            for d in filter(None, (x.strip() for x in s.get("depend", "").split(","))):
                self.assertIn(d, ids, f"{s['id']} dépend de {d}")
        homes = [s for s in ok if s.get("accueil")]
        self.assertTrue(all(s.get("url") for s in homes))
        self.assertEqual(len({s["accueil"] for s in homes}), len(homes))


class TestRouteProbeV010(unittest.TestCase):
    """V0.10 : une carte « page de fygo-ui » n'est active que si la page répond ET si la section visée existe."""

    def test_route_state(self):
        self.assertEqual(portal.route_state("/labo", 200, "<html>")[0], "actif")
        self.assertEqual(portal.route_state("/labo", 404, "")[0], "indisponible")
        self.assertEqual(portal.route_state("/labo", None, "")[0], "indisponible")
        self.assertEqual(portal.route_state("/dashboard#s-mod", 200, '<section id="s-mod">')[0], "actif")
        st, detail = portal.route_state("/dashboard#s-absente", 200, '<section id="s-mod">')
        self.assertEqual(st, "indisponible")
        self.assertIn("s-absente", detail)
        self.assertEqual(portal.route_state("/v1/models", 401, "")[0], "actif")      # passerelle : clé exigée
