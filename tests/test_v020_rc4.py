"""V0.20 rc4 (chantier A) : indice de base à la seconde recherche dans une même base (FYGO_CHAT_BASE_HINT=1) et revérification
v2 par volet sur toute abstention (FYGO_CHAT_RECHECK_V2=1). Les deux sont désactivées par défaut."""
import os
import unittest
from unittest import mock

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import experimental as X  # noqa: E402
from tests.fake import tool_call  # noqa: E402
from tests.test_chat_experimental import ExpCase  # noqa: E402

ABST = {"content": "Je n'ai pas trouvé cette information dans les extraits consultés."}


class TestRules(unittest.TestCase):
    def test_desactivees_par_defaut(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CHAT_BASE_HINT", None)
            os.environ.pop("FYGO_CHAT_RECHECK_V2", None)
            self.assertFalse(X.base_hint())
            self.assertFalse(X.recheck_v2())

    def test_volets(self):
        self.assertEqual(X.volets("Quel paramètre fixe le préfixe ? Et quelle version porte la skill ?"),
                         ["Quel paramètre fixe le préfixe ?", "Et quelle version porte la skill ?"])
        self.assertEqual(X.volets("Quel est le port par défaut ?"), ["Quel est le port par défaut ?"])

    def test_pick_alterne_les_volets_et_filtre(self):
        h = lambda kb, n, r: {"kb": kb, "name": "d", "n": n, "rerank": r}   # noqa: E731
        v1 = [h("a", 1, 0.9), h("a", 2, 0.8), h("a", 3, 0.1)]
        v2 = [h("b", 1, 0.95), h("a", 1, 0.9)]
        got = X.recheck2_pick([v1, v2], lo=0.5)
        self.assertEqual([(x["kb"], x["n"]) for x in got], [("a", 1), ("b", 1), ("a", 2)])   # alternance, doublon et bruit écartés


class TestFlow(ExpCase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(X, "BASE_HINT_MIN", 0.0)      # le faux modèle ne reclasse pas : seuil neutralisé
        p.start()
        self.addCleanup(p.stop)

    def events(self, kind):
        return self.sys.store.rows("SELECT data FROM events WHERE kind=?", (kind,))

    def test_indice_a_la_seconde_recherche_meme_base(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_BASE_HINT": "1"}):
            self.script = [tool_call("kb_search", {"query": "port", "kb": "beta"}),
                           tool_call("kb_search", {"query": "port serveur", "kb": "beta"}, "c2"),
                           tool_call("kb_search", {"query": "port défaut", "kb": "beta"}, "c3"),
                           {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
            text = self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertIn("8080", text)
        self.assertEqual(len(self.events("chat_base_hint")), 1)                 # une seule fois par question
        tool_msgs = [m for r in self.fake.requests for m in r["messages"] if m.get("role") == "tool"]
        self.assertTrue(any("autres bases" in m["content"] and "a.md" in m["content"] for m in tool_msgs))

    def test_pas_d_indice_a_la_premiere_recherche(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_BASE_HINT": "1"}):
            self.script = [tool_call("kb_search", {"query": "port", "kb": "beta"}), ABST]
            self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertEqual(len(self.events("chat_base_hint")), 0)

    def test_revérification_v2_reprise_soutenue(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_RECHECK_V2": "1"}):
            self.script = [tool_call("kb_search", {"query": "port", "kb": "beta"}), ABST,
                           {"content": "Le port par défaut est 8080 [alpha · a.md #1/1]."}]
            text = self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertIn("8080", text)
        req = self.fake.requests[-1]
        self.assertEqual(req.get("max_tokens"), X.RECHECK2_TOKENS)
        self.assertEqual(req.get("chat_template_kwargs"), {"reasoning_effort": "low"})

    def test_revérification_v2_reprise_non_soutenue_rejetee(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_RECHECK_V2": "1"}):
            self.script = [tool_call("kb_search", {"query": "port", "kb": "beta"}), ABST,
                           {"content": "Le port par défaut est 9999 [alpha · a.md #1/1]."}]
            text = self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertNotIn("9999", text)
        self.assertIn("pas trouvé", text)

    def test_sans_variable_aucun_appel_en_plus(self):
        os.environ.pop("FYGO_CHAT_RECHECK_V2", None)
        os.environ.pop("FYGO_CHAT_ABSTAIN_RECHECK", None)
        self.script = [tool_call("kb_search", {"query": "port", "kb": "beta"}), ABST, {"content": "NE DOIT PAS ÊTRE APPELÉ"}]
        text = self.talk(("user", "Quel est le port par défaut du serveur ?"))
        self.assertNotIn("NE DOIT PAS", text)
        self.assertEqual(len(self.events("chat_recheck2")), 0)


if __name__ == "__main__":
    unittest.main()


class TestAbstentionV2(unittest.TestCase):
    def test_formes_manquees_par_not_found(self):
        for t in ("Je n’ai trouvé aucune trace du fichier dans l’inventaire.",
                  "Je ne peux pas accéder à la base « fygo-creative ».",
                  "Il n’y a aucune mention explicite d’une requête TTS."):
            self.assertTrue(X.abstention_v2(t), t)
        self.assertFalse(X.abstention_v2("Le port par défaut est 8080 [alpha · a.md #1/1]."))
