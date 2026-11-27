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
    PARCOURS = "base"   # M1-C : vérifie le parcours de base nommé (repli)
    def setUp(self):
        super().setUp()
        self.prepare()

    def tearDown(self):
        self.cleanup()
        super().tearDown()

    def test_base_assistant_unchanged(self):
        self.assertEqual(type(self.adapter.assistant).__name__, "Assistant")
        self.check()


class TestReglesV024(__import__("unittest").TestCase):
    """Règles V0.24 du planificateur, sur un fichier synthétique (indépendant des jeux d'évaluation)."""
    @classmethod
    def setUpClass(cls):
        import tempfile
        from chat import dataplan as P
        cls.P = P
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        (d / "ventes.csv").write_text("Ref;Zone;Date;Montant;Poids\nR1;Est;01/01/2025;10;1\nR2;Ouest;15/01/2025;20;2\n"
                                      "R3;Est;03/02/2025;30;3\nR4;Ouest;20/02/2025;50;\nR4;Ouest;20/02/2025;50;\n", encoding="utf-8")
        cls.root = d.resolve()
        cls.path = str(cls.root / "ventes.csv")
        cls.sch = P.schema_de(cls.path, [cls.root], T._data_limits())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, q):
        def run(o, a):
            return {"data_query": T._data_query, "data_profile": T._data_profile}[o](None, {**a, "fichier": a["fichier"]}, ""), "ok"
        old = T._data_roots
        T._data_roots = lambda a: [self.root]
        try:
            return self.P.traiter(q, self.path, self.sch, run)
        finally:
            T._data_roots = old

    def test_mot_outil_pas_une_valeur(self):
        text, _, acts = self.ask("Quel est le montant moyen dans ventes.csv ?")
        self.assertEqual(len(acts), 1)
        self.assertNotIn("Zone", str(acts[0][1].get("filtres")))
        self.assertIn("27,50", text)                                     # (10+20+30+50)/4, doublon retiré
        _, _, acts = self.ask("Quel est le montant moyen de la zone Est dans ventes.csv ?")
        self.assertIn("Zone = Est", str(acts[0][1]["filtres"]))

    def test_ecart_type_et_variance_jamais_remplaces(self):
        _, _, acts = self.ask("Quel est l'écart-type du Montant dans ventes.csv ?")
        self.assertEqual(acts[0][1]["agg"], ["ecart_type:Montant"])
        _, _, acts = self.ask("Quelle est la variance du Montant dans ventes.csv ?")
        self.assertEqual(acts[0][1]["agg"], ["variance:Montant"])

    def test_refus_explicites(self):
        for q, motif in (("Quelle est la moyenne géométrique du Montant dans ventes.csv ?", "non pris en charge"),
                         ("Quel est le montant total le 30/02/2025 dans ventes.csv ?", "date invalide"),
                         ("ventes.csv : quelle est la moyenne de la colonne Ref ?", "texte (non numérique)")):
            text, _, acts = self.ask(q)
            self.assertFalse(acts, q)
            self.assertIn(motif, text)
            self.assertIn("Aucun chiffre n'est donné", text)

    def test_pas_de_total_implicite(self):
        text, _, acts = self.ask("ventes.csv : quel est le montant de la zone Ouest ?")
        self.assertFalse(acts)
        self.assertIn("préciser", text)

    def test_comparaison_toutes_les_parties(self):
        text, _, acts = self.ask("ventes.csv : compare le montant total des zones Est et Ouest.")
        self.assertEqual(len(acts), 2)
        self.assertIn("40", text)
        self.assertIn("70", text)
        self.assertIn("Comparaison", text)
        text, _, acts = self.ask("Dans ventes.csv, donne le montant minimal et le montant maximal.")
        self.assertEqual(sorted(a[1]["agg"][0] for a in acts), ["max:Montant", "min:Montant"])

    def test_deux_periodes_et_brut(self):
        _, _, acts = self.ask("ventes.csv : montant total en janvier 2025 comparé à février 2025 ?")
        self.assertEqual(len(acts), 2)
        text, _, acts = self.ask("Combien de lignes compte ventes.csv (doublons compris) ?")
        self.assertIs(acts[0][1]["dedoublonner"], False)
        self.assertIn("**5**", text)

    def test_feuille_citee(self):
        self.assertEqual(self.P.feuille_citee("Dans la feuille Effectifs de budget.xlsx, total ?"), "Effectifs")
        self.assertIsNone(self.P.feuille_citee("Dans budget.xlsx, total ?"))
