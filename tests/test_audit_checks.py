"""Contrôle automatique de l'audit (evals/audit_run.py) : formes réellement écrites par les modèles (jeu n° 3, 19/11)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
import audit_run as AR  # noqa: E402
from chat import experimental as X  # noqa: E402


class TestAbstention(unittest.TestCase):
    def test_singular_and_typographic_apostrophe(self):
        self.assertTrue(AR.abstains("La documentation consultée ne permet pas de répondre à cette question."))   # x-inc-02
        self.assertTrue(AR.abstains("Les sources ne permettent pas de répondre."))
        self.assertTrue(AR.abstains("Je n’ai pas trouvé cette information."))
        self.assertTrue(AR.abstains("Ce point n’est pas documenté dans les extraits."))

    def test_negative_sentence_inside_a_real_answer_is_not_an_abstention(self):
        self.assertFalse(AR.abstains("L’adaptateur n’est pas configuré pour écouter sur 0.0.0.0 : il écoute sur 127.0.0.1."))   # x-prem-01
        self.assertFalse(AR.abstains("Le service n’est pas accessible depuis Internet ; FYGO Chat écoute sur 127.0.0.1:8092."))

    def test_typographic_hyphens_in_keys(self):
        self.assertTrue(AR.has_keys("modèles **fygo‑auto** et fygo‐fast", ["fygo-auto", "fygo-fast"]))   # U+2011, U+2010 (x-exp-06)
        self.assertFalse(AR.has_keys("fygo auto", ["fygo-auto"]))


class TestExperimentalNotFound(unittest.TestCase):
    def test_singular(self):
        self.assertTrue(X.NOT_FOUND.search("La documentation consultée ne permet pas de répondre à cette question."))
        self.assertTrue(X.NOT_FOUND.search("Je n’ai pas trouvé cette information dans la documentation consultée."))
        self.assertFalse(X.NOT_FOUND.search("Le port est 8091 [fygo-docs · SECURITY.md #14/24]."))


if __name__ == "__main__":
    unittest.main()
