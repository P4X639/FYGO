"""Revérification avant abstention (V0.19, chantier A2 ; FYGO_CHAT_ABSTAIN_RECHECK=1, désactivée par défaut).

Cause visée : le modèle restreint lui-même kb_search à une base, n'y trouve rien et s'abstient (6 des 8 refus injustifiés du
palier 5 sur le jeu 7). Une seule recherche supplémentaire, un seul appel au modèle ; abstention gardée sinon.
"""
import json
import os
import unittest
from unittest import mock

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import experimental as X  # noqa: E402
from tests.fake import tool_call  # noqa: E402
from tests.test_chat_experimental import ExpCase  # noqa: E402

ABST = "Je n'ai pas trouvé cette information dans la documentation consultée."


def h(kb, name, n, score):
    return {"kb": kb, "name": name, "n": n, "of": 1, "section": "", "text": f"Le délai de {name} est 42 secondes.",
            "rerank": score, "cite": f"[{kb} · {name} #{n}/1]"}


class TestRules(unittest.TestCase):
    def test_desactivee_par_defaut(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CHAT_ABSTAIN_RECHECK", None)
            self.assertFalse(X.abstain_recheck())
            os.environ["FYGO_CHAT_ABSTAIN_RECHECK"] = "1"
            self.assertTrue(X.abstain_recheck())

    def test_restriction(self):
        auto = ["a", "b", "c"]
        self.assertEqual(X.restricted_bases([("q", "a"), ("r", "a")], auto), ["a"])
        self.assertEqual(X.restricted_bases([("q", "a"), ("r", "b")], auto), ["a", "b"])
        self.assertEqual(X.restricted_bases([("q", "veille")], auto), ["veille"])      # base hors choix automatique
        self.assertIsNone(X.restricted_bases([], auto))                                 # aucune recherche
        self.assertIsNone(X.restricted_bases([("q", "a"), ("r", "auto")], auto))        # déjà une recherche sans base
        self.assertIsNone(X.restricted_bases([("q", "recherche")], auto))               # kb_research : toutes les bases
        self.assertIsNone(X.restricted_bases([("q", "a"), ("r", "b"), ("s", "c")], auto))   # toutes couvertes

    def test_seuil_et_deja_recus(self):
        hits = [h("a", "x", 1, 0.9), h("b", "y", 1, 0.49), h("b", "z", 1, 0.7)]
        got = X.recheck_pick(hits, {("a", "x", 1): "…"}, lo=0.5)
        self.assertEqual([g["cite"] for g in got], ["[b · z #1/1]"])
        self.assertEqual(X.recheck_pick([dict(h("b", "y", 1, 0.9), rerank=None)], {}, lo=0.5), [])   # sans reclassement : rien
        self.assertEqual(X.recheck_pick([h("a", "x", 2, 0.9), h("b", "z", 1, 0.9)], {}, lo=0.5, skip=["a"])[0]["kb"], "b")  # base déjà cherchée


class TestFlow(ExpCase):
    def setUp(self):
        super().setUp()
        self._env = mock.patch.dict(os.environ, {"FYGO_CHAT_ABSTAIN_RECHECK": "1"})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        super().tearDown()

    def events(self, kind):
        return [json.loads(r["data"]) for r in self.sys.store.rows("SELECT data FROM events WHERE kind=?", (kind,))]

    def rechecked(self):
        return [r for r in self.fake.requests if "FYGO a refait une recherche" in str(r["messages"][-1].get("content"))]

    def search_returns(self, hits):
        real = self.sys.knowledge.search

        def fake(query, kbs=None, k=6, **kw):
            if k == X.RECHECK_K and kbs and set(kbs) >= {"alpha", "beta"}:
                return {"hits": hits, "timings": {}}
            return real(query, kbs, k=k, **kw)
        return mock.patch.object(self.sys.knowledge, "search", side_effect=fake)

    def test_extrait_nouveau_le_modele_repond(self):
        self.script = [tool_call("kb_search", {"query": "délai", "kb": "beta"}), {"content": ABST},
                       {"content": "Le délai est 42 secondes [alpha · d.md #1/1]."}]
        with self.search_returns([h("alpha", "d.md", 1, 0.9)]):
            text = self.talk(("user", "Quel est le délai de reprise du serveur ?"))
        self.assertIn("Le délai est 42 secondes", text)
        self.assertNotIn(ABST, text)
        ev = self.events("chat_abstain_recheck")
        self.assertEqual(ev[0]["searched"], ["beta"])
        self.assertEqual(ev[0]["kept"], ["[alpha · d.md #1/1]"])
        last = self.fake.requests[-1]
        self.assertFalse(last.get("tools"))                                           # appel sans outil
        self.assertIn("[alpha · d.md #1/1]", last["messages"][-1]["content"])          # l'extrait est donné au modèle
        concl = json.loads(self.sys.store.rows("SELECT data FROM events WHERE kind='chat_assistant'")[-1]["data"])["conclusion"]
        self.assertIn("revérification", concl)

    def test_rien_de_pertinent_abstention_gardee_sans_appel(self):
        self.script = [tool_call("kb_search", {"query": "délai", "kb": "beta"}), {"content": ABST}]
        with self.search_returns([h("alpha", "d.md", 1, 0.2)]):
            text = self.talk(("user", "Quel est le délai de reprise du serveur ?"))
        self.assertIn(ABST, text)
        self.assertEqual(self.events("chat_abstain_recheck")[0]["kept"], [])
        self.assertFalse(self.rechecked())                                            # aucun appel au modèle de plus

    def test_le_modele_redit_absent_abstention_gardee(self):
        self.script = [tool_call("kb_search", {"query": "délai", "kb": "beta"}), {"content": ABST}, {"content": ABST}]
        with self.search_returns([h("alpha", "d.md", 1, 0.9)]):
            text = self.talk(("user", "Quel est le délai de reprise du serveur ?"))
        self.assertIn(ABST, text)
        self.assertEqual(self.events("chat_abstain_recheck_answer"), [{"accepted": False}])

    def test_recherche_deja_sans_base_pas_de_revérification(self):
        self.script = [tool_call("kb_search", {"query": "délai"}), {"content": ABST}]
        with self.search_returns([h("alpha", "d.md", 1, 0.9)]):
            self.talk(("user", "Quel est le délai de reprise du serveur ?"))
        self.assertEqual(self.events("chat_abstain_recheck"), [])

    def test_reponse_non_abstention_intacte(self):
        self.script = [tool_call("kb_search", {"query": "port", "kb": "beta"}), {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
        self.talk(("user", "Quel est le port par défaut ?"))
        self.assertEqual(self.events("chat_abstain_recheck"), [])


class TestOffByDefault(ExpCase):
    def test_sans_variable_aucune_revérification(self):
        os.environ.pop("FYGO_CHAT_ABSTAIN_RECHECK", None)
        self.script = [tool_call("kb_search", {"query": "délai", "kb": "beta"}), {"content": ABST}]
        text = self.talk(("user", "Quel est le délai de reprise du serveur ?"))
        self.assertIn(ABST, text)
        self.assertEqual(self.sys.store.rows("SELECT 1 FROM events WHERE kind LIKE 'chat_abstain_recheck%'"), [])
        self.assertFalse([r for r in self.fake.requests if "FYGO a refait une recherche" in str(r["messages"][-1].get("content"))])


if __name__ == "__main__":
    unittest.main()
