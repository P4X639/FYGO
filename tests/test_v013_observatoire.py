"""V0.13 — Observatoire IA : collecte (réponses HTTP simulées, aucun accès réseau), cache conditionnel et quotas,
déduplication et historique, fraîcheur, variations de prix, tarif absent ≠ 0, renommage, source indisponible, liens,
contenu hostile, simulateur, scores GitHub."""
import json
import tempfile
import unittest
from pathlib import Path

from fygo.intel import observatoire as ob
from fygo.intel.db import IntelDB
from fygo.intel.sources import SourceError

DAY = 86400.0
T0 = 1_795_000_000.0


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


class Net:
    """Transport simulé : préfixe d'URL → (statut, en-têtes, corps) ; journalise les requêtes et leurs en-têtes."""

    def __init__(self, routes=None):
        self.routes, self.calls = dict(routes or {}), []

    def __call__(self, url, headers, timeout, max_bytes):
        self.calls.append((url, dict(headers)))
        for pre, resp in sorted(self.routes.items(), key=lambda kv: -len(kv[0])):
            if url.startswith(pre):
                r = resp(url, headers) if callable(resp) else resp
                st, h, body = r
                return st, h, body if isinstance(body, bytes) else json.dumps(body).encode()
        return 404, {}, b""


def repo(name, stars, created="2026-10-01T00:00:00Z", **kw):
    return {"full_name": name, "html_url": f"https://github.com/{name}", "description": kw.pop("description", "local llm inference gguf"),
            "stargazers_count": stars, "forks_count": kw.pop("forks", 10), "open_issues_count": 5, "license": {"spdx_id": "MIT"},
            "language": "Python", "topics": kw.pop("topics", ["llm"]), "created_at": created, "pushed_at": "2026-11-20T00:00:00Z",
            "archived": False, "fork": kw.pop("fork", False), **kw}


def router(price_in="0.000001", price_out="0.000002", models=None, gh=None):
    models = models if models is not None else [{"id": "acme/m1", "name": "Acme M1", "canonical_slug": "acme/m1-2026", "context_length": 8192,
                                                 "pricing": {"prompt": price_in, "completion": price_out}}]
    return {
        "https://openrouter.ai/api/v1/models": (200, {}, {"data": models}),
        "https://api.github.com/search/": (200, {"x-ratelimit-remaining": "9", "x-ratelimit-resource": "search"},
                                           {"items": gh if gh is not None else [repo("a/fast", 3000)]}),
        "https://api.github.com/repos/": (200, {"x-ratelimit-remaining": "50", "x-ratelimit-resource": "core",
                                                "link": '<https://api.github.com/x?per_page=1&page=42>; rel="last"'}, [{}]),
        "https://huggingface.co/api/models": (200, {}, []),
        "https://raw.githubusercontent.com/": (200, {}, {"leaderboards": []}),
        "https://datasets-server.huggingface.co/": (200, {}, {"rows": []}),
    }


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = IntelDB(Path(self.tmp.name) / "intel.db")
        self.clock = Clock()
        self.net = Net(router())
        self.o = ob.Observatoire(self.db, transport=self.net, clock=self.clock, sleep=lambda s: None, pause={})

    def tearDown(self):
        self.db.db.close()
        self.tmp.cleanup()


