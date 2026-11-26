"""Portail V0.11 : champs obligatoires, « code disponible » ≠ « fonction utilisable », pas de fausse carte, recherche par
intention (jeu d'évaluation evals/portail_intentions_v011.json) et réponse honnête quand aucun service ne correspond."""
import json
import threading
import unittest
import urllib.parse
import urllib.request
from unittest import mock

from fygo import portal
from fygo.version import ROOT
from fygo.web import make_server
from tests.test_core import Base


class Cfg:
    """Configuration minimale : seule la méthode get(clé pointée, défaut) est utilisée par le portail."""

    def __init__(self, raw):
        self.raw = raw

    def get(self, dotted, default=None):
        node = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def svc(**kw):
    base = {"id": "aa", "nom": "A", "description": "d", "categorie": "donnees", "maturite": "experimental", "acces": "local",
            "limites": "aucune connue"}
    return portal.validate({**base, **kw})


def quiet():
    """Neutralise les sondes réseau et systemd (tests reproductibles, aucune requête vers la production)."""
    return (mock.patch.object(portal, "_units", lambda n: {}), mock.patch.object(portal, "_http", lambda u: (False, "test")),
            mock.patch.object(portal, "_version", lambda u: None))


class TestFields(unittest.TestCase):
    def test_limits_required_and_new_fields_validated(self):
        with self.assertRaises(portal.Invalid):
            portal.validate({"id": "aa", "nom": "A", "description": "d", "categorie": "donnees", "maturite": "production", "acces": "local"})
        self.assertEqual(svc(option="chat.outils_donnees")["option"], "chat.outils_donnees")
        self.assertEqual(svc(option="ui.auth=session & ui.actions")["option"], "ui.auth=session & ui.actions")
        for bad in ("chat", "chat.outils donnees", "a.b=c d", "paths.api_key", "chat.secret", "x.token=1", "a.b & c.d & e.f & g.h",
                    "chat.outils_donnees; rm -rf /"):
            with self.assertRaises(portal.Invalid, msg=bad):
                svc(option=bad)
        for bad in ("Data_Analyse", "data-analyse", "x"):
            with self.assertRaises(portal.Invalid, msg=bad):
                svc(outil=bad)
        for bad in ("../fygo/x.py", "/etc/passwd"):
            with self.assertRaises(portal.Invalid, msg=bad):
                svc(module=bad)
        with self.assertRaises(portal.Invalid):                          # un service prévu ne se présente pas comme utilisable
            svc(maturite="prevu", commande="python3 -m fygo report")

    def test_real_registry_has_every_required_field(self):
        ok, rej = portal.load()
        self.assertEqual(rej, [])
        for s in ok:
            for k in ("nom", "description", "categorie", "maturite", "acces", "limites"):
                self.assertTrue(s.get(k, "").strip(), (s["id"], k))
            self.assertTrue(s.get("url") or s.get("commande") or s.get("option") or s.get("doc") or s["maturite"] == "prevu",
                            f"{s['id']} : ni interface, ni commande, ni réglage, ni document")
            if s.get("module"):
                self.assertTrue((ROOT / s["module"]).is_file(), s["module"])

    def test_payload_fields_for_every_service(self):
        a, b, c = quiet()
        with a, b, c:
            data = portal.payload(paths=[portal.REGISTRY])
        self.assertEqual(set(data["statuts"]), {"production", "experimental", "desactive", "prevu"})
        for s in data["services"]:
            self.assertIn(s["statut"], portal.STATUTS, s["id"])
            self.assertIn(s["disponibilite"], portal.DISPONIBILITES, s["id"])
            self.assertIn(s["code"]["etat"], ("present", "absent", "non-verifie"), s["id"])
            self.assertTrue(s["autorisation"], s["id"])
            self.assertTrue(s["limites"], s["id"])
            self.assertIn("dependances", s)


