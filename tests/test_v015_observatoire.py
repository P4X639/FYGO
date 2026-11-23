"""V0.15 — fiabilisation de l'Observatoire IA : prix 0 / 0 hors offre gratuite traité comme « non publié », historique
des rangs LMArena entre publications, une seule requête arXiv pour la veille, réponses périmées jamais affichées dans
l'interface, minuteur proposé en collecte incrémentale."""
import io
import unittest
import urllib.error
from pathlib import Path

from fygo.intel import observatoire as ob
from fygo.intel import sources as src
from tests.test_v013_observatoire import DAY, Base, router

ROOT = Path(__file__).resolve().parents[1]
FREE = {"prompt": "0", "completion": "0"}


class TarifsNonPublies(Base):
    def test_zero_hors_offre_gratuite_devient_non_publie(self):
        self.net.routes = router(models=[
            {"id": "google/lyria-x-preview", "name": "Google: Lyria X", "pricing": dict(FREE, audio_output="0.00002"),
             "architecture": {"modality": "text+image->text+audio"}},
            {"id": "acme/m:free", "name": "Acme M (free)", "pricing": FREE},
            {"id": "openrouter/free", "name": "Free Models Router", "pricing": FREE}])
        self.o.collect(["tarifs"])
        p = {x["modele"]: x for x in self.o.prices()}
        ly = p["google/lyria-x-preview"]
        self.assertIsNone(ly["entree"])
        self.assertIsNone(ly["sortie"])
        self.assertEqual(ly["prix_brut"], {"entree": 0, "sortie": 0})       # valeur de la source conservée
        self.assertIn("non publié", ly["prix_statut"])
        self.assertEqual(ly["sortie_audio"], 20.0)
        self.assertEqual((p["acme/m:free"]["entree"], p["openrouter/free"]["sortie"]), (0, 0))   # gratuité déclarée : 0 conservé
        self.assertIsNone(ob.simulate(ly, 10, 100, 100)["cout"])              # jamais compté comme gratuit
        c = self.o.controle()
        self.assertTrue(c["conforme"])
        self.assertEqual(c["tarifs_non_publies_en_jetons"], ["google/lyria-x-preview"])

    def test_zero_ancien_signale_tant_qu_il_n_est_pas_recollecte(self):
        self.o.put("tarifs", "x/zero", {"entree": 0, "sortie": 0, "devise": "USD", "unite": "M"}, source="s",
                   url="https://e.x/a", confidence="c")
        self.assertEqual(self.o.controle()["par_type"], {"valeur": 1})


class HistoriqueClassements(Base):
    def test_rang_precedent_entre_deux_publications(self):
        def lma(date, order):
            def f(url, headers):
                if "overall" not in url or "text" not in url:
                    return 200, {}, {"rows": []}
                return 200, {}, {"rows": [{"row": {"model_name": m, "license": "Proprietary", "rating": 1500 - i, "rank": i + 1,
                                                    "vote_count": 10, "category": "overall", "leaderboard_publish_date": date}}
                                           for i, m in enumerate(order)]}
            return f
        base = {"https://datasets-server.huggingface.co/": (200, {}, {"rows": []}),
                "https://raw.githubusercontent.com/": (200, {}, {"leaderboards": []})}
        self.net.routes = {"https://datasets-server.huggingface.co/filter?dataset=lmarena": lma("2026-11-19", ["A", "B"]), **base}
        self.o.collect(["benchmarks"])
        r = self.o.ranking("préférence humaine")
        self.assertIsNone(r["resultats"][0]["precedent"])
        self.assertFalse(r["resultats"][0]["entrant"])                          # une seule publication : rien n'est « entrant »
        self.clock.t += 7 * DAY
        self.net.routes = {"https://datasets-server.huggingface.co/filter?dataset=lmarena": lma("2026-11-26", ["B", "C", "A"]), **base}
        self.o.collect(["benchmarks"])
        r = self.o.ranking("préférence humaine")
        self.assertEqual(r["publications_collectees"], ["2026-11-19", "2026-11-26"])
        by = {x["systeme"]: x for x in r["resultats"]}
        self.assertEqual(list(by), ["B", "C", "A"])                              # seule la dernière publication
        self.assertEqual(by["B"]["precedent"]["evolution_rang"], 1)
        self.assertEqual(by["A"]["precedent"]["evolution_rang"], -2)
        self.assertEqual(by["A"]["precedent"]["date"], "2026-11-19")
        self.assertTrue(by["C"]["entrant"])