class TestCalculs(unittest.TestCase):
    def test_variation(self):
        self.assertEqual(ob.variation(12, 10), 20.0)
        self.assertEqual(ob.variation(5, 10), -50.0)
        self.assertIsNone(ob.variation(None, 10))
        self.assertIsNone(ob.variation(10, None))
        self.assertIsNone(ob.variation(10, 0))           # précédent gratuit : variation non calculable, pas l'infini

    def test_tarif_absent_n_est_jamais_zero(self):
        self.assertIsNone(ob.per_million(None))
        self.assertIsNone(ob.per_million("-1"))          # prix variable OpenRouter
        self.assertIsNone(ob.per_million("abc"))
        self.assertEqual(ob.per_million("0"), 0.0)       # gratuit DÉCLARÉ par la source
        self.assertEqual(ob.per_million("0.000003"), 3.0)
        r = ob.simulate({"entree": None, "sortie": 2.0}, 100, 1000, 100)
        self.assertIsNone(r["cout"])
        self.assertIn("non calculable", r["raison"])

    def test_simulateur_reference_reproductible(self):
        p = {"entree": 3.0, "sortie": 15.0, "cache_lecture": 0.3}
        a = ob.simulate(p, **ob.REFERENCE_SCENARIO)
        self.assertEqual(a["cout"], ob.simulate(p, **ob.REFERENCE_SCENARIO)["cout"])
        self.assertAlmostEqual(a["cout"], 1000 * (2000 * 3.0 + 500 * 15.0) / 1e6)
        c = ob.simulate(p, 1000, 2000, 500, 0.5)
        self.assertAlmostEqual(c["cout"], 1000 * (1000 * 3.0 + 1000 * 0.3 + 500 * 15.0) / 1e6)
        d = ob.simulate({"entree": 3.0, "sortie": 15.0}, 1000, 2000, 500, 0.5)   # cache non publié → borne haute affichée
        self.assertAlmostEqual(d["cout"], a["cout"])
        self.assertTrue(any("borne haute" in h for h in d["hypotheses"]))
        self.assertIsNone(ob.simulate(p, 1, 1, 1, 1.5)["cout"])

    def test_cout_local_sans_mesure_de_puissance(self):
        o = ob.Observatoire.__new__(ob.Observatoire)
        self.assertIsNone(o.local_cost(None, 100)["cout"])
        r = o.local_cost(50, 1000)
        self.assertIsNone(r["cout"])
        self.assertEqual(r["duree_s"], 20)
        self.assertAlmostEqual(o.local_cost(50, 1000, 100, 0.25)["cout"], 100 * 20 / 3600 / 1000 * 0.25, places=6)

    def test_score_popularite_explicable_et_couverture(self):
        m = {"nom": "a/b", "etoiles": 1000, "forks": 50, "age_jours": 100, "commits_30j": None, "contributeurs": None}
        p = ob.popularity(m)
        self.assertLess(p["couverture_pct"], 100)
        self.assertTrue(any(x["etat"] == "non disponible" and x["critere"] == "croissance_30j" for x in p["parties"]))
        full = ob.popularity(dict(m, commits_30j=100, contributeurs=50, croissance_7j={"absolue": 100, "relative_pct": 10.0},
                                  croissance_30j={"absolue": 400, "relative_pct": 66.7}))
        self.assertEqual(full["couverture_pct"], 100)
        self.assertTrue(0 <= full["score"] <= 100)

    def test_anomalies_prudentes(self):
        m = {"nom": "x/llm", "etoiles": 9000, "contributeurs": 1, "commits_30j": 0, "age_jours": 20, "fork": True,
             "jours_depuis_push": 200, "croissance_7j": {"absolue": 900, "relative_pct": 40.0}, "croissance_30j": {"absolue": 1000, "relative_pct": 50.0}}
        a = ob.anomalies(m, [m, {"nom": "y/LLM"}])
        txt = " ".join(a)
        for mot in ("fork", "abandon", "à vérifier", "7 derniers jours", "emballement", "doublon"):
            self.assertIn(mot, txt)
        self.assertNotIn("manipulation prouvée", txt)
        self.assertIn("aucune conclusion", txt)


class TestLiensEtContenuHostile(Base):
    def test_safe_url(self):
        for bad in ("javascript:alert(1)", "data:text/html,x", "vbscript:x", "//evil.example", "https://a.b/\"onmouseover=x",
                    "https://a.b/<script>", " ", None, 42, "file:///etc/passwd"):
            self.assertEqual(ob.safe_url(bad), "", bad)
        self.assertEqual(ob.safe_url("https://github.com/a/b"), "https://github.com/a/b")

    def test_contenu_injecte_nettoye(self):
        evil = repo("e/vil", 100, description='<script>alert(1)</script><img src=x onerror=alert(2)>bonjour',
                    html_url="javascript:alert(3)", topics=["<b>x</b>"])
        self.net.routes = router(gh=[evil])
        self.o.collect(["github"])
        d = self.o.github()[0]
        self.assertNotIn("<", d["description"] + "".join(d["topics"]))
        self.assertNotIn("alert(1)", d["description"])
        self.assertEqual(d["url"], "")                    # lien javascript: refusé
        row = self.db.one("SELECT url FROM obs_records WHERE key='e/vil'")
        self.assertEqual(row["url"], "")

    def test_page_echappe_et_filtre(self):
        html = (Path(ob.__file__).parent / "observatoire.html").read_text()
        self.assertIn("const esc", html)
        self.assertIn('protocol === "https:"', html)
        self.assertNotIn("cdn", html.lower())
        self.assertNotRegex(html, r'src="https?://')
        self.assertNotIn("eval(", html)


