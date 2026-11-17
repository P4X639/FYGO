"""Base « fygo-docs » : le contrôle de secrets écarte réellement ce qu'il doit écompte-tiers, et rien de la liste n'est un secret."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("kbdocs", ROOT / "scripts" / "kb-fygo-docs.py")
kbdocs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kbdocs)


class TestSecretFilter(unittest.TestCase):
    def scan(self, text: str) -> list[str]:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(text)
        try:
            return kbdocs.secrets_in(Path(f.name))
        finally:
            Path(f.name).unlink()

    def test_real_secrets_are_caught(self):
        for leak in ("jeton : eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
                     "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx",
                     "mot de passe : Zq8rT2vLp9xW4kN7",
                     "password = hunter2hunter2",
                     "-----BEGIN OPENSSH PRIVATE KEY-----",
                     "clé : 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
                     "écrire à adresse@example.net"):
            self.assertTrue(self.scan(leak), leak)

    def test_documented_placeholders_and_hashes_pass(self):
        for ok in ("lignes `courriel : …` et `mot de passe : …`", "empreinte SHA-256 `9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08`",
                   "\"lecteur@exemple.org\" = \"chat-lecteur\"", "commit 2bd60d6", "self.key = load_key(system)"):
            self.assertEqual(self.scan(ok), [], ok)

    def test_no_file_of_the_list_is_rejected_and_no_journal_is_listed(self):
        names = [str(p.relative_to(ROOT)) for p in kbdocs.files()]
        self.assertIn("docs/ADMINISTRATION.md", names)
        for banned in ("docs/ACTIVITY_LOG.md", "HANDOVER.md", "NIGHT_REPORT.md"):
            self.assertNotIn(banned, names)
        self.assertFalse(any(n.startswith("var/") for n in names))
        self.assertEqual([n for n in names if kbdocs.secrets_in(ROOT / n)], [])


class TestDocumentedCommands(unittest.TestCase):
    """Filet de l'assistant : commandes recopiées de la documentation, jamais inventées, seulement si la réponse n'en a pas."""
    DOC = [{"cite": "[fygo-docs · ADMINISTRATION.md #6/13]", "text": "Vérifier : `python3 -m fygo skills test NOM`.\n```sh\npython3 -m fygo skills list\n```"}]

    def setUp(self):
        from chat.assistant import documented_commands
        self.f = documented_commands

    def test_added_when_a_howto_answer_has_no_command(self):
        out = self.f("Comment vérifier qu'un skill fonctionne ?", "Utilisez l'outil skill_test.", self.DOC)
        self.assertIn("`python3 -m fygo skills test NOM`", out)
        self.assertIn("`python3 -m fygo skills list`", out)
        self.assertIn("[fygo-docs · ADMINISTRATION.md #6/13]", out)

    def test_nothing_when_answer_has_a_command_or_not_howto_or_no_docs(self):
        self.assertEqual(self.f("Comment vérifier ?", "Lancez `python3 -m fygo skills test x`.", self.DOC), "")
        self.assertEqual(self.f("Quels skills existent ?", "Trois.", self.DOC), "")
        self.assertEqual(self.f("Comment vérifier ?", "x", []), "")
        self.assertEqual(self.f("Comment vérifier ?", "x", [{"cite": "[c]", "text": "aucune commande ici"}]), "")
