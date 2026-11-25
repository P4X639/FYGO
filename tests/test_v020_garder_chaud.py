"""V0.20 (J2) : garder le modèle chargé aux heures d'usage — décisions, plage, verrou de banc ; désactivé par défaut."""
import fcntl
import tempfile
import unittest
from pathlib import Path

from fygo import garder_chaud as G


def cfg(d):
    return lambda k, default=None: d if k == "llm_server.garder_charge" else default


class TestGarderChaud(unittest.TestCase):
    def test_desactive_par_defaut(self):
        self.assertEqual(G.decision(cfg({}), 10, False)[0], False)
        self.assertIn("désactivé", G.decision(cfg({}), 10, False)[1])

    def test_plage(self):
        self.assertTrue(G.dans_plage("08-22", 8))
        self.assertFalse(G.dans_plage("08-22", 22))
        self.assertTrue(G.dans_plage("22-06", 23))
        self.assertTrue(G.dans_plage("22-06", 5))
        self.assertFalse(G.dans_plage("22-06", 12))

    def test_actif_dans_plage(self):
        self.assertEqual(G.decision(cfg({"actif": True, "modele": "m", "heures": "08-22"}), 9, False), (True, "m"))
        self.assertFalse(G.decision(cfg({"actif": True, "heures": "08-22"}), 23, False)[0])

    def test_banc_en_cours_rien_envoye(self):
        self.assertFalse(G.decision(cfg({"actif": True}), 9, True)[0])
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "lock"
            v.touch()
            self.assertFalse(G.banc_en_cours(v))
            with open(v) as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                self.assertTrue(G.banc_en_cours(v))

    def test_unite_documente_le_retrait(self):
        # V0.21 : unité installée sur accord du propriétaire (25/11) ; l'en-tête doit documenter le retrait
        root = Path(__file__).resolve().parents[1]
        txt = (root / "deploy" / "fygo-garder-chaud.service").read_text()
        self.assertIn("disable --now fygo-garder-chaud.timer", txt)
        self.assertIn("actif = false", txt)


if __name__ == "__main__":
    unittest.main()
