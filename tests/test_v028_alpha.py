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


class MessagesClairs(unittest.TestCase):
    MOTIFS = ["le nombre 1234,5 ne figure ni dans la demande ni dans les sources", "nombres absents des sources (tableau) : 12, 40", "valeurs absentes du fichier relu : 7",
              "JSON du modèle invalide : Expecting value", "élément interdit (BinOp)", "échec de fabrication : TimeoutExpired",
              "format non activé", ""]

    def _propre(self, txt):
        import re
        for t in __import__("chat.messages", fromlist=["x"]).TERMES_INTERDITS:
            self.assertIsNone(re.search(r"(?<![\w-])" + re.escape(t) + r"(?![\w-])", txt), f"terme technique « {t} » dans : {txt}")

    def test_refus_de_fichier_sans_jargon(self):
        from chat.messages import livrable_refus
        for m in self.MOTIFS:
            self._propre(livrable_refus("Excel", m))
        self.assertIn("1234,5", livrable_refus("Excel", self.MOTIFS[0]))       # la valeur manquante est citée

    def test_refus_image_en_essai_sans_jargon(self):
        from chat.messages import image_refus
        for r in (["mesure en cours sur le GPU (verrou)"], ["Guardian : rôle chat refusé"], ["REFUSÉ : HTTP 500"], []):
            txt = image_refus(r)
            self._propre(txt)
            self.assertIn("en essai", txt)

    def test_code_sans_ancien_message_technique(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        a = (root / "chat" / "assistant.py").read_text()
        self.assertNotIn("voir le journal du service", a)
        self.assertNotIn("refusée (proposition {pid}) : {str(e)", a)
        self.assertNotIn("des sources (demande, pièce jointe, base)", (root / "chat" / "livrables_chat.py").read_text())
