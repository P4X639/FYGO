"""Chantier fiabilité 2 (nuit du 19 au 20/11, docs/FIABILITE-ASSISTANT-2.md) : signal P2 élargi, vérificateur de citations,
conclusion relancée après un tour vide. Tout est désactivé par défaut."""
import os
import unittest
from unittest import mock

from chat import experimental as X
from tests.fake import tool_call
from tests.test_chat_assistant import AssistantCase


class FakeStore:
    pass


class TestWideSignal(unittest.TestCase):
    def setUp(self):
        self.counts = {"argparse": {"python-docs": 140}, "getLogger": {"python-docs": 65},
                       "tutoriel": {"fygo-docs": 12, "veille-ia": 1}, "recherche": {"fygo-docs": 72, "veille-ia": 137},
                       "speculative": {"defi-inference": 90, "ia-recherche": 60, "inference-locale": 61}}
        self.langs = {"fygo-docs": "fr", "python-docs": "en", "ia-recherche": "en", "inference-locale": "en",
                      "defi-inference": "en", "veille-ia": "en"}
        self.p1 = mock.patch.object(X, "term_bases", lambda store, t: self.counts.get(t, {}))
        self.p2 = mock.patch.object(X, "base_langs", lambda store: self.langs)
        self.p1.start(), self.p2.start()
        self.allowed = list(self.langs)

    def tearDown(self):
        self.p1.stop(), self.p2.stop()

    def test_off_by_default(self):
        os.environ.pop("FYGO_CHAT_P2_WIDE", None)
        self.assertEqual(X.signal(FakeStore(), "argparse tutoriel option -v", ["fygo-docs"], self.allowed), "")   # x-multi-03

    def test_plain_word_points_to_its_base(self):
        s = X.signal(FakeStore(), "argparse tutoriel option -v", ["fygo-docs"], self.allowed, wide=True,
                     question="Quelle option -v propose le tutoriel argparse ?")
        self.assertIn("« argparse » : absent de fygo-docs ; présent dans python-docs (140 extraits)", s)

    def test_language_effect_is_not_a_topic(self):
        # « tutoriel » manque à une documentation anglaise parce qu'elle est en anglais : aucun renvoi vers fygo-docs
        s = X.signal(FakeStore(), "tutoriel recherche", ["python-docs"], self.allowed, wide=True, question="le tutoriel de la recherche",
                     exclude=("veille-ia",))
        self.assertEqual(s, "")

    def test_scattered_word_is_ignored(self):
        s = X.signal(FakeStore(), "speculative", ["python-docs"], self.allowed, wide=True, question="what is speculative decoding")
        self.assertEqual(s, "")                                       # 90 / 211 < 0,5 : mot partagé par trois bases

    def test_present_in_searched_base_is_silent(self):
        self.assertEqual(X.signal(FakeStore(), "argparse", ["python-docs"], self.allowed, wide=True, question="argparse"), "")

    def test_wide_terms_skip_common_words(self):
        self.assertEqual(X.wide_terms("Quelle option propose le tutoriel argparse getLogger"), ["argparse", "getLogger"])

    def test_text_lang(self):
        self.assertEqual(X.text_lang("Que renvoie la fonction dans le tutoriel ?"), "fr")
        self.assertEqual(X.text_lang("What is the default value of the option?"), "en")


class TestFinalRetry(AssistantCase):
    PARCOURS = "base"     # M1-C : repli nommé — second essai aplati du parcours de base ; rc5 : tests/test_chat_experimental.py
    """Tour final vide (cause établie : appel d'outil non déclaré, supprimé par le serveur) : nouvel essai seulement si activé."""
    def run_to_limit(self, finals):
        qs = ["un", "deux", "trois", "quatre", "cinq", "six"]
        self.script = [tool_call("kb_search", {"query": q, "kb": "alpha"}, f"c{i}") for i, q in enumerate(qs)] + finals
        return self.talk(("user", "Quel est le port par défaut ?"))

    def test_default_unchanged(self):
        os.environ.pop("FYGO_CHAT_FINAL_RETRY", None)
        text = self.run_to_limit([{"content": ""}, {"content": "Ne doit pas servir."}])
        self.assertIn("n'a pas conclu", text)
        self.assertNotIn("Ne doit pas servir", text)
        self.assertNotIn("chat_template_kwargs", self.fake.requests[-1])

    def test_retry_flat_low_effort(self):
        os.environ["FYGO_CHAT_FINAL_RETRY"] = "1"
        try:
            text = self.run_to_limit([{"content": ""}, {"content": "Le port est 8080."}])
        finally:
            os.environ.pop("FYGO_CHAT_FINAL_RETRY", None)
        self.assertIn("Le port est 8080.", text)
        last = self.fake.requests[-1]
        self.assertEqual(last.get("chat_template_kwargs"), {"reasoning_effort": "low"})
        self.assertNotIn("tools", last)
        self.assertFalse(any(m["role"] == "tool" or m.get("tool_calls") for m in last["messages"]))
        self.assertIn("Tu ne peux plus utiliser d'outil", last["messages"][-1]["content"])

    def test_retry_still_empty_says_so(self):
        os.environ["FYGO_CHAT_FINAL_RETRY"] = "1"
        try:
            text = self.run_to_limit([{"content": ""}, {"content": ""}])
        finally:
            os.environ.pop("FYGO_CHAT_FINAL_RETRY", None)
        self.assertIn("n'a pas conclu", text)                        # rien d'inventé


class TestDecompose(unittest.TestCase):
    def test_off_by_default_and_production_prompt_untouched(self):
        os.environ.pop("FYGO_CHAT_DECOMPOSE", None)
        self.assertNotIn(X.DECOMPOSE, X.system_for(X.ALL_FIXES))
        self.assertEqual(X.system_for(frozenset(), decompose=True), X.SYSTEM)       # production : jamais modifiée
        self.assertIn(X.DECOMPOSE, X.system_for(X.ALL_FIXES, decompose=True))


if __name__ == "__main__":
    unittest.main()
