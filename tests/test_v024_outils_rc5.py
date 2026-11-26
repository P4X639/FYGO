"""V0.24 chantier C — les outils de données à arguments déterministes (FYGO_CHAT_TOOLROUTE=mixte) doivent aussi s'appliquer
dans l'assistant expérimental (palier 5, configuration rc5 de la production : FYGO_CHAT_EXPERIMENTAL=1).

Constat de l'essai v023o (26/11) : AssistantExp.answer ne passait pas par data_direct ; le modèle y écrivait les arguments
(« mesure='*' », colonne mal orthographiée) et la réponse échouait, alors que les mesures V0.22 avaient été faites sans rc5."""
import os
from pathlib import Path

from chat import tools as T
from tests.test_chat_experimental import ExpCase
from tests.test_chat_assistant import AssistantCase


class _Data:
    def prepare(self):
        d = Path(self.tmp.name) / "donnees"
        d.mkdir(exist_ok=True)
        (d / "mini.csv").write_text("Code;Ville;Montant\nA1;Lyon;10,50\nA2;Lille;4,00\nA3;Lyon;2,00\n", encoding="utf-8")
        self.sys.cfg.raw.setdefault("chat", {})["outils_donnees"] = True
        self._roots = T._data_roots
        T._data_roots = lambda a: [d.resolve()]
        os.environ["FYGO_CHAT_TOOLROUTE"] = "mixte"

    def cleanup(self):
        T._data_roots = self._roots
        os.environ.pop("FYGO_CHAT_TOOLROUTE", None)

    def check(self):
        text = self.talk(("user", "Dans mini.csv, quel est le total de Montant pour la ville Lyon ?"))
        self.assertIn("12,5", text)
        self.assertIn("Aucun chiffre n'a été écrit par le modèle", text)
        self.assertIn("arguments deterministe", text)
        self.assertFalse([r for r in self.fake.requests if "FYGO Assistant" in r["messages"][0]["content"]])
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='chat_dataplan'")
        self.assertTrue(ev)


class TestDataHookRc5(ExpCase, _Data):
    def setUp(self):
        super().setUp()
        self.prepare()

    def tearDown(self):
        self.cleanup()
        super().tearDown()

    def test_experimental_assistant_uses_dataplan(self):
        self.assertEqual(type(self.adapter.assistant).__name__, "AssistantExp")
        self.check()

    def test_off_without_toolroute(self):
        os.environ.pop("FYGO_CHAT_TOOLROUTE", None)
        self.talk(("user", "Dans mini.csv, quel est le total de Montant ?"))
        self.assertFalse(self.sys.store.rows("SELECT data FROM events WHERE kind='chat_dataplan'"))


class TestDataHookBase(AssistantCase, _Data):
    def setUp(self):
        super().setUp()
        self.prepare()

    def tearDown(self):
        self.cleanup()
        super().tearDown()

    def test_base_assistant_unchanged(self):
        self.assertEqual(type(self.adapter.assistant).__name__, "Assistant")
        self.check()