class TestCodeVersusFunction(unittest.TestCase):
    """« Code disponible » et « fonction utilisable » sont distincts : data_analyse existe mais est désactivé."""

    def test_option_off_means_disabled_with_code_present(self):
        s = svc(id="chat-donnees", outil="data_analyse", option="chat.outils_donnees")
        for cfg in (Cfg({}), Cfg({"chat": {"outils_donnees": False}}), Cfg({"chat": {"outils_donnees": "true"}})):
            st = portal.probe([s], "v", cfg=cfg)["chat-donnees"]
            self.assertEqual((st["etat"], st["statut"], st["disponibilite"]), ("desactive", "desactive", "sur-activation"))
            self.assertEqual(st["code"]["etat"], "present")                 # l'outil existe bien dans chat/tools.py
            self.assertFalse(st["option_etat"]["remplie"])
        st = portal.probe([s], "v", cfg=Cfg({"chat": {"outils_donnees": True}}))["chat-donnees"]
        self.assertEqual((st["etat"], st["disponibilite"], st["statut"]), ("sans-interface", "chat", "experimental"))

    def test_real_registry_data_analyse_chat_disabled_by_repo_config(self):
        ok, _ = portal.load()
        e = next(s for s in ok if s["id"] == "analyse-donnees-chat")
        self.assertEqual((e["outil"], e["option"]), ("data_analyse", "chat.outils_donnees"))
        from fygo.config import Config
        cfg = Config(ROOT / "fygo.toml")
        if cfg.get("chat.outils_donnees", False) is not True:            # réglage livré : désactivé
            st = portal.probe([e], "v", cfg=cfg)["analyse-donnees-chat"]
            self.assertEqual(st["etat"], "desactive")
        cli = next(s for s in ok if s["id"] == "analyse-donnees")         # la commande, elle, est utilisable
        self.assertEqual(portal.probe([cli], "v", cfg=cfg)["analyse-donnees"]["disponibilite"], "commande")

    def test_option_value_condition_and_no_value_leak(self):
        s = svc(id="ident", option="ui.auth=session")
        st = portal.probe([s], "v", cfg=Cfg({"ui": {"auth": "motdepasse-secret"}}))["ident"]
        self.assertEqual(st["etat"], "desactive")
        self.assertNotIn("motdepasse-secret", json.dumps(st, ensure_ascii=False))   # aucune valeur de réglage recopiée
        self.assertIn("différent de « session »", st["detail"])

    def test_missing_code_is_never_usable(self):
        cases = [svc(id="c1", commande="python3 -m fygo nexistepas"), svc(id="c2", outil="outil_inexistant"),
                 svc(id="c3", module="fygo/absent.py"), svc(id="c4", commande="python3 scripts/absent.py")]
        with mock.patch.object(portal, "subcommands", lambda: {"report", "data"}):
            st = portal.probe(cases, "v", cfg=Cfg({}))
        for k in ("c1", "c2", "c3", "c4"):
            self.assertEqual(st[k]["code"]["etat"], "absent", k)
            self.assertEqual(st[k]["etat"], "indisponible", k)
            self.assertNotIn(st[k]["disponibilite"], ("immediate", "commande", "chat"), k)

    def test_real_registry_code_present(self):
        ok, _ = portal.load()
        a, b, c = quiet()
        with a, b, c:
            st = portal.probe(ok, "v", cfg=Cfg({}))
        self.assertEqual([k for k, v in st.items() if v["code"]["etat"] == "absent"], [])


