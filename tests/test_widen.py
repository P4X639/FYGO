"""Élargissement automatique de kb_search (mission V0.10, chantier 1) : choix des extraits, désactivé par défaut."""
import os
import unittest
from unittest import mock

from chat import experimental as X


def h(kb, name, n, score):
    return {"kb": kb, "name": name, "n": n, "of": 9, "section": "", "text": f"texte {name} {n}", "rerank": score,
            "cite": f"[{kb} · {name} #{n}/9]"}


class TestWidenPick(unittest.TestCase):
    def test_nettement_mieux_classe(self):
        got = X.widen_pick([h("a", "x", 1, 0.2)], [h("b", "y", 1, 0.9), h("b", "y", 2, 0.45)], lo=0.5, margin=0.2)
        self.assertEqual([g["cite"] for g in got], ["[b · y #1/9]"])

    def test_pas_assez_d_ecart(self):
        self.assertEqual(X.widen_pick([h("a", "x", 1, 0.8)], [h("b", "y", 1, 0.9)], lo=0.5, margin=0.2), [])

    def test_plancher_absolu(self):
        self.assertEqual(X.widen_pick([], [h("b", "y", 1, 0.4)], lo=0.5, margin=0.2), [])

    def test_au_plus_deux(self):
        there = [h("b", "y", i, 0.95) for i in range(5)]
        self.assertEqual(len(X.widen_pick([h("a", "x", 1, 0.1)], there, lo=0.5, margin=0.2)), 2)

    def test_desactive_par_defaut(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CHAT_WIDEN", None)
            self.assertFalse(X.widen_enabled())


class TestWidenExec(unittest.TestCase):
    def _a(self, here, there):
        a = X.AssistantExp.__new__(X.AssistantExp)
        know = mock.Mock()
        know.auto_names.return_value = ["a", "b"]
        know.search.side_effect = [{"hits": here}, {"hits": there}]
        a.s = mock.Mock(knowledge=know)
        return a

    def test_ajout_etiquete_et_preuve(self):
        a = self._a([h("a", "x", 1, 0.1)], [h("b", "y", 3, 0.9)])
        st = {"evidence": {}}
        out = a._widen(st, "q", "a", ["a", "b"])
        self.assertIn("Élargissement automatique", out)
        self.assertIn("[b · y #3/9]", out)
        self.assertIn(("b", "y", 3), st["evidence"])
        self.assertEqual(st["widened"][0]["ajouts"], ["[b · y #3/9]"])

    def test_base_non_autorisee_jamais_cherchee(self):
        a = self._a([], [])
        a.s.knowledge.auto_names.return_value = ["a", "secret"]
        self.assertEqual(a._widen({"evidence": {}}, "q", "a", ["a"]), "")
        a.s.knowledge.search.assert_not_called()

    def test_erreur_de_recherche_sans_effet(self):
        a = self._a([], [])
        a.s.knowledge.search.side_effect = RuntimeError("panne")
        self.assertEqual(a._widen({"evidence": {}}, "q", "a", ["a", "b"]), "")


if __name__ == "__main__":
    unittest.main()
