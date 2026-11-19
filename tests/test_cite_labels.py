"""Renvois non ambigus (19/11) : plusieurs documents homonymes (SKILL.md) dans une base ne doivent jamais résoudre un
renvoi vers un extrait pris au hasard (défaut mesuré : 11 réponses justes « sans preuve » sur le jeu indépendant n° 2)."""
import os
import time
import unittest
from unittest import mock

from fygo import checks
from fygo.knowledge import find_chunk, labels_for, cite_labels_enabled
from fygo.system import System
from tests.fake import FakeLLM, make_cfg, tmpdir

DOCS = [("fygo-docs", "/r/skills/analyse-csv/SKILL.md", "SKILL.md", ["csv un", "csv deux"]),
        ("fygo-docs", "/r/skills/anonymisation/SKILL.md", "SKILL.md", ["anon un", "anon deux"]),
        ("fygo-docs", "/r/skills/rapports/SKILL.md", "SKILL.md", ["rap un", "rap deux", "rap trois"]),
        ("fygo-docs", "/r/docs/CHAT.md", "CHAT.md", ["chat un"]),
        ("python-docs", "/p/howto/argparse.txt", "argparse.txt", ["howto"]),
        ("python-docs", "/p/library/argparse.txt", "argparse.txt", ["library"])]


class CiteLabels(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir()
        self.fake = FakeLLM(lambda p: {"content": "ok"})
        self.sys = System(make_cfg(self.tmp.name, self.fake.url))
        st = self.sys.store
        self.ids = {}
        for kb, src, name, chunks in DOCS:
            st.execute("INSERT OR IGNORE INTO kb(name, description, created) VALUES(?,?,?)", (kb, "", time.time()))
            did = st.execute("INSERT INTO kb_docs(kb, source, name, sha256, ts, chars) VALUES(?,?,?,?,?,?)",
                             (kb, src, name, src, time.time(), 1)).lastrowid
            self.ids[src] = did
            for i, t in enumerate(chunks, 1):
                st.execute("INSERT INTO kb_chunks(doc_id, kb, n, of, section, text, thash) VALUES(?,?,?,?,?,?,?)",
                           (did, kb, i, len(chunks), "", t, src + str(i)))

    def tearDown(self):
        self.fake.close()

    def test_labels_unique(self):
        lab = labels_for(self.sys.store, "fygo-docs", ["SKILL.md", "CHAT.md"])
        self.assertEqual(lab[self.ids["/r/skills/analyse-csv/SKILL.md"]], "analyse-csv/SKILL.md")
        self.assertEqual(lab[self.ids["/r/docs/CHAT.md"]], "CHAT.md")            # nom unique : inchangé
        self.assertEqual(len(set(lab.values())), len(lab))
        lab = labels_for(self.sys.store, "python-docs", ["argparse.txt"])
        self.assertEqual(sorted(lab.values()), ["howto/argparse.txt", "library/argparse.txt"])

    def test_ambiguous_plain_name_never_guessed(self):
        st = self.sys.store
        self.assertIsNone(find_chunk(st, "fygo-docs", "SKILL.md", 2, 2))          # deux SKILL.md de 2 extraits : ambigu
        self.assertIsNone(find_chunk(st, "fygo-docs", "SKILL.md", 1))
        self.assertEqual(find_chunk(st, "fygo-docs", "SKILL.md", 3, 3)["text"], "rap trois")   # (n, of) sans équivoque
        self.assertEqual(find_chunk(st, "fygo-docs", "CHAT.md", 1, 1)["text"], "chat un")

    def test_label_resolves(self):
        st = self.sys.store
        self.assertEqual(find_chunk(st, "fygo-docs", "anonymisation/SKILL.md", 2, 2)["text"], "anon deux")
        self.assertEqual(find_chunk(st, "python-docs", "library/argparse.txt", 1, 1)["text"], "library")
        self.assertIsNone(find_chunk(st, "fygo-docs", "inexistant/SKILL.md", 1))
        self.assertIsNone(find_chunk(st, "python-docs", "anonymisation/SKILL.md", 1))   # cloisonnement des bases
        self.assertEqual(find_chunk(st, "fygo-docs", "anonymisation\u2011/SKILL.md".replace("\u2011/", "/"), 1)["text"], "anon un")
        self.assertEqual(find_chunk(st, "fygo-docs", "analyse\u2011csv/SKILL.md", 2, 2)["text"], "csv deux")   # trait insécable

    def test_checks_resolve(self):
        self.assertEqual(checks.resolve(self.sys.store, "[fygo-docs · analyse-csv/SKILL.md #1/2]"), "csv un")
        self.assertIsNone(checks.resolve(self.sys.store, "[fygo-docs · SKILL.md #1/2]"))

    def test_flag(self):
        with mock.patch.dict(os.environ, {"FYGO_CITE_LABELS": "1"}):
            self.assertTrue(cite_labels_enabled(self.sys.cfg))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CITE_LABELS", None)
            self.assertFalse(cite_labels_enabled(self.sys.cfg))                # défaut : production inchangée

    def test_search_cite(self):
        hits = [{"kb": "fygo-docs", "name": "SKILL.md", "doc_id": self.ids["/r/skills/rapports/SKILL.md"], "n": 1, "of": 3}]
        os.environ.pop("FYGO_CITE_LABELS", None)
        self.sys.knowledge._cite(hits)
        self.assertEqual(hits[0]["cite"], "[fygo-docs · SKILL.md #1/3]")
        self.assertEqual(hits[0]["label"], "rapports/SKILL.md")
        with mock.patch.dict(os.environ, {"FYGO_CITE_LABELS": "1"}):
            self.sys.knowledge._cite(hits)
        self.assertEqual(hits[0]["cite"], "[fygo-docs · rapports/SKILL.md #1/3]")


if __name__ == "__main__":
    unittest.main()
