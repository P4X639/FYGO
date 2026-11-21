"""V0.14 — Observatoire IA : fiabilité de la collecte (lecture partielle, réponse incomplète, JSON illisible jamais mis en
cache, attente d'un quota GitHub proche), qualification des évolutions, audit des sources, contrôles de provenance."""
import json
import unittest

from fygo.intel import observatoire as ob
from fygo.intel.sources import SourceError
from tests.test_v013_observatoire import DAY, T0, Base


class Partial:
    """Réponse HTTP simulée qui ne rend jamais plus de 1 000 octets par read(), comme une lecture réseau partielle."""

    status, headers = 200, {}

    def __init__(self, body):
        self.body = body

    def read(self, n=-1):
        n = min(1000, len(self.body)) if n is None or n < 0 else min(n, 1000)
        c, self.body = self.body[:n], self.body[n:]
        return c

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class HttpFiabilite(Base):
    def test_lecture_partielle_lue_jusqua_la_fin(self):
        body = json.dumps({"x": "a" * 5000}).encode()
        orig = ob.urllib.request.urlopen
        ob.urllib.request.urlopen = lambda req, timeout: Partial(body)
        try:
            st, h, got = ob._urllib("https://api.github.com/x", {}, 5, 10_000)
        finally:
            ob.urllib.request.urlopen = orig
        self.assertEqual(got, body)

    def test_reponse_incomplete_refusee(self):
        self.net.routes = {"https://raw.githubusercontent.com/": (200, {"content-length": "999", "etag": '"e"'}, b'{"a": 1}')}
        with self.assertRaises(SourceError) as e:
            self.o.http.json(ob.SWE_URL)
        self.assertIn("incomplète", str(e.exception))
        self.assertIsNone(self.db.one("SELECT url FROM obs_http"))

    def test_json_illisible_jamais_resservi_par_etag(self):
        self.net.routes = {"https://raw.githubusercontent.com/": (200, {"etag": '"v1"'}, b'{"tronque": ')}
        with self.assertRaises(SourceError):
            self.o.http.json(ob.SWE_URL)
        self.assertIsNone(self.db.one("SELECT url FROM obs_http"))       # pas de 304 → corps tronqué à la collecte suivante
        self.net.routes = {"https://raw.githubusercontent.com/": (200, {"etag": '"v1"'}, {"leaderboards": []})}
        data, _ = self.o.http.json(ob.SWE_URL)
        self.assertEqual(data, {"leaderboards": []})
        self.assertNotIn("If-None-Match", self.net.calls[-1][1])

    def test_quota_recherche_proche_attendu_plutot_qu_abandonne(self):
        waits = []
        self.o.http.sleep = waits.append
        self.net.routes = {"https://api.github.com/search/": (200, {"x-ratelimit-remaining": "1", "x-ratelimit-resource": "search",
                                                                    "x-ratelimit-reset": str(T0 + 40)}, {"items": []})}
        self.o.http.get("https://api.github.com/search/repositories?q=a")
        self.o.http.get("https://api.github.com/search/repositories?q=b")
        self.assertEqual(len(self.net.calls), 2)
        self.assertEqual(waits, [41.0])


class VeilleQuotaGitHub(unittest.TestCase):
    def test_403_quota_nul_attend_la_reinitialisation_puis_reprend(self):
        import email.message
        import time as _t
        import urllib.error
        from fygo.intel import sources as src
        f = src.Fetcher({"api.github.com"}, [], pause={"api.github.com": 0})
        calls, sleeps = [], []
        hd = email.message.Message()
        hd["x-ratelimit-remaining"] = "0"
        hd["x-ratelimit-reset"] = str(int(_t.time()) + 30)

        def fake(req, timeout):
            calls.append(req.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 403, "rate limit exceeded", hd, None)
            return Partial(b'{"items": []}')
        orig_open, orig_sleep = src.urllib.request.urlopen, src.time.sleep
        src.urllib.request.urlopen, src.time.sleep = fake, sleeps.append
        try:
            self.assertEqual(f.json("https://api.github.com/search/repositories?q=x"), {"items": []})
        finally:
            src.urllib.request.urlopen, src.time.sleep = orig_open, orig_sleep
        self.assertEqual(len(calls), 2)
        self.assertTrue(25 <= sleeps[-1] <= 32)


