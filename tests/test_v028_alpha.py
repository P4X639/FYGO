"""V0.28 — alpha « une seule plateforme » : sélecteur simplifié, messages, signalement, aide, tableau de bord."""
import os
import unittest
from unittest import mock

from chat.adapter import Adapter


def _adapter(local=("gpt-oss-20b", "qwen3.6-35b-a3b", "gpt-oss-120b")):
    a = Adapter.__new__(Adapter)
    a.local_models = lambda: list(local)
    return a


class SelecteurSimple(unittest.TestCase):
    def test_par_defaut_liste_complete_inchangee(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CHAT_MODELES", None)
            a = _adapter()
            a.allowed = lambda: ["python-docs"]
            ids = [m["id"] for m in a.models()]
        self.assertIn("fygo-rag:python-docs", ids)
        self.assertIn("gpt-oss-120b", ids)

    def test_simple_trois_entrees_comprehensibles(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_MODELES": "simple"}):
            ms = _adapter().models()
        self.assertEqual([m["name"] for m in ms], ["FYGO", "FYGO approfondi", "FYGO sans documents"])
        self.assertEqual(ms[1]["id"], "fygo-assistant/qwen3.6-35b-a3b")      # A4 : approfondi = qwen3.6 sur le parcours de l'assistant
        self.assertEqual(ms[0]["id"], "fygo-assistant")                       # D2 : modèle rapide inchangé (choisi par Brain)
        for m in ms:
            self.assertTrue(m["info"]["meta"]["description"])

    def test_simple_sans_modele_approfondi_disponible(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_MODELES": "simple"}):
            names = [m["name"] for m in _adapter(local=("gpt-oss-20b",)).models()]
        self.assertEqual(names, ["FYGO", "FYGO sans documents"])           # jamais d'entrée vers un modèle absent


if __name__ == "__main__":
    unittest.main()
