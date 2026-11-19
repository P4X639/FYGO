"""Chantier fiabilité 2 (nuit du 19 au 20/11, docs/FIABILITE-ASSISTANT-2.md) : signal P2 élargi, vérificateur de citations,
conclusion relancée après un tour vide. Tout est désactivé par défaut."""
import os
import unittest
from unittest import mock

from chat import experimental as X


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


if __name__ == "__main__":
    unittest.main()
