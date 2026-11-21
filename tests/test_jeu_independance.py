import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import evals.jeu_independance as J


class JeuIndependance(unittest.TestCase):
    def _jeu(self, questions):
        d = Path(tempfile.mkdtemp())
        (d / "validation_set_1.json").write_text(json.dumps({"questions": [
            {"id": "a1", "q": "Quelle est la valeur par défaut de dry_base dans llama.cpp ?", "keys": ["1.75"], "oracle": [10]}]}))
        (d / "validation_set_9.json").write_text(json.dumps({"questions": questions}))
        return d

    def test_refus_et_signal(self):
        d = self._jeu([
            {"id": "n1", "q": "Quelle est la valeur par défaut de dry_base dans llama.cpp ?", "keys": ["x"], "oracle": []},
            {"id": "n2", "q": "Combien de bases compte le RAG ?", "keys": ["1.75"], "oracle": [10]},
            {"id": "n3", "q": "Quel port utilise le portail ?", "keys": ["8090"], "oracle": [10]},
            {"id": "n4", "q": "Quel port utilise le routeur ?", "keys": ["8080"], "oracle": [99]}])
        with mock.patch.object(J, "EVALS", d):
            r = J.controle("validation_set_9.json")
        self.assertEqual(sorted(x["id"] for x in r["refusees"]), ["n1", "n2"])
        self.assertEqual([x["id"] for x in r["signalees"]], ["n3"])

    def test_jeu6_reel_independant(self):
        self.assertEqual(J.controle("validation_set_6.json")["refusees"], [])


if __name__ == "__main__":
    unittest.main()
