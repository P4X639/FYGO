"""L0 (ADR-082) : critère 10 de release-check — fraîcheur et validité d'ETAT.md (cas positifs et négatifs)."""
import os
import tempfile
import time
import unittest
from pathlib import Path

from fygo.release import ETAT_SECTIONS, etat_ok

VALIDE = "# État\n\n" + "\n".join(f"{h}\n- x\n" for h in ETAT_SECTIONS)


class EtatOk(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = Path(self.d.name) / "ETAT.md"

    def tearDown(self):
        self.d.cleanup()

    def test_valide_et_frais(self):
        self.p.write_text(VALIDE)
        ok, detail = etat_ok(self.p)
        self.assertTrue(ok, detail)

    def test_absent(self):
        self.assertEqual(etat_ok(self.p), (False, "ETAT.md absent"))

    def test_perime(self):
        self.p.write_text(VALIDE)
        old = time.time() - 25 * 3600
        os.utime(self.p, (old, old))
        ok, detail = etat_ok(self.p)
        self.assertFalse(ok)
        self.assertIn("périmé", detail)

    def test_limite_24h(self):
        self.p.write_text(VALIDE)
        now = self.p.stat().st_mtime + 24 * 3600
        self.assertFalse(etat_ok(self.p, now=now)[0])
        self.assertTrue(etat_ok(self.p, now=now - 60)[0])

    def test_vide(self):
        self.p.write_text("  \n")
        self.assertFalse(etat_ok(self.p)[0])

    def test_trop_long(self):
        self.p.write_text(VALIDE + "ligne\n" * 151)
        ok, detail = etat_ok(self.p)
        self.assertFalse(ok)
        self.assertIn("lignes", detail)

    def test_section_absente(self):
        self.p.write_text(VALIDE.replace("## Prochaine action autorisée", "## Autre"))
        ok, detail = etat_ok(self.p)
        self.assertFalse(ok)
        self.assertIn("Prochaine action autorisée", detail)

    def test_depot_reel(self):
        """Le dépôt contient un ETAT.md valide (contrôle hors fraîcheur, pour ne pas dépendre de l'heure du test)."""
        p = Path(__file__).resolve().parents[1] / "ETAT.md"
        ok, detail = etat_ok(p, now=p.stat().st_mtime if p.exists() else None)
        self.assertTrue(ok, detail)


if __name__ == "__main__":
    unittest.main()


class TestsIgnores(unittest.TestCase):          # M1-C (M1-R4)
    def test_motifs_extraits_de_la_sortie_verbeuse(self):
        from fygo.release import tests_ignores
        out = ("test_a (tests.x.A.test_a) ... ok\n"
               "test_b (tests.x.A.test_b) ... skipped 'bwrap indisponible ici'\n"
               "test_c (tests.y.B.test_c) ... skipped '[production] indice de base non vérifié'\n")
        self.assertEqual(tests_ignores(out), ["bwrap indisponible ici", "[production] indice de base non vérifié"])
        self.assertEqual(tests_ignores("Ran 3 tests\nOK\n"), [])