class TestNoFakeCard(unittest.TestCase):
    """Jamais « actif » sans vérification réelle ; jamais de lien vers un service non vérifié."""

    def test_unverified_page_is_not_active(self):
        st = portal.probe([svc(id="pp", url="/dashboard", sonde="route")], "v", cfg=Cfg({}))["pp"]
        self.assertEqual(st["etat"], "non-verifie")
        self.assertNotEqual(st["disponibilite"], "immediate")

    def test_active_unit_but_dead_url_is_unavailable(self):
        s = svc(id="chat", url="http://127.0.0.1:8092/", vue="interface", sonde="systemd:fygo-chat.service")
        with mock.patch.object(portal, "_units", lambda n: {"fygo-chat.service": "active"}), \
                mock.patch.object(portal, "_http", lambda u: (False, "ConnectionRefusedError")):
            st = portal.probe([s], "v", cfg=Cfg({}))["chat"]
        self.assertEqual(st["etat"], "indisponible")
        self.assertIn("8092", st["detail"])
        with mock.patch.object(portal, "_units", lambda n: {"fygo-chat.service": "active"}), \
                mock.patch.object(portal, "_http", lambda u: (True, "HTTP 200")):
            st = portal.probe([s], "v", cfg=Cfg({}))["chat"]
        self.assertEqual((st["etat"], st["disponibilite"]), ("actif", "immediate"))
        self.assertIn("adresse vérifiée", st["detail"])

    def test_timer_active_but_page_missing_is_unavailable(self):
        s = svc(id="veille", url="/dashboard/veille", vue="interface", sonde="systemd:fygo-intel-collect.timer")
        with mock.patch.object(portal, "_units", lambda n: {"fygo-intel-collect.timer": "active"}), \
                mock.patch.object(portal, "_page", lambda u: (404, "")):
            st = portal.probe([s], "v", base="http://127.0.0.1:1", cfg=Cfg({}))["veille"]
        self.assertEqual(st["etat"], "indisponible")
        with mock.patch.object(portal, "_units", lambda n: {"fygo-intel-collect.timer": "active"}), \
                mock.patch.object(portal, "_page", lambda u: (200, "<html>")):
            st = portal.probe([s], "v", base="http://127.0.0.1:1", cfg=Cfg({}))["veille"]
        self.assertEqual(st["etat"], "actif")
        self.assertIn("page vérifiée", st["detail"])

    def test_disabled_beats_active_probe(self):
        s = svc(id="xx", url="/dashboard", sonde="route", option="routing.advisory")
        with mock.patch.object(portal, "_page", lambda u: (200, "<html>")):
            st = portal.probe([s], "v", base="http://127.0.0.1:1", cfg=Cfg({"routing": {"advisory": False}}))["xx"]
        self.assertEqual(st["etat"], "desactive")

    def test_page_only_links_active_services(self):
        html = (ROOT / "fygo" / "portal.html").read_text()
        self.assertIn('href&&s.etat==="actif"', html)                       # « Ouvrir » seulement pour un service vérifié
        self.assertNotIn('s.etat!=="arrete"){act=el("a"', html)            # ancienne règle (lien pour tout sauf « arrêté »)
        self.assertNotIn("innerHTML", html)
        self.assertIn("/api/portal/recherche", html)
        for sid in ("fygo-chat", "console-missions", "documents-web", "mcp-client", "labo-modeles", "observatoire", "surveillance", "identite-web"):
            self.assertIn(f'data-id="{sid}"', html)                        # V0.24 : navigation commune à 8 entrées rattachées au registre (état vérifié)
        reg = (ROOT / "fygo" / "services.toml").read_text()
        for url in ('url = "/dashboard"', 'url = "/supervision"', 'url = "/a-propos"'):   # sorties de l'en-tête : toujours au registre (sections, catalogue)
            self.assertIn(url, reg)


class TestIntentSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.services, _ = portal.load()
        a, b, c = quiet()
        with a, b, c:
            cls.states = portal.probe(cls.services, "v", cfg=Cfg({}))

    def run_set(self, name):
        cases = json.loads((ROOT / "evals" / name).read_text())["intentions"]
        good, fp = 0, 0
        for c in cases:
            got = [r["id"] for r in portal.search(c["q"], self.services, self.states)["resultats"]]
            if c["attendu"]:
                good += bool(got) and got[0] in c["attendu"]
            else:
                good += not got
                fp += bool(got)
        return good, fp, len(cases)

    def test_evaluation_set(self):
        good, fp, n = self.run_set("portail_intentions_v011.json")
        self.assertEqual(fp, 0)                                            # jamais un service inadapté quand rien ne correspond
        self.assertGreaterEqual(good, n - 1, f"{good}/{n}")                # mesuré : 22/22 le 20/11

    def test_control_set(self):
        good, fp, n = self.run_set("portail_intentions_v011_controle.json")
        self.assertEqual(fp, 0)
        self.assertGreaterEqual(good, n - 2, f"{good}/{n}")                # mesuré : 13/14 le 20/11 (9/14 au premier passage)

    def test_mandatory_intents(self):
        expect = {"analyser un Excel": "analyse-donnees", "modifier une image": "creative-edition",
                  "reprendre une mission": "missions-reprise", "générer une image": "creative",
                  "poser une question sur mes documents": "fygo-chat", "suivre la santé du système": "tableau-de-bord"}
        for q, sid in expect.items():
            self.assertEqual(portal.search(q, self.services, self.states)["resultats"][0]["id"], sid, q)

    def test_honest_no_match(self):
        for q in ("comparer deux PDF", "réserver un billet de train", "fusionner deux fichiers Excel", "transcrire un enregistrement audio"):
            r = portal.search(q, self.services, self.states)
            self.assertEqual(r["resultats"], [], q)
            self.assertIn("Aucun service", r["message"], q)
        self.assertIn("comparer", portal.search("comparer deux PDF", self.services)["message"])   # mots tels que tapés, pas des racines

    def test_disabled_ranked_after_usable_equivalent(self):
        r = portal.search("analyser un Excel", self.services, self.states)["resultats"]
        ids = [x["id"] for x in r]
        self.assertLess(ids.index("analyse-donnees"), ids.index("analyse-donnees-chat"))

    def test_bounded_and_inert(self):
        r = portal.search("<script>alert(1)</script>" * 50, self.services)
        self.assertLessEqual(len(r["q"]), 200)
        self.assertEqual(r["resultats"], [])
        self.assertEqual(portal.search("", self.services)["resultats"], [])


class TestRouteV011(Base):
    def test_search_endpoint(self):
        srv = make_server(self.sys, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        a, b, c = quiet()
        try:
            with a, b, c:
                portal._cache.update(t=0.0, data=None)
                r = json.loads(urllib.request.urlopen(base + "/api/portal/recherche?q=" + urllib.parse.quote("analyser un Excel"), timeout=30).read())
                none = json.loads(urllib.request.urlopen(base + "/api/portal/recherche?q=" + urllib.parse.quote("comparer deux PDF"), timeout=30).read())
                data = json.loads(urllib.request.urlopen(base + "/api/portal", timeout=30).read())
                portal._cache.update(t=0.0, data=None)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(r["resultats"][0]["id"], "analyse-donnees")
        self.assertEqual(none["resultats"], [])
        self.assertTrue(none["message"])
        st = {s["id"]: s for s in data["services"]}
        self.assertEqual(st["analyse-donnees-chat"]["etat"], "desactive")   # configuration de test : réglage absent
        self.assertEqual(st["portail"]["etat"], "actif")                    # page réellement demandée à cette instance


if __name__ == "__main__":
    unittest.main()


class TestApiRouteStillProbed(unittest.TestCase):
    def test_api_page_declared_route_is_requested(self):
        """Régression vue à l'essai du 20/11 : la passerelle /v1/models (vue « api », sonde « route ») doit être demandée."""
        s = svc(id="passerelle", url="/v1/models", vue="api", sonde="route")
        seen = []
        with mock.patch.object(portal, "_page", lambda u: (seen.append(u), (401, ""))[1]):
            st = portal.probe([s], "v", base="http://127.0.0.1:1", cfg=Cfg({}))["passerelle"]
        self.assertEqual(seen, ["http://127.0.0.1:1/v1/models"])
        self.assertEqual(st["etat"], "actif")
