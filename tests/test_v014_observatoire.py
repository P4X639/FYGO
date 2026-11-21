"""V0.14 — Observatoire IA : fiabilité de la collecte (lecture partielle, réponse incomplète, JSON illisible jamais mis en
cache, attente d'un quota GitHub proche), qualification des évolutions, audit des sources, contrôles de provenance."""
import json
import unittest

from fygo.intel import observatoire as ob
from fygo.intel.sources import SourceError
from tests.test_v013_observatoire import T0, Base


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


if __name__ == "__main__":
    unittest.main()