class Evolutions(Base):
    def test_qualification_produit_statut_pertinence(self):
        q = ob.Observatoire.qualify
        self.assertEqual(q({"fournisseur": "openai", "titre": "GPT-6 is now available in ChatGPT"})["statut"], "disponible")
        self.assertEqual(q({"fournisseur": "google", "titre": "Gemini 4 Ultra research preview"})["statut"], "expérimental")
        r = q({"fournisseur": "mistral", "titre": "Introducing Magistral 2"})
        self.assertEqual((r["produit"], r["statut"], r["hors_sujet"]), ("Mistral", "annonce", False))
        self.assertTrue(q({"fournisseur": "google", "titre": "Southeast Asia’s digital economy to hit $368 billion"})["hors_sujet"])
        self.assertIsNone(q({"fournisseur": "microsoft", "nom": "Phi-5"}, "hf:microsoft/Phi-5")["produit"])   # Phi ≠ Copilot
        self.assertEqual(q({"fournisseur": "microsoft", "titre": "Copilot gets memory"})["produit"], "Copilot")

    def test_versions_api_datees_par_le_catalogue_et_jamais_par_la_collecte(self):
        recent, ancien = T0 - 5 * DAY, T0 - 400 * DAY
        models = [{"id": "anthropic/claude-x", "name": "Anthropic: Claude X", "created": recent, "pricing": {"prompt": "0.000003", "completion": "0.000015"}},
                  {"id": "anthropic/claude-old", "name": "Anthropic: Claude Old", "created": ancien, "pricing": {"prompt": "0.000003", "completion": "0.000015"}},
                  {"id": "acme/m9", "name": "Acme", "created": recent, "pricing": {"prompt": "0", "completion": "0"}}]
        self.net.routes = {"https://openrouter.ai/": (200, {}, {"data": models})}
        self.o.collect(["tarifs"])
        m = self.o.models(produit="Claude")
        self.assertEqual([x["modele"] for x in m["entrees"]], ["anthropic/claude-x"])
        x = m["entrees"][0]
        self.assertEqual((x["statut"], x["type"], x["publie"]), ("disponible", "version API", ob.time.strftime("%Y-%m-%d", ob.time.gmtime(recent))))
        self.assertIn("pas date d'annonce officielle", x["nature"])
        self.assertEqual(next(p for p in m["produits"] if p["produit"] == "Claude")["entrees"], 1)

    def test_rafraichissement_sans_nouvelle_version(self):
        models = [{"id": "acme/m1", "name": "A", "pricing": {"prompt": "0.000001", "completion": "0.000002"}}]
        self.net.routes = {"https://openrouter.ai/": (200, {}, {"data": models})}
        self.o.collect(["tarifs"])
        models[0]["created"] = T0
        self.o.collect(["tarifs"])
        self.assertEqual(len(self.o.history("tarifs", "acme/m1")), 1)
        self.assertTrue(self.o.latest("tarifs", "acme/m1")[0]["data"]["ajout_catalogue"])

    def test_recapitulatif_ne_confond_pas_collecte_et_nouveaute(self):
        self.o.collect(["tarifs"])
        d = self.o.digest(7)
        self.assertTrue(d["etat_initial"])
        self.assertEqual(d["publies"]["tarifs"], 0)                     # aucune date de publication → rien de « récent »
        self.assertIn("état initial", d["note_dates"])


class Controles(Base):
    def test_controle_conforme_puis_anomalies(self):
        self.o.collect(["tarifs"])
        self.assertTrue(self.o.controle()["conforme"])
        self.o.put("tarifs", "x/neg", {"entree": -1, "sortie": 2, "devise": "USD", "unite": "M"}, source="s", url="https://e.x/a", confidence="c")
        self.o.put("benchmarks", "b:1", {"score": "n/a"}, source="s", url="http://e.x/b", confidence="c", published="2099-01-01")
        c = self.o.controle()
        self.assertFalse(c["conforme"])
        self.assertEqual(c["par_type"], {"dates": 1, "provenance": 1, "valeur": 2})

    def test_contradiction_saisie_officielle_et_intermediaire(self):
        self.o.collect(["tarifs"])
        self.o.manual_path.write_text(json.dumps({"tarifs": [{"modele": "acme/m1", "entree": 2.0, "sortie": 2.0, "date": "2026-11-20",
                                                              "url": "https://acme.example/pricing"}]}))
        c = self.o.controle()
        self.assertEqual([(x["champ"], x["openrouter"]) for x in c["contradictions"]], [("entree", 1.0)])

    def test_collecte_incrementale(self):
        self.assertEqual(self.o.due_sections(), list(ob.SECTIONS))
        self.o.collect(["tarifs", "benchmarks"])
        self.clock.t += 2 * DAY
        self.assertEqual(set(self.o.due_sections()), {"github", "modeles", "tarifs"})     # benchmarks : hebdomadaire


