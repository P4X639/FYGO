import os
import tempfile
import unittest

from stock import Depot, StockError
from stock.cli import main


class TestDepot(unittest.TestCase):
    def test_ajout_retrait(self):
        d = Depot()
        d.ajouter("vis", 10)
        d.retirer("vis", 4)
        self.assertEqual(d.quantite("vis"), 6)
        with self.assertRaises(StockError):
            d.retirer("vis", 7)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "d.json")
            self.assertEqual(main(["--fichier", f, "ajouter", "clou", "5"]), 0)
            self.assertEqual(main(["--fichier", f, "retirer", "clou", "9"]), 2)
            self.assertEqual(Depot.charger(f).quantite("clou"), 5)


if __name__ == "__main__":
    unittest.main()
