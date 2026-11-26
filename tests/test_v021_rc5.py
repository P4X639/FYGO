"""V0.21 rc5 (chantier A) : conclusion forcée rapide (FYGO_CHAT_FAST_CONCLUDE=1) et budget de bout en bout par parcours
(FYGO_CHAT_DEADLINE=1). Désactivés par défaut."""
import itertools
import os
import unittest
from unittest import mock

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import experimental as X  # noqa: E402
from tests.fake import tool_call  # noqa: E402
from tests.test_chat_experimental import ExpCase  # noqa: E402


class TestRegles(unittest.TestCase):
    def test_desactives_par_defaut(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("FYGO_CHAT_FAST_CONCLUDE", None)
            os.environ.pop("FYGO_CHAT_DEADLINE", None)
            self.assertFalse(X.fast_conclude())
            self.assertFalse(X.deadline())

    def test_parcours(self):
        self.assertEqual(X.parcours("Quel est le port par défaut ?"), "rapide")
        self.assertEqual(X.parcours("Quel paramètre fixe le préfixe ? Et quelle version porte la skill ?"), "approfondi")
        self.assertLess(X.deadline_s("Quel est le port ?"), X.deadline_s("Quel paramètre fixe le préfixe ? Et quelle version a-t-elle ?"))


class TestFlux(ExpCase):
    def events(self, kind):
        return self.sys.store.rows("SELECT data FROM events WHERE kind=?", (kind,))

    def horloge(self):
        """t0 à 0 s, puis 100 s : le budget est épuisé dès le second tour."""
        vals = itertools.chain([1000.0] * 3, itertools.repeat(1100.0))
        return mock.patch.object(X.time, "time", lambda: next(vals))

    def test_budget_epuise_conclusion_directe(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_DEADLINE": "1", "FYGO_CHAT_FAST_CONCLUDE": "1"}), self.horloge():
            self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}),
                           {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
            text = self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertIn("8080", text)
        self.assertEqual(len(self.events("chat_deadline")), 1)
        reqs = self.fake.requests
        self.assertEqual(reqs[0].get("max_tokens"), X.TURN_TOKENS)                  # tour d'outil plafonné
        self.assertIsNone(reqs[1].get("tools"))                                    # conclusion sans outil
        self.assertEqual(reqs[1].get("max_tokens"), X.FAST_CONCLUDE_TOKENS)
        self.assertIsNone((reqs[1].get("chat_template_kwargs") or {}).get("reasoning_effort"))   # effort par défaut conservé

    def test_revérification_sautee_hors_budget(self):
        abst = {"content": "Je n'ai pas trouvé cette information dans les extraits consultés."}
        with mock.patch.dict(os.environ, {"FYGO_CHAT_DEADLINE": "1", "FYGO_CHAT_RECHECK_V2": "1"}), self.horloge():
            self.script = [abst, abst]
            self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertEqual(len(self.sys.store.rows("SELECT 1 FROM events WHERE kind='chat_recheck2'")), 0)
        self.assertEqual(len(self.events("chat_deadline")), 1)

    def test_sans_variable_comportement_rc4(self):
        with mock.patch.dict(os.environ, {}), self.horloge():
            os.environ.pop("FYGO_CHAT_DEADLINE", None)
            os.environ.pop("FYGO_CHAT_FAST_CONCLUDE", None)
            self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}),
                           {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
            self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertEqual(self.events("chat_deadline"), [])
        self.assertEqual(self.fake.requests[0].get("max_tokens"), 4096)
        self.assertIsNotNone(self.fake.requests[1].get("tools"))                  # la boucle continue normalement


if __name__ == "__main__":
    unittest.main()
