"""V0.10 : une mission qui a reçu des données locales (--data) n'a pas accès au Web (fuite trouvée en cas réel)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fygo.guardian import Guardian


class Cfg:
    def __init__(self, ws, extra=None):
        self.workspace = ws
        self.v = {"guardian.roles.verifier": ["read", "kb", "net"], "search.url": "http://127.0.0.1:9/search", **(extra or {})}

    def get(self, k, d=None):
        return self.v.get(k, d)


class TestNetAvecDonnees(unittest.TestCase):
    def _g(self, with_data, extra=None):
        ws = Path(tempfile.mkdtemp())
        if with_data:
            (ws / "donnees").mkdir()
            (ws / "donnees" / "equipe.md").write_text("Équipe Orion 5 personnes")
        return Guardian(Cfg(ws, extra), mock.MagicMock(), None, workspace=ws)

    def test_coupe_avec_donnees(self):
        out = self._g(True).call("verifier", "web_search", {"query": "Équipe Orion 5 personnes"})
        self.assertTrue(out.startswith("REFUSÉ"), out)
        self.assertIn("données locales", out)

    def test_inchange_sans_donnees(self):
        out = self._g(False).call("verifier", "web_search", {"query": "llama.cpp vulkan"})
        self.assertNotIn("données locales", out)          # (le moteur factice échoue autrement : le contrôle n'est pas en cause)

    def test_reglage_explicite(self):
        out = self._g(True, {"guardian.net_avec_donnees": True}).call("verifier", "web_search", {"query": "x"})
        self.assertNotIn("données locales", out)


if __name__ == "__main__":
    unittest.main()
