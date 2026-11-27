import sys
import os
import unittest
from io import StringIO
from contextlib import redirect_stdout


def verifier_chemin(path):
    if os.path.exists(path):
        print("Le chemin existe")
    else:
        print("Le chemin n’existe pas")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        verifier_chemin(sys.argv[1])
    else:
        unittest.main()


class TestVerifChemin(unittest.TestCase):
    def test_chemin_existant(self):
        f = StringIO()
        with redirect_stdout(f):
            verifier_chemin(".")
        self.assertEqual(f.getvalue().strip(), "Le chemin existe")

    def test_chemin_inexistant(self):
        f = StringIO()
        with redirect_stdout(f):
            verifier_chemin("/inexistant/absolu")
        self.assertEqual(f.getvalue().strip(), "Le chemin n’existe pas")
