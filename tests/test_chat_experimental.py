"""Corrections P1–P4 de l'audit du 18/11 (chat/experimental.py, chat/claims.py) — tests de régression spécifiques.

Chaque test vise une cause racine établie par l'audit (docs/AUDIT-RAG.md) :
  P1  boucle sans conclusion forcée ; requêtes répétées ; aucun signal « terme absent »
  P2  description de kb_search sans les bases
  P3  renvoi présent mais qui n'établit pas l'affirmation ; renvois mal formés
  P4  prémisse contredite par un extrait : abstention au lieu d'une correction
et le repli nommé : sans FYGO_CHAT_EXPERIMENTAL, l'adaptateur sert le parcours de base. M1-C : la PRODUCTION active
rc5 (profil versionné `chat/profil.py`) ; ce fichier compose ses propres variables (`PARCOURS = "manuel"`).
"""
import os
import unittest

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import claims  # noqa: E402
from chat import experimental as X  # noqa: E402
from tests.fake import tool_call  # noqa: E402
from tests.test_chat_assistant import AssistantCase  # noqa: E402


class ExpCase(AssistantCase):
    PARCOURS = "manuel"   # M1-C : variables composées par la classe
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
        # M1-C (M1-R4) : données déterministes, aucune condition ni test ignoré. Le signal ne porte que sur les termes
        # DISTINCTIFS (sigles, chiffres, tirets) : la base « beta » reçoit un document qui en contient un.
        from pathlib import Path
        doc = Path(self.tmp.name) / "zk.md"
        doc.write_text("# ZK\n\nLa vanne ZK-417 de la base beta se purge en trois étapes.")
        self.sys.knowledge.add("beta", doc, license="MIT", url="https://example.org/zk.md")
        self.assertIn("ZK-417", X.distinct_terms("ZK-417"))
        self.assertTrue(X.term_bases(self.sys.store, "ZK-417").get("beta"))
        self.assertFalse(X.term_bases(self.sys.store, "ZK-417").get("alpha"))
        s = X.signal(self.sys.store, "ZK-417", ["alpha"], self.adapter.allowed())
        self.assertIn("présent dans beta", s)
        self.assertEqual(X.signal(self.sys.store, "ZK-417", ["beta"], self.adapter.allowed()), "")   # présent : pas de signal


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


class _Brain:
    """Faux modèle : rend successivement les réponses données (détection, puis confirmation)."""
    def __init__(self, *outs):
        self.outs, self.calls = list(outs), []

    def chat(self, *a, **k):
        self.calls.append(a[1][-1]["content"] if len(a) > 1 else "")
        return {"content": self.outs.pop(0) if self.outs else ""}


PREM = ("PRÉSUPPOSÉ : le reranking est désactivé dans la configuration\nEXTRAIT : 1\n"
        "CITATION : rerank = true   # réordonner les candidats\nCORRECTION : le reranking est activé (rerank = true).")


class TestP4Premise(ExpCase):
    def test_contradicted_premise_is_explained_with_verbatim_evidence(self):
        texts = ["[knowledge]\nrerank = true   # réordonner les candidats"]
        out = X.premise_check(_Brain(PREM, "FAUSSE"), "Pourquoi le reranking est-il désactivé dans la configuration ?", texts)
        self.assertTrue(out.startswith("La question repose sur une prémisse"))
        self.assertIn("« rerank = true   # réordonner les candidats »", out)                 # preuve recopiée mot pour mot
        self.assertTrue(claims.verify(out, lambda u: [texts[n - 1] for n in u["renvois_num"] if 1 <= n <= len(texts)])["tout_soutenu"])
        self.assertIsNone(X.premise_check(_Brain("AUCUNE"), "q", texts))
        self.assertIsNone(X.premise_check(_Brain(PREM), "q", []))

    def test_false_contradiction_is_rejected(self):
        """Défaut du 18/11 (v-exp-06) : contradiction inventée alors que l'extrait confirme la question."""
        texts = ["[mcp.servers.time] mcp-server-time (MIT) : heure et fuseaux horaires ; utilisé par le client MCP de FYGO."]
        q = "Quel serveur MCP fournit l'heure et les fuseaux horaires dans FYGO, et sous quelle licence ?"
        claim = ("PRÉSUPPOSÉ : un serveur MCP fournit l'heure et les fuseaux horaires dans FYGO\nEXTRAIT : 1\n"
                 "CITATION : utilisé par le client MCP de FYGO\nCORRECTION : c'est le client MCP qui possède l'outil time.")
        self.assertIsNone(X.premise_check(_Brain(claim, "VRAIE"), q, texts))                  # confirmation indépendante : non
        invented = claim.replace("CITATION : utilisé par le client MCP de FYGO", "CITATION : le serveur MCP ne fournit pas l'heure")
        b = _Brain(invented, "FAUSSE")
        self.assertIsNone(X.premise_check(b, q, texts))                                        # citation absente de l'extrait
        self.assertEqual(len(b.calls), 1)                                                     # rejet avant la confirmation
        off = claim.replace("PRÉSUPPOSÉ : un serveur MCP fournit l'heure et les fuseaux horaires dans FYGO",
                            "PRÉSUPPOSÉ : la licence Apache est obligatoire pour tous les modules")
        self.assertIsNone(X.premise_check(_Brain(off, "FAUSSE"), q, texts))                    # présupposé étranger à la question

    def test_named_labels_replace_numbers(self):
        out = X.premise_check(_Brain("PRÉSUPPOSÉ : FYGO publie son code sur GitHub\nEXTRAIT : 1\nCITATION : il n'y a pas de dépôt distant\n"
                                     "CORRECTION : rien n'est publié.", "FAUSSE"),
                              "Pourquoi FYGO publie-t-il son code sur GitHub ?", ["Réponse : il n'y a pas de dépôt distant, rien n'est publié."],
                              ["[fygo-docs · FAQ.md #10/16]"])
        self.assertIn("[fygo-docs · FAQ.md #10/16]", out)


