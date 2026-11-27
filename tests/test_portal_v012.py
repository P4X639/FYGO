"""Portail V0.12 : sections d'usage présentes, aucune fausse carte, cinq états publics dérivés de l'état vérifié, chiffres lus
sur le système réel (et qui changent quand le système change), liens de retour au portail depuis les pages de fygo-ui."""
import json
import re
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from fygo import portal
from fygo import portal_sections as ps
from fygo.version import ROOT
from fygo.web import make_server
from tests.test_core import Base
from tests.test_portal_v011 import Cfg, svc

MISSION = ["Vue générale de la plateforme", "Accès au chat", "Missions et historique", "Documents et bases RAG", "Modèles et GPU",
           "Génération et édition d'images", "Analyse de données", "Outils et MCP", "Pipelines", "Veille technologique", "Benchmarks",
           "Sécurité et diagnostics", "Documentation", "À propos de FYGO", "Feuille de route"]


def quiet():
    return (mock.patch.object(portal, "_units", lambda n: {}), mock.patch.object(portal, "_http", lambda u: (False, "test")),
            mock.patch.object(portal, "_version", lambda u: None), mock.patch.object(portal, "_enabled", lambda n: {}))


class TestSectionsDeclared(unittest.TestCase):
    def test_fifteen_sections_in_mission_order(self):
        self.assertEqual([s["titre"] for s in ps.SECTIONS], MISSION)
        self.assertEqual(len({s["id"] for s in ps.SECTIONS}), 15)

    def test_no_fake_card_every_section_service_is_in_registry(self):
        ok, rej = portal.load()
        self.assertEqual(rej, [])
        ids = {s["id"] for s in ok}
        for sec in ps.SECTIONS:
            self.assertTrue(sec["services"], sec["id"])
            for sid in sec["services"]:
                self.assertIn(sid, ids, f"{sec['id']} : {sid} absent du registre")
            for k in sec["chiffres"]:
                self.assertIn(k, ps.FIGURES, f"{sec['id']} : chiffre {k} sans source")

    def test_every_service_has_a_section(self):
        ok, _ = portal.load()
        used = {i for sec in ps.SECTIONS for i in sec["services"]}
        self.assertEqual({s["id"] for s in ok} - used, {"portail"})       # le portail lui-même n'est pas une section

    def test_sections_module_writes_no_url(self):
        src = (ROOT / "fygo" / "portal_sections.py").read_text()
        self.assertNotRegex(src, r"https?://")                              # adresses : seulement celles du registre
        self.assertTrue(all(x.startswith("/sys/class/drm") for x in re.findall(r'"(/[^"]*)"', src)))   # aucun chemin de page ici


class TestPublicState(unittest.TestCase):
    def st(self, s, **kw):
        a, b, c, d = quiet()
        with a, b, c, d:
            out = portal.probe([s], "v", cfg=Cfg({}), **kw)[s["id"]]
        return ps.public_state(s | out)

    def test_never_operational_without_verification(self):
        self.assertEqual(self.st(svc(id="pp", maturite="production", url="/dashboard", sonde="route"))[0], "indisponible")
        with mock.patch.object(portal, "_page", lambda u: (200, "<html>")):
            self.assertEqual(self.st(svc(id="pp", maturite="production", url="/dashboard", sonde="route"), base="http://127.0.0.1:1")[0],
                             "operationnel")
            self.assertEqual(self.st(svc(id="pp", maturite="experimental", url="/dashboard", sonde="route"), base="http://127.0.0.1:1")[0],
                             "experimental")

    def test_disabled_planned_missing_code(self):
        self.assertEqual(self.st(svc(id="dd", option="routing.advisory"))[0], "desactive")
        self.assertEqual(self.st(svc(id="pv", maturite="prevu"))[0], "prevu")
        with mock.patch.object(portal, "subcommands", lambda: {"report"}):
            self.assertEqual(self.st(svc(id="cc", maturite="production", commande="python3 -m fygo nexistepas"))[0], "indisponible")
            self.assertEqual(self.st(svc(id="cc", maturite="production", commande="python3 -m fygo report"))[0], "operationnel")

    def test_stopped_unit_disabled_on_purpose_vs_failed(self):
        s = svc(id="tt", maturite="production", sonde="systemd:fygo-watch.timer")
        for enabled, want in (("disabled", "desactive"), ("enabled", "indisponible"), ("inconnu", "indisponible")):
            with mock.patch.object(portal, "_units", lambda n: {"fygo-watch.timer": "inactive"}), \
                    mock.patch.object(portal, "_enabled", lambda n, e=enabled: {"fygo-watch.timer": e}):
                out = portal.probe([s], "v", cfg=Cfg({}))["tt"]
            self.assertEqual(ps.public_state(s | out)[0], want, enabled)

    def test_section_link_only_for_verified_active_service(self):
        base = {"maturite": "production", "vue": "interface", "commande": None, "code": {"etat": "present"}}
        mk = lambda sid, etat, url: {**base, "id": sid, "nom": sid, "etat": etat, "url": url, "detail": "",
                                     "etat_public": ps.public_state({**base, "etat": etat})[0], "etat_public_raison": ""}
        servs = [mk("documentation", "non-verifie", "/a-propos#guide")]
        sec = next(x for x in ps.build(servs) if x["id"] == "documentation")
        self.assertIsNone(sec["lien"])
        self.assertIsNone(sec["services"][0]["url"])
        servs = [mk("documentation", "actif", "/a-propos#guide")]
        sec = next(x for x in ps.build(servs) if x["id"] == "documentation")
        self.assertEqual(sec["lien"]["url"], "/a-propos#guide")
        other = next(x for x in ps.build(servs) if x["id"] == "chat")      # services absents de cette liste : signalés, sans lien
        self.assertTrue(all(i.get("absent") and i["etat_public"] == "indisponible" and not i.get("url") for i in other["services"]))


