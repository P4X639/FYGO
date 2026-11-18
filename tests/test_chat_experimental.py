"""Corrections P1–P4 de l'audit du 18/11 (chat/experimental.py, chat/claims.py) — tests de régression spécifiques.

Chaque test vise une cause racine établie par l'audit (docs/AUDIT-RAG.md) :
  P1  boucle sans conclusion forcée ; requêtes répétées ; aucun signal « terme absent »
  P2  description de kb_search sans les bases
  P3  renvoi présent mais qui n'établit pas l'affirmation ; renvois mal formés
  P4  prémisse contredite par un extrait : abstention au lieu d'une correction
et la garantie « production inchangée » (sans FYGO_CHAT_EXPERIMENTAL, rien ne change).
"""
import os
import unittest

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import claims  # noqa: E402
from chat import experimental as X  # noqa: E402
from tests.fake import tool_call  # noqa: E402
from tests.test_chat_assistant import AssistantCase  # noqa: E402


class ExpCase(AssistantCase):
    def setUp(self):
        os.environ["FYGO_CHAT_EXPERIMENTAL"] = "1"
        try:
            super().setUp()
        finally:
            os.environ.pop("FYGO_CHAT_EXPERIMENTAL", None)

    def tool_events(self):
        return self.sys.store.rows("SELECT data FROM events WHERE kind='tool' AND actor='chat'")


class TestP1Conclusion(ExpCase):
    def test_never_ends_without_answer_and_invents_nothing(self):
        # le modèle cherche sans fin, puis rend des réponses vides : filet déterministe, qui dit ce qui a été cherché
        self.script = [tool_call("kb_search", {"query": "P4X", "kb": "alpha"}, f"c{i}") for i in range(8)] + [{"content": ""}, {"content": ""}]
        text = self.talk(("user", "À quoi correspond P4X ?"))
        self.assertNotIn("n'a pas conclu", text)
        self.assertIn("Je n'ai pas trouvé cette information", text)
        self.assertIn("« P4X » (alpha)", text)
        self.assertLessEqual(text.count("`kb_search`"), X.ROUNDS)                         # au plus ROUNDS tours d'outils
        self.assertEqual(len(self.tool_events()), 1)                                     # requête identique : jamais relancée
        self.assertIn("doublon (non relancé)", text)

    def test_forced_conclusion_is_the_models_own_answer(self):
        self.script = [tool_call("kb_search", {"query": f"q{i}", "kb": "alpha"}, f"c{i}") for i in range(X.ROUNDS)] + \
                      [{"content": "Je n'ai pas trouvé cette information dans la documentation consultée."}]
        text = self.talk(("user", "Une question sans réponse ?"))
        self.assertIn("Je n'ai pas trouvé cette information dans la documentation consultée.", text)
        concl = [r for r in self.fake.requests if "Tu ne peux plus utiliser d'outil" in str(r["messages"][-1].get("content"))]
        self.assertEqual(len(concl), 1)
        self.assertFalse(concl[0].get("tools"))                                          # conclusion sans outil

    def test_technical_error_is_not_masked(self):
        calls = {"n": 0}

        def reply(p):
            calls["n"] += 1
            if calls["n"] == 1:
                return tool_call("kb_search", {"query": "port", "kb": "alpha"})
            raise ConnectionError("serveur de modèles arrêté")
        self.fake.responder = reply
        text = self.talk(("user", "quel port ?"))
        self.assertIn("a échoué", text)                                                  # l'erreur reste une erreur
        self.assertNotIn("Je n'ai pas trouvé cette information", text)

    def test_signal_says_the_term_is_absent(self):
        self.script = [tool_call("kb_search", {"query": "P4X", "kb": "alpha"}), {"content": "Absent."}]
        self.talk(("user", "P4X ?"))
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("[Signal de recherche", tool_msgs[0])
        self.assertIn("« P4X » : absent de alpha", tool_msgs[0])

    def test_no_signal_when_the_term_is_there(self):
        self.script = [tool_call("kb_search", {"query": "port 8080", "kb": "alpha"}), {"content": "8080 [alpha · a.md #1/1]."}]
        self.talk(("user", "port ?"))
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertNotIn("Signal de recherche", tool_msgs[0])


class TestP2Bases(ExpCase):
    def test_kb_search_lists_bases_and_their_subject(self):
        desc = next(f["function"]["description"] for f in self.adapter.assistant.tools() if f["function"]["name"] == "kb_search")
        for kb in self.adapter.allowed():
            self.assertIn(kb, desc)
        self.assertIn("Choisis la base du sujet", desc)

    def test_signal_points_to_the_base_that_has_the_term(self):
        other = [k for k in self.adapter.allowed() if k != "alpha"]
        if not other:
            self.skipTest("une seule base")
        rows = self.sys.store.rows("SELECT c.text FROM kb_chunks c WHERE c.kb=? LIMIT 1", (other[0],))
        word = next((w for w in X.distinct_terms(rows[0]["text"]) if X.term_bases(self.sys.store, w).get(other[0])), None)
        if not word:
            self.skipTest("pas de terme distinctif dans la base de test")
        s = X.signal(self.sys.store, word, ["alpha"], self.adapter.allowed()) if not X.term_bases(self.sys.store, word).get("alpha") else ""
        if s:
            self.assertIn(f"présent dans {other[0]}", s)


