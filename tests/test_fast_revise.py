"""Révision P3 rapide (V0.20, candidat rc3 ; FYGO_CHAT_FAST_REVISE=1, désactivée par défaut).

Cause mesurée des queues de latence de rc2 : l'appel de révision P3 raisonne parfois 1 500 à 3 500 jetons (24 à 52 s).
Avec la variable : effort « low » et plafond de jetons réduit pour ce seul appel ; réponse d'origine gardée s'il n'aboutit pas.
"""
import os
import unittest
from unittest import mock

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import experimental as X  # noqa: E402
from tests.fake import tool_call  # noqa: E402
from tests.test_chat_experimental import ExpCase  # noqa: E402

FAUX = {"content": "Le port est 9999 [alpha · a.md #1/1]."}
JUSTE = {"content": "Le port est 8080 [alpha · a.md #1/1]."}


def revision_request(fake):
    reqs = [r for r in fake.requests if "ne sont pas établies" in str(r["messages"][-1].get("content"))]
    return reqs[-1] if reqs else None


class TestRules(unittest.TestCase):
    def test_desactivee_par_defaut(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CHAT_FAST_REVISE", None)
            self.assertFalse(X.fast_revise())
            self.assertEqual(X.revise_kwargs(), {"max_tokens": 4096})
            os.environ["FYGO_CHAT_FAST_REVISE"] = "1"
            self.assertTrue(X.fast_revise())
            self.assertEqual(X.revise_kwargs(), {"max_tokens": X.FAST_REVISE_TOKENS, "extra": X.RETRY_EXTRA})
            os.environ["FYGO_CHAT_FAST_REVISE"] = "0"
            self.assertFalse(X.fast_revise())


class TestFlow(ExpCase):
    def test_sans_variable_aucun_effet(self):
        os.environ.pop("FYGO_CHAT_FAST_REVISE", None)
        self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}), FAUX, JUSTE]
        text = self.talk(("user", "Quel port ?"))
        self.assertIn("8080", text)
        req = revision_request(self.fake)
        self.assertIsNotNone(req)
        self.assertEqual(req.get("max_tokens"), 4096)                       # plafond d'origine
        self.assertNotIn("chat_template_kwargs", req)                       # effort par défaut

    def test_avec_variable_effort_low_et_plafond(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_FAST_REVISE": "1"}):
            self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}), FAUX, JUSTE]
            text = self.talk(("user", "Quel port ?"))
        self.assertIn("8080", text)
        self.assertNotIn("9999", text)
        req = revision_request(self.fake)
        self.assertEqual(req.get("max_tokens"), X.FAST_REVISE_TOKENS)
        self.assertEqual(req.get("chat_template_kwargs"), {"reasoning_effort": "low"})
        others = [r for r in self.fake.requests if r is not req]
        self.assertTrue(all(r.get("max_tokens") == 4096 and "chat_template_kwargs" not in r for r in others))   # seul cet appel change

    def test_revision_vide_reponse_d_origine_gardee(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_FAST_REVISE": "1"}):
            self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}), FAUX, {"content": ""}]
            text = self.talk(("user", "Quel port ?"))
        self.assertIn("9999", text)                                         # plafond atteint : rien de remplacé
        self.assertIn("Vérification des renvois", text)                     # l'avertissement P3 reste


if __name__ == "__main__":
    unittest.main()