class ArxivGroupe(unittest.TestCase):
    QS = ['abs:"retrieval-augmented generation"', 'abs:"LLM agents"', 'abs:quantization AND abs:"large language model"']
    FEED = (b'<feed xmlns="http://www.w3.org/2005/Atom">'
            b'<entry><title>Faster quantization for large language models</title><link href="https://arxiv.org/abs/2611.00001v1"/>'
            b'<summary>x</summary><published>2026-11-20T00:00:00Z</published></entry>'
            b'<entry><title>Planning with LLM agent teams</title><link href="https://arxiv.org/abs/2611.00002v1"/>'
            b'<summary>y</summary><published>2026-11-20T00:00:00Z</published></entry></feed>')

    def setUp(self):
        self.calls = []
        self.f = src.Fetcher({"export.arxiv.org"}, [], pause={"export.arxiv.org": 0})

    def test_une_seule_requete_et_rattachement(self):
        self.f.get = lambda url, accept="*/*", timeout=None: (self.calls.append((url, timeout)), self.FEED)[1]
        jobs = src.plan({"arxiv": self.QS}, "")
        got = {name: fn(self.f) for name, fn in jobs}
        self.assertEqual(len(self.calls), 1)                                     # 3 recherches, 1 requête réseau
        self.assertIn("max_results=36", self.calls[0][0])
        self.assertEqual(self.calls[0][1], 60)
        self.assertEqual([x["title"] for x in got[f"arxiv:{self.QS[2]}"]], ["Faster quantization for large language models"])
        self.assertEqual([x["title"] for x in got[f"arxiv:{self.QS[1]}"]], ["Planning with LLM agent teams"])   # pluriel toléré
        self.assertEqual(got[f"arxiv:{self.QS[0]}"], [])
        self.assertEqual(sorted(jobs[i][0] for i in range(3)), sorted(f"arxiv:{q}" for q in self.QS))   # audit : mêmes noms

    def test_echec_partage_sans_nouvelle_requete(self):
        def boom(url, accept="*/*", timeout=None):
            self.calls.append(url)
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, io.BytesIO(b""))
        self.f.get = boom
        for _, fn in src.plan({"arxiv": self.QS}, ""):
            with self.assertRaises(urllib.error.HTTPError):
                fn(self.f)
        self.assertEqual(len(self.calls), 1)                                     # jamais de rafale après un refus


class Interface(unittest.TestCase):
    def test_reponse_perimee_jamais_affichee(self):
        h = (ROOT / "fygo/intel/observatoire.html").read_text(encoding="utf-8")
        self.assertIn("if (seq !== mseq) return;", h)
        self.assertIn("if (seq !== bseq) return;", h)
        self.assertIn("non publié en jetons", h)

    def test_minuteur_propose_incremental_et_non_installe(self):
        svc = (ROOT / "deploy/fygo-observatoire.service").read_text(encoding="utf-8")
        self.assertIn("-m fygo intel observatoire --dues", svc)
        self.assertIn("INSTALLÉE le 22/11/2026", svc)                          # V0.17 : palier 2 activé (accord du propriétaire)


if __name__ == "__main__":
    unittest.main()


class VeilleNeSupprimePasLObservatoire(unittest.TestCase):
    """Régression V0.13-V0.14 : la veille de 6 h 15 effaçait de la table `sources` les lignes `obs:*` de l'Observatoire,
    qui affichait alors « jamais collecté » et dont la collecte incrémentale (--dues) aurait tout recollecté chaque jour."""

    def test_lignes_obs_conservees_sources_retirees_effacees(self):
        import tempfile
        from types import SimpleNamespace
        from unittest import mock
        from fygo.intel.core import Intel
        from fygo.intel.db import IntelDB
        from tests.test_intel import FakeStore
        with tempfile.TemporaryDirectory() as tmp:
            cfg = SimpleNamespace(data_dir=Path(tmp), get=lambda k, d=None: d)
            db = IntelDB(Path(tmp) / "intel.db")
            it = Intel(SimpleNamespace(cfg=cfg, store=FakeStore()), db)
            for n in ("obs:tarifs:openrouter", "flux:ancien", "flux:a"):
                db.execute("INSERT INTO sources(name, last_ok) VALUES(?, 1)", (n,))
            with mock.patch("fygo.intel.core.plan", return_value=[("flux:a", lambda f: [])]), \
                    mock.patch.object(Intel, "sources", lambda self: {}):
                it.collect()
            names = {r["name"] for r in db.rows("SELECT name FROM sources")}
            db.db.close()
        self.assertEqual(names, {"obs:tarifs:openrouter", "flux:a"})
