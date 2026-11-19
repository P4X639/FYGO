"""Documents produits reproductibles (fygo/docreport.py) — critères CB-14 à CB-16 de docs/DONNEES.md."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree as ET

from fygo import dataset as D
from fygo import docreport as R
from fygo.guardian import Denied
from tests import data_synth as S

HOSTILE = '<script>alert(1)</script>&"\x01'


class DocCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name).resolve()
        self.data = base / "donnees"
        S.write(self.data)
        self.work = base / "travail"
        self.work.mkdir()
        roots = [self.data]
        f = str(self.data / "ventes-utf8bom.csv")
        prof = D.run({"type": "profil", "fichier": f}, roots)
        (self.work / "profil.json").write_text(json.dumps(prof, ensure_ascii=False))
        piv = D.run({"type": "pivot", "fichier": f, "lignes": "region", "colonnes_pivot": "produit", "agg": "somme:unites"}, roots)
        (self.work / "pivot.json").write_text(json.dumps(piv, ensure_ascii=False))
        D.report(f, self.work / "rap", roots, by=["region"], aggs=["somme:unites"])
        (self.work / "mission.json").write_text(json.dumps({
            "mission_id": 7, "goal": "Synthèse " + HOSTILE, "status": "done", "statut": "terminée", "etapes_validees": [1, 2],
            "actions_outils": {"total": 3, "effets": 1}, "a_rejouer_avec_effets": [],
            "chronologie": [{"id": 1, "ts": 1763600000, "kind": "mission_start", "actor": "orchestrateur"},
                            {"id": 2, "ts": 1763600060, "kind": "step", "actor": "developer", "n": 1, "ok": True}]}))
        (self.work / "mesures.csv").write_text("modele,jetons_s,note\nqwen,41.5,=cmd|calc\nmistral,38,@SUM(1)\n")
        (self.work / "bench.json").write_text(json.dumps([{"banc": "a", "s": 1.5}, {"banc": "b", "s": 2, "extra": {"x": 1}}]))
        self.spec = self.work / "spec.json"
        self.spec.write_text(json.dumps({
            "titre": "Rapport de démonstration " + HOSTILE, "resume": "Premier paragraphe.\n\nSecond " + HOSTILE,
            "sections": [{"titre": "Profil", "texte": "Profil des ventes synthétiques.", "source": {"type": "data", "fichier": "profil.json"}},
                         {"titre": "Croisé", "source": {"type": "data", "fichier": "pivot.json"}},
                         {"titre": "Rapport complet", "source": {"type": "data", "fichier": "rap/rapport.json"}},
                         {"titre": "Mission", "source": {"type": "mission", "fichier": "mission.json"}},
                         {"titre": "Mesures " + HOSTILE, "source": {"type": "csv", "fichier": "mesures.csv"}},
                         {"titre": "Bancs", "source": {"type": "json", "fichier": "bench.json"}}]}, ensure_ascii=False))

    def tearDown(self):
        self._tmp.cleanup()

    def out(self, name):
        return Path(self._tmp.name) / name


class TestBuild(DocCase):
    def test_outputs_content_and_safety(self):
        info = R.build(self.spec, self.out("o1"), date="2026-11-20T03:00:00")
        o = self.out("o1")
        names = set(info["fichiers"])
        self.assertTrue({"rapport.md", "rapport.html", "rapport.odt", "document.json", "manifeste.json"} <= names)
        self.assertTrue(any(n.startswith("graphique_") for n in names))
        self.assertTrue(any(n.startswith("tableau_") for n in names))
        page = (o / "rapport.html").read_text()
        self.assertNotIn("<script", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIsNone(re.search(r"\s(src|href)\s*=", page))                  # aucune ressource externe
        self.assertNotIn("<link", page)
        self.assertIn("Content-Security-Policy", page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("\x01", page)
        self.assertIn("1071", page)                                                # somme connue des unités (data_synth)
        self.assertIn('role="img"', page)                                          # SVG accessibles en ligne
        md = (o / "rapport.md").read_text()
        self.assertNotIn("<script>", md)
        self.assertIn("2026-11-20T03:00:00", md)
        csvs = "".join((o / n).read_text() for n in names if n.endswith(".csv"))
        self.assertIn("'=cmd|calc", csvs)
        self.assertIn("'@SUM(1)", csvs)
        self.assertNotIn("\n=cmd", csvs)
        for n in names:
            if n.endswith(".svg"):
                ET.fromstring((o / n).read_text())
        man = json.loads((o / "manifeste.json").read_text())
        self.assertTrue(man["reproductible"])
        self.assertEqual(len(man["entrees"]), 6)
        self.assertEqual({e["fichier"] for e in man["entrees"]},
                         {"profil.json", "pivot.json", "rap/rapport.json", "mission.json", "mesures.csv", "bench.json"})

    def test_odt_structure(self):
        R.build(self.spec, self.out("o"), date="2026-11-20")
        z = zipfile.ZipFile(self.out("o") / "rapport.odt")
        first = z.infolist()[0]
        self.assertEqual((first.filename, first.compress_type), ("mimetype", zipfile.ZIP_STORED))
        self.assertEqual(z.read("mimetype"), b"application/vnd.oasis.opendocument.text")
        content = ET.fromstring(z.read("content.xml"))
        ns = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0"}
        floats = content.findall(".//table:table-cell[@office:value-type='float']", ns)
        self.assertIn("1071", {c.get("{%s}value" % ns["office"]) for c in floats})
        man = ET.fromstring(z.read("META-INF/manifest.xml"))
        paths = {e.get("{urn:oasis:names:tc:opendocument:xmlns:manifest:1.0}full-path") for e in man}
        for n in z.namelist():
            if n.startswith("Pictures/"):
                self.assertIn(n, paths)
                ET.fromstring(z.read(n))
        ET.fromstring(z.read("meta.xml"))
        ET.fromstring(z.read("styles.xml"))
        self.assertNotIn(b"\x01", z.read("content.xml"))

    def test_reproducible_byte_for_byte(self):
        R.build(self.spec, self.out("a"), date="2026-11-20T03:00:00")
        R.build(self.spec, self.out("b"), date="2026-11-20T03:00:00")
        a, b = sorted(os.listdir(self.out("a"))), sorted(os.listdir(self.out("b")))
        self.assertEqual(a, b)
        for n in a:
            self.assertEqual((self.out("a") / n).read_bytes(), (self.out("b") / n).read_bytes(), n)
        R.build(self.spec, self.out("c"), date="2026-11-21")
        changed = {n for n in a if (self.out("a") / n).read_bytes() != (self.out("c") / n).read_bytes()}
        self.assertEqual(changed, {"rapport.md", "rapport.html", "rapport.odt", "document.json", "manifeste.json"})  # seule la date
        with mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "1763607600"}):   # 2025-11-20T03:00:00 UTC
            info = R.build(self.spec, self.out("d"))
        self.assertEqual((info["horodatage"], info["origine_horodatage"]), ("2025-11-20T03:00:00", "SOURCE_DATE_EPOCH"))
        with mock.patch.dict(os.environ, {"SOURCE_DATE_EPOCH": ""}):
            info = R.build(self.spec, self.out("e"))
        self.assertIn("non reproductible", info["origine_horodatage"])
        self.assertFalse(json.loads((self.out("e") / "manifeste.json").read_text())["reproductible"])

    def test_verify_and_tamper(self):
        R.build(self.spec, self.out("v"), date="2026-11-20")
        self.assertTrue(R.verify(self.out("v"), rebuild=True)["regeneration_identique"])
        html = self.out("v") / "rapport.html"
        html.write_text(html.read_text().replace("1071", "1072"))
        v = R.verify(self.out("v"))
        self.assertFalse(v["conforme"])
        self.assertIn("sortie modifiée : rapport.html", v["problemes"])
        R.build(self.spec, self.out("w"), date="2026-11-20")
        (self.work / "mesures.csv").write_text("modele,jetons_s\nqwen,99\n")
        v = R.verify(self.out("w"))
        self.assertIn("entrée modifiée : mesures.csv", v["problemes"])

    def test_inputs_confined(self):
        for rel in ("../donnees/ventes.json", str(self.data / "ventes.json")):
            self.spec.write_text(json.dumps({"titre": "x", "sections": [{"source": {"type": "json", "fichier": rel}}]}))
            with self.assertRaises(Denied):
                R.build(self.spec, self.out("x"))
        (self.work / "lien.json").symlink_to(self.data / "ventes.json")
        self.spec.write_text(json.dumps({"titre": "x", "sections": [{"source": {"type": "json", "fichier": "lien.json"}}]}))
        with self.assertRaises(Denied):
            R.build(self.spec, self.out("x"))
        self.spec.write_text(json.dumps({"titre": "x", "sections": [{"source": {"type": "data", "fichier": "bench.json"}}]}))
        with self.assertRaises(R.DocError):
            R.build(self.spec, self.out("x"))

    def test_cli(self):
        from fygo.__main__ import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["report-doc", "build", str(self.spec), "--out", str(self.out("cli")), "--date", "2026-11-20",
                       "--formats", "md,html"])
        self.assertEqual(rc, 0)
        self.assertFalse((self.out("cli") / "rapport.odt").exists())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["report-doc", "verify", str(self.out("cli")), "--rebuild"]), 0)
        (self.out("cli") / "rapport.md").write_text("falsifié")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["report-doc", "verify", str(self.out("cli"))]), 2)


if __name__ == "__main__":
    unittest.main()
