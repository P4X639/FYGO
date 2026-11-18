"""Routage explicable (fygo/route.py) : décision seulement, aucun appel de génération ni chargement."""
import unittest

from fygo.route import classify, route
from tests.test_core import Base

L = {"etat": "loaded", "occupe": False}
U = {"etat": "unloaded", "occupe": None}
RES = {"gpu": {"vram_total_gib": 96.0, "vram_used_gib": 16.0}}


class TestRoute(Base):
    def models(self):
        return [n for n, m in self.sys.cfg.models().items() if "chat" in m.capabilities and not self.sys.brain.remote(m)]

    def test_classify(self):
        self.assertEqual(classify("Écris une fonction Python")[0], "programmation")
        self.assertEqual(classify("Dessine un chat")[0], "creatif")
        self.assertEqual(classify("Bonjour")[0], "conversation")

    def test_no_generation_and_reasons(self):
        n0 = len(self.fake.requests)
        st = {n: L for n in self.models()}
        r = route(self.sys, "Bonjour", state=st, resources=RES)
        self.assertEqual(len(self.fake.requests), n0)                 # aucune requête au modèle
        self.assertEqual(r["etat"], "simulé")
        self.assertTrue(r["raisons"])
        if r["modele"]:
            self.assertIn(r["modele"], self.models())

    def test_manual_unknown_refused_without_substitution(self):
        r = route(self.sys, "Bonjour", model="inconnu-xyz", state={}, resources=RES)
        self.assertIsNone(r["modele"])
        self.assertIn("aucune substitution", r["raisons"][-1])

    def test_context_exclusion(self):
        st = {n: L for n in self.models()}
        r = route(self.sys, "Pourquoi ?", tokens=10**7, state=st, resources=RES)
        self.assertIsNone(r["modele"])
        self.assertTrue(all(c["exclu"] for c in r["candidats"]))

    def test_memory_exclusion_never_unloads(self):
        ms = self.models()
        if len(ms) < 2:
            self.skipTest("un seul modèle local dans la configuration de test")
        st = {ms[0]: L, **{n: U for n in ms[1:]}}
        r = route(self.sys, "Bonjour", state=st, resources={"gpu": {"vram_total_gib": 10.0, "vram_used_gib": 10.0}})
        self.assertIn(r["modele"], (ms[0], None))


if __name__ == "__main__":
    unittest.main()