class TestNightFixes(ExpCase):
    """Défauts relevés par la mesure du 18/11 (docs/CORRECTIONS-P1-P4.md, section 4)."""

    def test_short_acronyms_must_be_whole_words(self):
        ext = {1: "We compare community summaries with the results of naive retrieval on comprehensiveness."}
        res = lambda u: [ext[n] for n in u["renvois_num"] if n in ext]
        rep = claims.verify("La méthode TS est comparée à SS [1].", res)
        self.assertEqual(rep["non_soutenues"], 1)                                              # « ts » ⊂ « results » ne compte plus
        self.assertTrue(claims.verify("Le score passe à 2,4 avec la méthode RRF [1].", lambda u: ["RRF fusion: 2.4"])["tout_soutenu"])

    def test_malformed_citations_are_recognised(self):
        kb = lambda d: {"LICENSES.md": "fygo-docs"}.get(d)
        self.assertEqual(X.fix_cites("x [ inference‑locale · build.md #29/85 ].", kb), "x [inference-locale · build.md #29/85].")
        self.assertEqual(X.fix_cites("[ia-recherche · distilling‑knowledge.pdf #16/40]"), "[ia-recherche · distilling-knowledge.pdf #16/40]")
        self.assertEqual(X.fix_cites("Apache-2.0 [LICENSES.md #2/7]", kb), "Apache-2.0 [fygo-docs · LICENSES.md #2/7]")
        self.assertEqual(X.fix_cites("[INCONNU.md #2/7]", kb), "[INCONNU.md #2/7]")              # base introuvable : inchangé
        self.assertEqual(X.fix_cites("[ADR-035]", kb), "[ADR-035]")

    def test_non_documentary_tool_answer_is_not_verified(self):
        """Défaut : réponse tirée du journal soumise à P3 → révision inutile (+25 s) et avertissement à tort."""
        doc = {"cite": "[fygo-docs · CHAT.md #29/56]", "kb": "fygo-docs", "name": "CHAT.md", "n": 29,
               "text": "FYGO Assistant peut lire le journal des exécutions (outil fygo_journal)."}
        self.adapter.assistant.fygo_docs = lambda q: [doc]                                     # documentation fournie d'office, comme en production
        self.script = [tool_call("fygo_journal", {"kind": "pipelines"}),
                       {"content": "Trois exécutions de extraction-json, toutes réussies, la dernière en 5,6 s."},
                       {"content": "révision qui ne devrait pas être demandée"}]
        text = self.talk(("user", "Quelles sont les dernières exécutions de pipelines ?"))
        self.assertNotIn("Vérification des renvois", text)
        self.assertFalse(any("Vérification automatique" in str(r["messages"][-1].get("content")) for r in self.fake.requests))
        self.assertEqual(len(self.fake.requests), 2)                                           # aucun appel de révision

    def test_fixes_can_be_enabled_separately(self):
        os.environ["FYGO_CHAT_EXP_FIXES"] = "p1"
        try:
            self.assertEqual(X.fixes_from_env(), frozenset({"p1"}))
            sysmsg = X.system_for(X.fixes_from_env())
            self.assertIn(X.PROD_CITE, sysmsg)                                                  # renvois : consigne de production
            self.assertNotIn("Choisis la base d'après son sujet", sysmsg)
            self.assertIn("arrête de chercher", sysmsg)
        finally:
            os.environ.pop("FYGO_CHAT_EXP_FIXES", None)
        self.assertEqual(X.system_for(frozenset()), X.SYSTEM)
        self.assertEqual(X.fixes_from_env(), frozenset(X.ALL_FIXES))


class TestProductionUnchanged(AssistantCase):
    PARCOURS = "manuel"   # M1-C : variables composées par la classe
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
