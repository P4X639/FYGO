"""V0.24 (chantier B) — OCR : regroupement en rangées d'un tableau numérisé de travers (pente redressée)."""
import unittest

from tests.test_v023_ocr import lire


def tilted(x0, y0, x1, y1, s):
    """Boîte inclinée de pente s (bord supérieur et inférieur parallèles)."""
    return [[x0, y0 + s * x0], [x1, y0 + s * x1], [x1, y1 + s * x1], [x0, y1 + s * x0]]


class TestInclinaison(unittest.TestCase):
    def test_tableau_incline_reste_ligne_par_ligne(self):
        s = 0.044                                            # ≈ 2,5° : dérive de 60 px sur la largeur, plus qu'une ligne
        cells = [("Article", 120), ("Quantité", 600), ("Prix", 900), ("Total", 1300)]
        rows = [["Article", "Quantité", "Prix", "Total"], ["Ramettes", "240", "4,85", "1 164,00"], ["Toner", "18", "62,40", "1 123,20"]]
        items = [(tilted(x, 200 + i * 86, x + 200, 232 + i * 86, s), rows[i][j], 0.99)
                 for i in range(3) for j, (_, x) in enumerate(cells)]
        out = lire(items)["texte"].splitlines()
        self.assertEqual(out, [" | ".join(r) for r in rows])

    def test_page_droite_inchangee(self):
        items = [([[100, 100 + 60 * i], [900, 100 + 60 * i], [900, 130 + 60 * i], [100, 130 + 60 * i]], f"ligne {i}", 0.99)
                 for i in range(4)]
        self.assertEqual(lire(items)["texte"].splitlines(), [f"ligne {i}" for i in range(4)])


if __name__ == "__main__":
    unittest.main()