class TestCollecte(Base):
    def test_cache_conditionnel_etag(self):
        calls = []

        def resp(url, headers):
            calls.append(headers.get("If-None-Match"))
            return (304, {}, b"") if headers.get("If-None-Match") == '"v1"' else (200, {"etag": '"v1"'}, {"data": []})
        self.net.routes = {"https://openrouter.ai/": resp}
        self.o.collect(["tarifs"])
        r = self.o.collect(["tarifs"])
        self.assertEqual(calls, [None, '"v1"'])
        self.assertEqual(r["reponses_en_cache"], 1)

    def test_hote_non_approuve_et_http(self):
        with self.assertRaises(SourceError):
            self.o.http.get("https://evil.example/x")
        with self.assertRaises(SourceError):
            self.o.http.get("http://api.github.com/x")

    def test_quota_github_respecte(self):
        self.net.routes = {"https://api.github.com/search/": (200, {"x-ratelimit-remaining": "1", "x-ratelimit-resource": "search",
                                                                    "x-ratelimit-reset": str(T0 + 3600)}, {"items": []})}
        self.o.http.get("https://api.github.com/search/repositories?q=a")
        with self.assertRaises(SourceError) as e:
            self.o.http.get("https://api.github.com/search/repositories?q=b")
        self.assertIn("quota", str(e.exception))
        self.assertEqual(len(self.net.calls), 1)

    def test_deduplication_et_historique(self):
        self.o.collect(["tarifs"])
        self.clock.t += 3600
        self.o.collect(["tarifs"])
        self.assertEqual(len(self.o.history("tarifs", "acme/m1")), 1)      # inchangé : vérifié, pas dupliqué
        r = self.o.latest("tarifs", "acme/m1")[0]
        self.assertEqual(r["verified"], T0 + 3600)
        self.assertEqual(r["first_seen"], T0)
        for k in ("source", "url", "confidence", "validity"):
            self.assertTrue(r[k])

    def test_variations_de_prix_sur_historique(self):
        self.o.collect(["tarifs"])
        p = self.o.prices()[0]
        self.assertIsNone(p["variation_30j"]["entree"])
        self.assertIn("non disponible", p["variation_30j_note"])
        self.clock.t += 31 * DAY
        self.net.routes = router(price_in="0.0000012", price_out="0.0000015")
        self.o.collect(["tarifs"])
        p = self.o.prices()[0]
        self.assertEqual(p["entree"], 1.2)
        self.assertEqual(p["variation_30j"], {"entree": 20.0, "sortie": -25.0})
        self.assertEqual(p["variation_precedent"], {"entree": 20.0, "sortie": -25.0})
        self.assertIsNone(p["variation_90j"]["entree"])
        ev = self.db.rows("SELECT * FROM obs_events WHERE section='tarifs'")
        self.assertEqual(len(ev), 2)                          # entrée et sortie : deux changements ≥ 10 %

    def test_tarif_absent_reste_absent(self):
        self.net.routes = router(models=[{"id": "acme/x", "pricing": {"prompt": "-1"}}])
        self.o.collect(["tarifs"])
        p = self.o.prices()[0]
        self.assertIsNone(p["entree"])
        self.assertIsNone(p["sortie"])

    def test_renommage_et_retrait(self):
        self.o.collect(["tarifs"])
        self.clock.t += DAY
        self.net.routes = router(models=[{"id": "acme/m1-pro", "canonical_slug": "acme/m1-2026", "pricing": {"prompt": "0.000001", "completion": "0.000002"}}])
        self.o.collect(["tarifs"])
        rows = {r["modele"]: r for r in self.o.prices()}
        self.assertEqual(rows["acme/m1-pro"]["renomme_depuis"], "acme/m1")
        self.assertEqual(rows["acme/m1"]["validite"], "renommé → acme/m1-pro")

    def test_source_indisponible_garde_le_dernier_resultat(self):
        self.o.collect(["tarifs"])
        self.clock.t += 3 * DAY
        self.net.routes = {}                                   # tout répond 404
        r = self.o.collect(["tarifs"])
        self.assertEqual(r["etat"], "échec")                      # V0.17 : aucune section aboutie (avant : « partiel »)
        self.assertEqual(len(self.o.prices()), 1)              # dernier résultat valide conservé
        f = self.o.freshness()["tarifs"]
        self.assertTrue(f["etat"].startswith("ancien"))
        self.assertEqual(f["anciennete_h"], 72.0)
        self.assertEqual(len(f["sources_en_echec"]), 1)
        self.assertEqual(self.o.freshness()["modeles"]["etat"], "jamais collecté")

    def test_github_croissance_seulement_avec_instantanes(self):
        self.o.collect(["github"])
        d = self.o.github()[0]
        self.assertIsNone(d["croissance_7j"])
        self.assertIn("premier instantané", d["croissance_7j_note"])
        self.assertEqual(d["contributeurs"], 42)               # en-tête Link → nombre total
        self.clock.t += 8 * DAY
        self.net.routes = router(gh=[repo("a/fast", 3600)])
        self.o.collect(["github"])
        d = self.o.github()[0]
        self.assertEqual(d["croissance_7j"], {"absolue": 600, "relative_pct": 20.0})
        self.assertIsNone(d["croissance_30j"])
        self.assertEqual(d["categorie"], "émergent")
        self.assertIsNotNone(d["pertinence"]["score"])
        self.assertNotEqual(d["pertinence"]["score"], d["popularite"]["score"])

    def test_annonces_dedoublonnees_entre_sources(self):
        p = ob.PROVIDERS[0]
        self.assertEqual(self.o.put_announce(p, {"title": "Introducing Model X API", "url": "https://openai.com/a"}), "nouveau")
        self.assertEqual(self.o.put_announce(p, {"title": "Introducing Model X API", "url": "https://openai.com/a"}), "inchangé")
        self.assertEqual(self.o.put_announce(p, {"title": "Model X API: introducing", "url": "https://other.example/b"}), "reprise")
        rows = self.o.models()["entrees"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type"], "API")
        self.assertEqual(rows[0]["reprises"], ["https://other.example/b"])

    def test_resume_et_notifications_preparees(self):
        self.o.collect(["tarifs"])
        self.assertTrue(self.o.event("k1", "tarifs", "important", "x"))
        self.assertFalse(self.o.event("k1", "tarifs", "important", "x"))   # jamais deux fois la même alerte
        s = self.o.summary()
        self.assertEqual(s["jour"]["nouveaux"]["tarifs"], 1)
        self.assertEqual(len(s["jour"]["a_notifier"]), 1)
        self.assertIn("jamais envoyées", s["jour"]["note"])

    def test_classement_un_seul_benchmark(self):
        lb = {"leaderboards": [{"name": "Verified", "results": [
            {"name": "A", "folder": "a", "resolved": 70.0, "checked": True, "date": "2026-01-01", "model_display": "M", "os_model": True},
            {"name": "B", "folder": "b", "resolved": 75.0, "checked": False, "date": "2026-02-01", "instance_cost": 0.5}]},
            {"name": "Lite", "results": [{"name": "C", "folder": "c", "resolved": 99.0}]}]}
        self.net.routes = dict(router(), **{"https://raw.githubusercontent.com/": (200, {}, lb)})
        self.o.collect(["benchmarks"])
        r = self.o.ranking("code")
        self.assertEqual([x["systeme"] for x in r["resultats"]], ["B", "A"])      # « Lite » n'est jamais mélangé à « Verified »
        self.assertEqual([x["systeme"] for x in self.o.ranking("open weights")["resultats"]], ["A"])
        self.assertEqual(self.o.ranking("vision")["resultats"], [])
        self.assertEqual(r["changements_methodologie"], 0)


if __name__ == "__main__":
    unittest.main()


class TestWeb(unittest.TestCase):
    def test_routes_lecture_sans_interblocage(self):
        import threading
        from types import SimpleNamespace
        from fygo.intel import web
        with tempfile.TemporaryDirectory() as d:
            system = SimpleNamespace(cfg=SimpleNamespace(data_dir=Path(d)))
            saved = dict(web._intel)
            web._intel.clear()
            out = {}
            t = threading.Thread(target=lambda: out.update(r=web.handle_obs_get(system, "/api/observatoire/resume", {})), daemon=True)
            t.start()
            t.join(10)
            self.assertFalse(t.is_alive(), "interblocage : verrou pris deux fois")
            self.assertEqual(out["r"][0], 200)
            self.assertEqual(web.handle_obs_get(system, "/api/observatoire/historique", {"section": ["x"], "cle": ["y"]})[0], 400)
            self.assertEqual(web.handle_obs_get(system, "/api/observatoire/simulateur", {"modele": ["inconnu"]})[0], 404)
            self.assertEqual(web.handle_obs_get(system, "/api/observatoire/tarifs", {})[0], 200)
            web._intel["o"].db.db.close()
            web._intel["i"].db.db.close()
            web._intel.clear()
            web._intel.update(saved)