class AuditSources(Base):
    def test_classement_des_erreurs(self):
        from fygo.intel.audit import classify
        cas = {"HTTPError: HTTP Error 429: Unknown Error": "limitation de débit",
               "HTTP 403 pour api.github.com/search/repositories": "limitation de débit",
               "TimeoutError: The read operation timed out": "panne temporaire",
               "ParseError: not well-formed (invalid token): line 1, column 0": "changement de format",
               "HTTP 404 pour example.org/feed": "source supprimée ou déplacée",
               "URLError: <urlopen error [Errno -2] Name or service not known>": "problème réseau",
               "bizarre": "indéterminée"}
        for msg, cat in cas.items():
            self.assertEqual(classify(msg)["categorie"], cat, msg)

    def test_audit_panne_retablie_et_donnees_conservees(self):
        from fygo.intel.audit import audit
        self.o._source("flux:A", True, 3)
        self.clock.t += 3600
        self.o._source("flux:A", False, err="TimeoutError: timed out")
        self.o._source("flux:B", False, err="HTTP Error 404")
        self.o._source("flux:C", True, 1)
        a = audit(self.db, now=self.clock.t + 60)
        det = {r["nom"]: r for r in a["detail"]}
        self.assertEqual((det["flux:A"]["gravite"], det["flux:A"]["categorie"]), ("récente", "panne temporaire"))
        self.assertIn("dernières données valides conservées", det["flux:A"]["donnees"])
        self.assertEqual(det["flux:B"]["gravite"], "jamais réussie")
        self.assertEqual(det["flux:C"]["gravite"], "fiable")
        self.assertEqual(a["en_echec"], 2)


class Classements(Base):
    def test_lmarena_un_tableau_par_categorie_derniere_publication(self):
        def lma(url, headers):
            cat = "overall" if "overall" in url else "autre"
            date = "2026-11-19"
            rows = [{"row": {"model_name": f"M{i}-{cat}", "organization": "o", "license": "Proprietary" if i else "MIT", "rating": 1500 - i,
                             "rating_lower": 1490 - i, "rating_upper": 1510 - i, "vote_count": 1000, "rank": i + 1, "category": cat,
                             "leaderboard_publish_date": date}} for i in range(3)]
            return 200, {}, {"rows": rows}
        self.net.routes = {"https://datasets-server.huggingface.co/filter?dataset=lmarena": lma,
                           "https://datasets-server.huggingface.co/": (200, {}, {"rows": []}),
                           "https://raw.githubusercontent.com/": (200, {}, {"leaderboards": []})}
        self.o.collect(["benchmarks"])
        r = self.o.ranking("préférence humaine")
        self.assertEqual((r["benchmark"], r["tableau"], r["dimension"], r["publication"]), ("LMArena", "text/overall", "qualité", "2026-11-19"))
        self.assertEqual([x["systeme"] for x in r["resultats"]], ["M0-overall", "M1-overall", "M2-overall"])   # aucun mélange de catégories
        self.assertEqual(r["resultats"][0]["intervalle"], [1490, 1510])
        self.assertTrue(r["resultats"][0]["poids_ouverts"])
        self.assertEqual(self.o.ranking("vision")["dimension"], "multimodalité")
        self.assertTrue(all(u in ob.DIMENSIONS for u in ob.USAGES))


class Pistes(Base):
    def test_maintenance_non_disponible_sans_commits_puis_pistes_justifiees(self):
        errs = []
        self.o.collect_github(errs, enrich=0)
        v = self.o.github()[0]
        self.assertIsNone(v["maintenance"])                                   # commits non collectés : jamais 0
        self.assertEqual(self.o.pistes()["projets"], [])
        self.clock.t += 3600
        self.o.collect_github(errs, enrich=12)
        p = self.o.pistes()
        self.assertEqual([x["titre"] for x in p["projets"]], ["a/fast"])
        self.assertIn("la popularité ne mesure pas la qualité", p["projets"][0]["justification"])
        self.assertIn("non validées", p["statut"])


class APropos(Base):
    def test_etat_reel_de_l_observatoire(self):
        from types import SimpleNamespace
        from fygo.apropos import observatoire_state
        cfg = SimpleNamespace(data_dir=self.db.path.parent)
        self.assertIn("jamais collecté", observatoire_state(cfg)["detail"])
        self.o.collect(["tarifs"])
        st = observatoire_state(cfg)
        self.assertEqual(st["nature"], "expérimental")
        self.assertIn("dernière collecte le", st["detail"])
        self.assertIn("collecte automatique", st["detail"])


if __name__ == "__main__":
    unittest.main()
