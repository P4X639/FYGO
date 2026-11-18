"""Page « Découvrir FYGO » : données lues à la source, rien d'inventé, aucun document hors de la base fygo-docs."""
import re
import subprocess
import unittest
from unittest import mock

from fygo import discover
from fygo.version import ROOT


class Cfg:
    def __init__(self, **kv):
        self.kv = kv

    def get(self, key, default=None):
        return self.kv.get(key, default)


class FakeKnowledge:
    def __init__(self, names):
        self.names = names

    def documents(self, kb):
        if kb != "fygo-docs":
            raise KeyError(kb)
        return [{"name": n} for n in self.names]


class FakeSystem:
    def __init__(self, names=("ADMINISTRATION.md",)):
        self.knowledge = FakeKnowledge(list(names))
        self.cfg = Cfg()


class TestIdentite(unittest.TestCase):
    def test_depot_distant_et_licence_non_inventes(self):
        i = discover.identity(Cfg())
        self.assertEqual(i["depot_distant"], "Non renseigné")
        if not any(re.match(r"(?i)^(licen[cs]e|copying)", p.name) for p in ROOT.iterdir()):
            self.assertEqual(i["licence"]["valeur"], "Non définie")
            self.assertFalse(i["licence"]["definie"])

    def test_valeurs_declarees_par_le_proprietaire(self):
        i = discover.identity(Cfg(**{"project.git_remote": "git@exemple.org:fygo.git", "project.license": "Apache-2.0"}))
        self.assertEqual(i["depot_distant"], "git@exemple.org:fygo.git")
        self.assertIn("ne publie rien", i["depot_distant_detail"])
        self.assertEqual(i["licence"]["valeur"], "Apache-2.0")

    def test_git_lu_a_la_source(self):
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        i = discover.identity(Cfg())
        self.assertEqual(i["dernier_commit"]["hash"], head)
        self.assertGreater(i["commits"], 0)
        self.assertLessEqual(i["commits_assistant_ia"], i["commits"])

    def test_git_indisponible(self):
        with mock.patch.object(discover.subprocess, "run", side_effect=OSError):
            i = discover.identity(Cfg())
        self.assertIsNone(i["dernier_commit"])
        self.assertEqual(i["commits"], 0)


class TestHistoire(unittest.TestCase):
    def test_versions_directives_etiquettes(self):
        h = discover.history()
        self.assertTrue(any(v["version"] == "0.7.0" for v in h["versions"]))
        self.assertTrue(all(re.match(r"\d{4}-\d{2}-\d{2}$", d["date"]) for d in h["directives"]))
        self.assertEqual(sum(x["n"] for x in h["commits_par_jour"]), discover.identity(Cfg())["commits"])


class TestGuideFaq(unittest.TestCase):
    def test_sections(self):
        g, f = discover.guide(), discover.faq()
        self.assertGreaterEqual(len(g), 10)
        self.assertGreaterEqual(len(f), 10)
        self.assertTrue(all(s["titre"] and s["texte"] and s["id"] for s in g + f))
        self.assertTrue(all(s["titre"].endswith("?") for s in f))
        self.assertEqual(len({s["id"] for s in g}), len(g))

    def test_decoupage(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.md"
            p.write_text("# T\nintro\n## Un été\na\n### sous\nb\n## Deux\nc\n")
            s = discover._sections(p, "##")
        self.assertEqual([x["titre"] for x in s], ["Un été", "Deux"])
        self.assertEqual(s[0]["id"], "un-ete")
        self.assertIn("### sous", s[0]["texte"])


class TestDocuments(unittest.TestCase):
    def test_seulement_la_base_fygo_docs(self):
        s = FakeSystem(["ADMINISTRATION.md"])
        self.assertIsNotNone(discover.doc(s, "ADMINISTRATION.md"))
        for name in ("HANDOVER.md", "../fygo.toml", "/etc/passwd", "admin-credentials", ""):
            self.assertIsNone(discover.doc(s, name), name)

    def test_base_absente(self):
        s = FakeSystem()
        s.knowledge.documents = mock.Mock(side_effect=KeyError("fygo-docs"))
        self.assertEqual(discover.readable_docs(s), [])
        self.assertIsNone(discover.doc(s, "ADMINISTRATION.md"))

    def test_recherche_vide_et_repli_lexical(self):
        s = FakeSystem()
        self.assertEqual(discover.search(s, "  "), {"resultats": []})
        hit = {"name": "ROLLBACK.md", "section": "S", "cite": "[fygo-docs · ROLLBACK.md #1/2]", "text": "x" * 900}
        calls = []

        def search(q, kb, k=6, **kw):
            calls.append(kw)
            if not kw:
                raise RuntimeError("moteur d'embeddings indisponible")
            return {"hits": [hit], "mode": "lexical", "timings": {"total_ms": 3}}
        s.knowledge.search = search
        r = discover.search(s, "restaurer")
        self.assertEqual(calls[1], {"mode": "lexical", "rerank": False})
        self.assertEqual(len(r["resultats"][0]["extrait"]), 500)


class TestPage(unittest.TestCase):
    def test_page_sans_ressource_externe_ni_secret(self):
        html = (ROOT / "fygo" / "discover.html").read_text()
        self.assertNotRegex(html, r"<script[^>]+src=|<link[^>]+href=\"https?://")
        self.assertNotIn("innerHTML", html.split("<script>")[1])      # rendu par nœuds DOM uniquement
        for section in ("identite", "presentation", "objectifs", "histoire", "architecture", "guide", "opensource", "roadmap", "aide"):
            self.assertIn(f'<section id="{section}"', html)


if __name__ == "__main__":
    unittest.main()