class TestFiguresFromSystem(Base):
    def figs(self):
        a, b, c, d = quiet()
        with a, b, c, d:
            data = portal.payload(self.sys, paths=[portal.REGISTRY])
        return {f["cle"]: f for sec in data["sections"] for f in sec["chiffres"]}, data

    def test_figures_follow_the_real_system(self):
        f, data = self.figs()
        self.assertEqual(len(data["sections"]), 15)
        self.assertEqual(f["services"]["valeur"], len(data["services"]))
        self.assertEqual(f["kb_bases"]["valeur"], len(self.sys.knowledge.names()))
        self.assertEqual(f["missions_total"]["valeur"], self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"])
        self.assertEqual(f["skills"]["valeur"], len(self.sys.skills.catalog()))
        self.assertEqual(f["pipelines"]["valeur"], len(self.sys.pipelines.catalog()))
        self.assertEqual(f["modeles_declares"]["valeur"], len(self.sys.cfg.models()))
        self.assertEqual(f["mcp_serveurs"]["valeur"], len(self.sys.mcp.servers()))
        self.assertEqual(f["chat_outils"]["valeur"], len(set(re.findall(r'Tool\("([a-z_]+)"', (ROOT / "chat" / "tools.py").read_text()))))
        # le système change : les chiffres changent (rien n'est écrit en dur)
        before = (f["kb_bases"]["valeur"], f["kb_documents"]["valeur"], f["missions_total"]["valeur"], f["memoires"]["valeur"])
        self.sys.knowledge.create("essai-v012", "base de test")
        doc = Path(self.tmp.name) / "note.md"
        doc.write_text("# Note\n\nUn document de test pour le portail V0.12, assez long pour faire un fragment.\n")
        self.sys.knowledge.add("essai-v012", doc)
        self.sys.store.execute("INSERT INTO missions(ts, goal, status) VALUES(?,?,?)", (time.time(), "essai", "done"))
        self.sys.memory.add("note", "souvenir de test")
        portal._cache.update(t=0.0, data=None)
        f, _ = self.figs()
        after = (f["kb_bases"]["valeur"], f["kb_documents"]["valeur"], f["missions_total"]["valeur"], f["memoires"]["valeur"])
        self.assertEqual(after, (before[0] + 1, before[1] + 1, before[2] + 1, before[3] + 1))
        self.assertEqual(f["missions_terminees"]["valeur"], 1)

    def test_unreadable_figure_is_reported_never_defaulted(self):
        f, _ = self.figs()
        intel = f["veille_elements"]                                       # base de veille absente de l'instance de test
        if not (self.sys.cfg.data_dir / "intel.db").exists():
            self.assertIsNone(intel["valeur"])
            self.assertIn("non lu", intel["erreur"])
            self.assertFalse((self.sys.cfg.data_dir / "intel.db").exists())  # lecture seule : rien n'a été créé
        a, b, c, d = quiet()
        with a, b, c, d:
            data = portal.payload(None, paths=[portal.REGISTRY])          # sans système : « non lu », jamais 0
        for sec in data["sections"]:
            for fig in sec["chiffres"]:
                if ps.FIGURES[fig["cle"]][3]:
                    self.assertIsNone(fig["valeur"], fig["cle"])
                    self.assertTrue(fig["erreur"], fig["cle"])

    def test_public_state_on_every_service_and_counts(self):
        _, data = self.figs()
        for s in data["services"]:
            self.assertIn(s["etat_public"], ps.ETATS_PUBLICS, s["id"])
            if s["etat_public"] in ("operationnel", "experimental"):
                self.assertTrue(s["etat"] == "actif" or (s["etat"] == "sans-interface" and s["code"]["etat"] == "present"), s["id"])
        self.assertEqual(sum(data["compte_public"].values()), len(data["services"]))


class TestRouteAndPages(Base):
    def test_api_portal_sections_and_round_trip_links(self):
        srv = make_server(self.sys, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        a, b, c, d = quiet()
        pages = {}
        try:
            with a, b, c, d:
                portal._cache.update(t=0.0, data=None)
                data = json.loads(urllib.request.urlopen(base + "/api/portal", timeout=60).read())
                portal._cache.update(t=0.0, data=None)
            for p in ("/", "/dashboard", "/supervision", "/a-propos", "/dashboard/veille", "/missions", "/import", "/labo", "/connexion",
                      "/static/ui.js"):
                pages[p] = urllib.request.urlopen(base + p, timeout=30).read().decode()
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual([s["titre"] for s in data["sections"]], MISSION)
        sec = {s["id"]: s for s in data["sections"]}
        self.assertEqual(sec["documentation"]["etat"], "operationnel")    # /a-propos#guide réellement demandée à cette instance
        self.assertEqual(sec["documentation"]["lien"]["url"], "/a-propos#guide")
        self.assertEqual(sec["feuille-de-route"]["lien"]["url"], "/a-propos#roadmap")
        for s in data["sections"]:
            for i in s["services"]:
                self.assertFalse(i.get("absent"), i["id"])
                if i.get("url"):
                    st = next(x for x in data["services"] if x["id"] == i["id"])
                    self.assertEqual(st["etat"], "actif", i["id"])
        # retour au portail depuis chaque page de fygo-ui
        for p in ("/dashboard", "/supervision", "/a-propos", "/dashboard/veille"):
            self.assertRegex(pages[p], r'<a href="/"[^>]*>', p)
        for p in ("/missions", "/import", "/labo", "/connexion"):              # navigation commune construite par ui.js
            self.assertIn('/static/ui.js', pages[p], p)
            self.assertIn("FYGO.nav()", pages[p], p)
        self.assertIn('["/", "Portail"]', pages["/static/ui.js"])
        self.assertIn("catch (e)", pages["/static/ui.js"])                  # retour affiché même si /api/session échoue

    def test_page_renders_sections_from_api_only(self):
        html = (ROOT / "fygo" / "portal.html").read_text()
        self.assertIn("D.sections", html)
        self.assertIn("etat_public", html)
        self.assertNotIn("innerHTML", html)
        hrefs = set(re.findall(r'href="([^"]+)"', html))                  # adresses en dur : les seuls accès rapides V0.11
        # V0.28 : navigation réduite (Assistant, Documents, Missions, Aide, Administration), 4 actions d'accueil, bloc
        # Administration (les 8 entrées V0.24 y restent, rattachées au registre par data-id) et pages du portail (aide, signalement)
        self.assertEqual(hrefs, {"http://127.0.0.1:8092/", "/import", "/missions", "#sec-outils", "/labo", "/observatoire", "/surveillance",
                                 "#sec-securite", "/aide", "#admin", "/signaler", "/signalements", "/dashboard", "/a-propos"})
        self.assertEqual(html.count('class="homecard" data-act='), 4)                   # A2 : quatre actions, désactivées si le service ne répond pas


if __name__ == "__main__":
    unittest.main()
