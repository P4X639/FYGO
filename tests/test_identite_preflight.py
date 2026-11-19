"""Contrôle préalable de l'activation de l'identité (V0.8) : la modification proposée de fygo.toml est valide, minimale,
conserve les commentaires, n'élargit aucun droit existant et ne s'applique jamais d'elle-même."""
import importlib.util
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("preflight", ROOT / "scripts" / "identite-preflight.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


class TestPreflight(unittest.TestCase):
    def test_proposed_config_is_valid_minimal_and_idempotent(self):
        text = (ROOT / "fygo.toml").read_text()
        new = P.proposed_toml(text, "proprietaire@example.org")
        old, cfg = tomllib.loads(text), tomllib.loads(new)
        self.assertEqual(cfg["chat"]["identity"], "jwt")
        self.assertEqual(cfg["chat"]["users"], {"proprietaire@example.org": "chat"})
        self.assertEqual(cfg["chat"]["default_role"], "chat-essai")
        self.assertEqual(cfg["guardian"]["roles"]["chat-essai"], ["kb"])
        self.assertEqual(cfg["knowledge"]["access"]["chat-essai"], ["python-docs"])
        for role, rights in old["guardian"]["roles"].items():           # aucun droit existant modifié
            self.assertEqual(cfg["guardian"]["roles"][role], rights)
        removed = [l for l in text.splitlines() if l not in new.splitlines()]
        self.assertEqual(len(removed), 2)                                # seules les lignes identity et default_role changent
        self.assertEqual(P.proposed_toml(new, "proprietaire@example.org").count("chat-essai = "), 2)   # rejouée : rien en double
        self.assertEqual(text, (ROOT / "fygo.toml").read_text())        # rien écrit

    def test_malformed_email_is_rejected(self):
        for bad in ('a"]\nidentity="off', "pas-un-courriel", "x@y", "a b@c.fr"):
            self.assertIsNone(P.EMAIL.match(bad), bad)
        self.assertTrue(P.EMAIL.match("prenom.nom@example.org"))
