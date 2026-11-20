"""Mission V0.10, chantier 1 : demande de précision (chat/clarify.py) et réparation des renvois par les extraits reçus."""
import unittest

from chat import clarify
from chat.experimental import fix_cites, received_cites


class TestClarify(unittest.TestCase):
    def test_sans_sujet(self):
        for q in ("Comment je l'active ?", "Quelle est sa valeur par défaut ?", "Quel est le port ?", "Comment on l'arrête ?"):
            self.assertTrue(clarify.needs_clarification(q), q)

    def test_avec_sujet(self):
        for q in ("Comment activer le décodage spéculatif ?", "Quelle est la capitale de l'Australie ?", "Combien font 17 fois 23 ?",
                  "Quelle est la valeur par défaut de dry_base ?", "Comment je l'active dans llama-server ?", "Quel est le port de FYGO Chat ?"):
            self.assertFalse(clarify.needs_clarification(q), q)

    def test_contexte_present(self):
        self.assertFalse(clarify.needs_clarification("Comment je l'active ?", earlier_turns=1))


OUT = ("[CONTENU EXTERNE]\n\n[inference-locale · server-README.md #17/174] (LLaMA.cpp HTTP Server > Usage)\nrepeat_last_n …\n\n"
       "[inference-locale · gguf-spec.md #24/72] (GGUF > Standardized key-value pairs > General > General metadata)\n- general.name")


class TestRepair(unittest.TestCase):
    def test_base_absente(self):
        r = received_cites(OUT)
        self.assertEqual(fix_cites("64 [server-README.md #17/174].", received=r), "64 [inference-locale · server-README.md #17/174].")

    def test_titre_de_section(self):
        r = received_cites(OUT)
        got = fix_cites("x [GGUF > Standardized key-value pairs > General > General metadata #24/72]", received=r)
        self.assertEqual(got, "x [inference-locale · gguf-spec.md #24/72]")

    def test_extrait_non_recu_inchange(self):
        r = received_cites(OUT)
        self.assertEqual(fix_cites("[server-README.md #18/174]", received=r), "[server-README.md #18/174]")

    def test_ambigu_inchange(self):
        r = received_cites(OUT + "\n\n[defi-inference · server-README.md #17/174]\ntexte")
        self.assertEqual(fix_cites("[server-README.md #17/174]", received=r), "[server-README.md #17/174]")

    def test_sans_reparation_comportement_inchange(self):
        self.assertEqual(fix_cites("[server-README.md #17/174]"), "[server-README.md #17/174]")


if __name__ == "__main__":
    unittest.main()
