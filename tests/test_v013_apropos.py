"""V0.13, chantier A : rubrique « À propos » — cinq niveaux d'état, architecture, aucune valeur inventée (docs/V013-APROPOS.md)."""
import json
import os
import re
import subprocess
import threading
import time
import unittest
import urllib.request
from unittest import mock

from fygo import apropos, portal
from fygo.version import ROOT, declared
from fygo.web import make_server
from tests.test_core import Base

HTML = (ROOT / "fygo" / "apropos.html").read_text()


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True).stdout.strip()


class FakeCfg:
    def __init__(self, raw):
        self.raw = raw

    def get(self, dotted, default=None):
        node = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def models(self):
        return {}


class TestNiveaux(Base):
    def setUp(self):
        super().setUp()
        apropos._cache.update(t=0.0, data=None)

    def test_cinq_niveaux_separes_et_sources(self):
        with mock.patch.object(apropos, "_systemd", lambda u: None):
            d = apropos.payload(self.sys)
        n = d["niveaux"]
        self.assertEqual(set(n), {"publiee", "main", "deploye", "fonctions", "experimental"})
        for k in ("publiee", "main", "deploye", "fonctions"):
            self.assertTrue(n[k]["source"], k)
        self.assertEqual(n["publiee"]["version"], declared()[0])
        from fygo.version import info as version_info                 # V0.16 : déduite des étiquettes candidates (pas de None figé)
        self.assertEqual(n["main"]["developpement_declare"], version_info()["development"])
        ref = "main" if git("rev-parse", "-q", "--verify", "refs/heads/main") else "HEAD"
        self.assertEqual(n["main"]["commit"], git("rev-parse", "--short", ref))
        # la version publiée et le code sur main sont deux choses : les candidates ne sont jamais la version publiée
        self.assertNotIn(n["publiee"]["etiquette"], [c["etiquette"] for c in n["publiee"]["candidates"]])
        for x in n["experimental"]:
            self.assertIn(x["nature"], ("simulé", "expérimental"))
            self.assertTrue(x["source"])
            self.assertEqual(bool(x.get("historique")), x["source"].startswith("docs/V0.2.md"))   # l'historique reste marqué

    def test_deploye_systemd_illisible_ne_devine_rien(self):
        with mock.patch.object(apropos, "_systemd", lambda u: None):
            dep = apropos.deployed()
        self.assertFalse(dep["systemd_lisible"])
        self.assertEqual(dep["interface"]["commit_charge"], apropos.CHARGE["commit"])
        self.assertIn("réel", dep["interface"]["methode"])
        for s in dep["services"]:
            self.assertEqual(s["etat"], "inconnu")
            self.assertIsNone(s["commit"])

    def test_deploye_commit_deduit_et_marque_comme_tel(self):
        now = str(int(time.time()) + 5)
        fake = {"fygo-ui.service": {"Id": "fygo-ui.service", "ActiveState": "active", "ActiveEnterTimestamp": "@" + now,
                                    "WorkingDirectory": str(ROOT), "UnitFileState": "enabled"},
                "fygo-watch.timer": {"Id": "fygo-watch.timer", "ActiveState": "active", "ActiveEnterTimestamp": "@" + now}}
        with mock.patch.object(apropos, "_systemd", lambda u: fake):
            dep = apropos.deployed()
        by = {s["unite"]: s for s in dep["services"]}
        self.assertEqual(by["fygo-ui.service"]["commit"], git("rev-parse", "--short", "HEAD"))
        self.assertIn("déduit", by["fygo-ui.service"]["methode"])
        self.assertEqual(by["fygo-ui.service"]["commits_posterieurs"], 0)
        self.assertIn("minuterie", by["fygo-watch.timer"]["methode"])
        self.assertIsNone(by["fygo-watch.timer"]["commit"])
        self.assertEqual(by["fygo-chat.service"]["detail"], "unité absente")

    def test_fonctions_jamais_de_secret_ni_de_chemin(self):
        cfg = FakeCfg({"brain": {"mode": "local-only"}, "knowledge": {"bilingual": {"enabled": False}, "rerank": True},
                       "ui": {"auth": "une valeur longue avec espaces et /chemin"}})
        with mock.patch.dict(os.environ, {"FYGO_CONFIG": "/home/x/secret.toml", "FYGO_PROFILE": "cpu"}):
            f = apropos.functions(cfg)
        by = {r["cle"]: r for r in f["reglages"]}
        self.assertEqual(by["brain.mode"]["valeur"], "local-only")
        self.assertIs(by["knowledge.bilingual.enabled"]["active"], False)
        self.assertEqual(by["ui.auth"]["valeur"], "valeur non affichée")
        self.assertIsNone(by["routing.advisory"]["active"])                 # absent : jamais présenté comme activé ou non
        env = {e["nom"]: e["valeur"] for e in f["environnement"]}
        self.assertEqual(env["FYGO_CONFIG"], "défini")
        self.assertEqual(env["FYGO_PROFILE"], "cpu")
        self.assertFalse(any(apropos.SENSITIVE.search(r["cle"]) for r in f["reglages"]))
        self.assertNotIn("secret.toml", json.dumps(f))

    def test_modele_simule_classe_simule(self):
        from fygo.config import Config
        x = apropos.experimental(Config())
        sims = [i["nom"] for i in x if i["nature"] == "simulé"]
        self.assertIn("sim-expert", sims)


