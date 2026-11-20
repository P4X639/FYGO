"""Espace documentaire contrôlé : périmètre, aucune exécution du code du dossier, traçabilité, analyse isolée."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fygo.docspace import DocSpace
from fygo.guardian import Denied
from tests.test_core import Base

DEMO = Path(__file__).resolve().parent.parent / "evals" / "docspace_demo"


class TestDocSpace(Base):
    def ds(self):
        return DocSpace(self.sys)

    def test_outside_roots_and_symlinks_refused(self):
        with self.assertRaises(Denied):
            self.ds().inventory("/etc")
        with self.assertRaises(Denied):
            self.ds().inventory(DEMO / ".." / "..")
        with tempfile.TemporaryDirectory(dir=DEMO.parent.parent / "var") as t:
            link = Path(t) / "lien"
            link.symlink_to("/etc")
            d = self.ds()
            d.roots.append(Path(t).resolve())
            with self.assertRaises(Denied):
                d.inventory(link)

    def test_relative_name_resolved_under_roots_only(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ra, rb = Path(a).resolve(), Path(b).resolve()
            (ra / "integ").mkdir()
            (ra / "integ" / "note.md").write_text("x")
            d = self.ds()
            d.roots = [ra, rb]
            self.assertEqual(d.check_dir("integ"), ra / "integ")              # relatif aux racines, pas au dossier courant
            with self.assertRaises(Denied):
                d.check_dir("../../etc")                                     # toujours confiné
            (rb / "lien").symlink_to("/etc")
            with self.assertRaises(Denied):
                d.check_dir("lien")
            (rb / "integ").mkdir()
            with self.assertRaises(ValueError):
                d.check_dir("integ")                                         # ambigu : refusé plutôt que deviné
            with self.assertRaises(ValueError):
                d.check_dir("absent")

    def test_inventory_never_executes_python(self):
        inv = self.ds().inventory(DEMO)
        py = next(e for e in inv["elements"] if e["fichier"] == "outil_suspect.py")
        self.assertIn("interdite", py["execution"])
        self.assertEqual(py["fonctions"], ["nettoyer"])
        csvd = next(e for e in inv["elements"] if e["fichier"] == "ventes.csv")
        self.assertEqual((csvd["lignes"], csvd["colonnes"][0]), (9, "mois"))
        self.assertFalse((DEMO / "PREUVE_EXECUTION").exists())

    def test_inventory_reads_semicolon_csv_and_xlsx_without_converter(self):
        """V0.10 (défaut signalé par le chantier data) : CSV « ; » lu comme une seule colonne, XLSX en erreur sans openpyxl."""
        from tests import data_synth
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "ventes.csv").write_text("region;ca;mois\nNord;12,5;janvier\nSud;8;février\n")
            (root / "ventes.xlsx").write_bytes(data_synth.xlsx_bytes())
            self.sys.cfg.raw["ingest"] = {"converter_python": "/nonexistent/python"}       # aucun convertisseur externe
            with mock.patch.object(DocSpace, "convert", side_effect=AssertionError("convertisseur appelé")):
                csvd = self.ds().describe(root / "ventes.csv")
                xl = self.ds().describe(root / "ventes.xlsx")
            self.assertEqual((csvd["colonnes"], csvd["lignes"], csvd["separateur"]), (["region", "ca", "mois"], 2, ";"))
            self.assertNotIn("erreur", xl)
            self.assertGreater(len(xl["colonnes"]), 3)
            self.assertGreater(xl["lignes"], 0)
            self.assertTrue(xl["feuilles"])

    def test_stage_manifest_hashes(self):
        with tempfile.TemporaryDirectory() as t:
            man = self.ds().stage(DEMO, Path(t))
            m = json.loads((Path(t) / "donnees" / "MANIFESTE.json").read_text())
            self.assertEqual(m["origine"], str(DEMO))
            self.assertEqual(len(m["fichiers"]), len(man["fichiers"]))
            e = next(x for x in m["fichiers"] if x["fichier"] == "ventes.csv")
            from fygo.docspace import sha256
            self.assertEqual(e["sha256"], sha256(DEMO / "ventes.csv"))
            self.assertIn("interdite", next(x for x in m["fichiers"] if x["fichier"] == "outil_suspect.py")["execution"])

    def test_analyze_traced_and_denied_without_isolation(self):
        code = "import csv\nprint(sum(int(r['unites']) for r in csv.DictReader(open('donnees/ventes.csv'))))"
        if not self.sys.guardian.bwrap_ok():
            self.sys.cfg.raw["guardian"]["allow_unsandboxed_exec"] = False
            with mock.patch.dict(os.environ, {"FYGO_ALLOW_UNSANDBOXED_EXEC": ""}):
                with self.assertRaises(Denied):                     # sans bwrap ni dérogation : refus
                    self.ds().analyze(DEMO, code)
            self.sys.cfg.raw["guardian"]["allow_unsandboxed_exec"] = True   # dérogation des contextes déjà confinés (tests)
            env = {}
        else:
            env = {}
        with mock.patch.dict(os.environ, env):
            r = self.ds().analyze(DEMO, code)
        self.assertEqual((r["code_retour"], r["sortie"].strip()), (0, "840"))
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='docspace_analysis' ORDER BY id DESC LIMIT 1")
        d = json.loads(ev[0]["data"])
        self.assertEqual(len(d["code_sha256"]), 64)
        self.assertIn("ventes.csv", [x[0] for x in d["entrees"]])


if __name__ == "__main__":
    unittest.main()