class TestP3Claims(ExpCase):
    def test_unsupported_claim_is_revised(self):
        self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}),
                       {"content": "Le port est 9999 [alpha · a.md #1/1]."},
                       {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
        text = self.talk(("user", "Quel port ?"))
        self.assertIn("8080", text)
        self.assertNotIn("9999", text)
        self.assertNotIn("Vérification des renvois", text)
        self.assertIn("ne sont pas établies", self.fake.requests[-1]["messages"][-1]["content"])

    def test_still_unsupported_claim_is_flagged(self):
        self.script = [tool_call("kb_search", {"query": "port", "kb": "alpha"}),
                       {"content": "Le port est 9999 [alpha · a.md #1/1]."}, {"content": "Le port est 9999 [alpha · a.md #1/1]."}]
        text = self.talk(("user", "Quel port ?"))
        self.assertIn("Vérification des renvois", text)
        self.assertIn("9999", text)

    def test_reference_merely_present_in_results_is_not_enough(self):
        ext = {1: "Le port par défaut du serveur est 8080.", 2: "La licence est MIT."}
        rep = claims.verify("Le port est 8080 [2]. La licence est MIT [2].", lambda u: [ext[n] for n in u["renvois_num"] if n in ext])
        st = [a["statut"] for a in rep["affirmations"]]
        self.assertEqual(st, ["non soutenue", "soutenue"])

    def test_numbers_words_code_and_inheritance(self):
        ext = {1: "Huit rôles s'ajoutent. Lancer `systemctl --user restart fygo-llm` puis vérifier.", 2: "GPTQ: 3 or 4 bits per weight."}
        res = lambda u: [ext[n] for n in u["renvois_num"] if n in ext]
        self.assertTrue(claims.verify("L'ADR ajoute 8 nouveaux rôles d'agents spécialisés [1].", res,
                                      question="Combien de rôles l'ADR ajoute-t-elle ?")["tout_soutenu"])     # sujet repris de la question
        self.assertFalse(claims.verify("L'ADR ajoute 8 nouveaux rôles d'agents spécialisés [1].", res)["tout_soutenu"])
        self.assertTrue(claims.verify("Commande :\n```bash\nsystemctl --user restart fygo-llm\n```\n[1]", res)["tout_soutenu"])
        self.assertFalse(claims.verify("Commande :\n```bash\nsystemctl --user restart fygo-ui\n```\n[1]", res)["tout_soutenu"])
        rep = claims.verify("GPTQ descend à 3 bits.\nIl peut aussi utiliser 4 bits [2].", res)
        self.assertTrue(rep["tout_soutenu"])                                              # renvoi de fin de paragraphe
        self.assertEqual(claims.verify("Le score est 2,4 [2].", res)["non_soutenues"], 1)

    def test_bibliographic_number_is_not_a_valid_citation(self):
        rep = claims.verify("Cette méthode améliore le rappel de 12 points [89].", lambda u: [])
        self.assertEqual(rep["renvois_invalides"], 1)

    def test_malformed_named_citations_are_normalised(self):
        self.assertEqual(X.fix_cites("74 erreurs 【ia‑recherche · d.pdf #16/40】"), "74 erreurs [ia-recherche · d.pdf #16/40]")
        self.assertEqual(X.fix_cites("[ia‑recherche · d.pdf #1/2]"), "[ia-recherche · d.pdf #1/2]")


class TestP4Premise(ExpCase):
    def test_contradicted_premise_is_explained_with_verified_evidence(self):
        class B:
            def __init__(self, out):
                self.out = out

            def chat(self, *a, **k):
                return {"content": self.out}
        texts = ["[knowledge]\nrerank = true   # réordonner les candidats"]
        out = X.premise_check(B("CONTREDITE : la question suppose le reranking désactivé ; l'extrait indique rerank = true [1]."), "Pourquoi le reranking est-il désactivé ?", texts)
        self.assertTrue(out.startswith("La question repose sur une prémisse"))
        self.assertTrue(claims.verify(out, lambda u: [texts[n - 1] for n in u["renvois_num"] if 1 <= n <= len(texts)])["tout_soutenu"])
        self.assertIsNone(X.premise_check(B("AUCUNE"), "q", texts))
        self.assertIsNone(X.premise_check(B("CONTREDITE : x"), "q", []))

    def test_named_labels_replace_numbers(self):
        class B:
            def chat(self, *a, **k):
                return {"content": "CONTREDITE : il n'y a pas de dépôt distant [1]."}
        out = X.premise_check(B(), "Pourquoi publier sur GitHub ?", ["pas de dépôt distant"], ["[fygo-docs · FAQ.md #10/16]"])
        self.assertIn("[fygo-docs · FAQ.md #10/16]", out)


class TestProductionUnchanged(AssistantCase):
    def test_default_adapter_uses_production_assistant_and_prompt(self):
        from chat.assistant import Assistant, SYSTEM
        self.assertIs(type(self.adapter.assistant), Assistant)
        self.assertFalse(self.adapter.experimental)
        self.assertNotIn("Signal de recherche", SYSTEM)

    def test_production_loop_still_six_rounds(self):
        import chat.assistant as A
        self.assertEqual(A.MAX_STEPS, 6)


if __name__ == "__main__":
    unittest.main()