class TestArchitecture(Base):
    def test_aucune_mesure_inventee(self):
        arch = apropos.architecture(self.sys, None)                         # base de test vide : rien n'est mesuré
        for n in arch["noeuds"]:
            self.assertEqual(n["mesures"], [], n["id"])
            self.assertTrue(n["mesure_statut"].startswith("non mesuré"), n["id"])
            self.assertNotEqual(n["etat"], "actif", n["id"])                 # aucune unité lisible : jamais « actif »

    def test_mesure_reelle_datee_et_sourcee(self):
        self.sys.store.bench_add("modele-x", "vulkan", "tg128", 61.6, "t/s")
        arch = apropos.architecture(self.sys, None)
        llm = next(n for n in arch["noeuds"] if n["id"] == "llm")
        self.assertEqual(llm["mesure_statut"], "mesuré")
        m = llm["mesures"][0]
        self.assertEqual(m["valeur"], 61.6)
        self.assertRegex(m["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("bench", m["source"])

    def test_etat_depuis_systemd(self):
        units = {"fygo-llm.service": {"etat": "active"}, "fygo-chat.service": {"etat": "inactive"}}
        by = {n["id"]: n for n in apropos.architecture(self.sys, units)["noeuds"]}
        self.assertEqual(by["llm"]["etat"], "actif")
        self.assertEqual(by["chat"]["etat"], "arrêté")
        self.assertEqual(by["ui"]["etat"], "inconnu")                       # unité absente des données : non vérifiée

    def test_references_internes_valides(self):
        arch = apropos.architecture(self.sys, None)
        ids = {n["id"] for n in arch["noeuds"]}
        for n in arch["noeuds"]:
            self.assertTrue(set(n["dependances"]) <= ids, n["id"])
            for d in n["docs"]:
                self.assertTrue((ROOT / d["chemin"]).is_file(), d["chemin"])
            for f in n["fichiers"]:
                self.assertTrue((ROOT / f).exists(), f)
            self.assertTrue(n["docs"], f"{n['id']} : aucune documentation")
        for f in arch["flux"]:
            self.assertIn(f["de"], ids)
            self.assertIn(f["vers"], ids)
        for p in apropos.proofs():
            self.assertTrue((ROOT / p["chemin"]).is_file(), p["chemin"])
        reg = {s["id"] for s in portal.load()[0]}
        for n in arch["noeuds"]:
            if n["service"]:
                self.assertIn(n["service"], reg, n["id"])

    def test_constats_coherence_version(self):
        pub = {"version": "0.7.0", "etiquette": "v0.7.0", "date": "2026-11-17", "candidates": []}
        main = {"ref": "main", "developpement_declare": "0.1", "commits_non_publies": 3}
        textes = " ".join(c["texte"] for c in apropos.findings(pub, main))
        self.assertIn("0.1", textes)                                          # V0.1x documentées > 0.1 déclarée
        self.assertIn("3 commits", textes)


class TestPage(Base):
    def test_html_sans_ressource_externe_et_accessible(self):
        self.assertNotRegex(HTML, r"<link\b|@import|<iframe")
        for url in re.findall(r"""(?:src|href)\s*=\s*["']([^"']+)""", HTML):
            self.assertTrue(url.startswith(("/", "#", "http://127.0.0.1")), url)
        for url in re.findall(r"https?://[^\s'\"`)]+", HTML):
            self.assertTrue(url.startswith(("http://127.0.0.1", "http://www.w3.org/2000/svg")), url)
        self.assertIn('lang="fr"', HTML)
        self.assertEqual(HTML.count('role="tabpanel"'), 3)
        for t in ("Découvrir", "Comprendre", "Explorer"):
            self.assertIn(t, HTML)
        for anchor in ("guide", "roadmap", "aide"):                          # ancres vérifiées par le portail : conservées
            self.assertIn(f'id="{anchor}"', HTML)
        self.assertNotIn("innerHTML", HTML)
        self.assertIn("aria-live", HTML)
        self.assertIn("max-width:820px", HTML)

    def test_routes(self):
        apropos._cache.update(t=0.0, data=None)
        srv = make_server(self.sys, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        get = lambda p: urllib.request.urlopen(base + p, timeout=60).read().decode()
        try:
            with mock.patch.object(apropos, "_systemd", lambda u: None):
                self.assertIn('id="comprendre"', get("/a-propos"))
                self.assertIn('id="comprendre"', get("/dashboard/decouvrir"))
                self.assertIn("Fiche d'identité", get("/a-propos/classique"))    # ancienne page conservée intacte
                d = json.loads(get("/api/apropos"))
            self.assertIn("niveaux", d)
            self.assertTrue(d["architecture"]["noeuds"])
        finally:
            srv.shutdown()
            srv.server_close()
            apropos._cache.update(t=0.0, data=None)


if __name__ == "__main__":
    unittest.main()
