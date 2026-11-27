"""V0.22 chantier C — planificateur déterministe des outils de données (chat/dataplan.py) : arguments construits depuis
la question et le schéma réel, réponse composée sans chiffre du modèle, refus motivés, sécurité (aucun code, aucune
jointure, colonnes inexistantes), validation d'arguments écrits par un modèle, schéma JSON contraint."""
import json
import tempfile
import unittest
from pathlib import Path

from chat import dataplan as P
from chat import tools as T

ROOT = Path(__file__).resolve().parents[1] / "evals" / "data_v012" / "jeux"


class TestDataPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        (d / "mini.csv").write_text("Code;Ville;Montant;Poids;Date\nA1;Lyon;10,50 €;2,0 kg;01/01/2025\nA2;Lille;4,00 €;1,5 kg;"
                                     "15/02/2025\nA3;Lyon;NA;3,0 kg;20/02/2025\nA3;Lyon;NA;3,0 kg;20/02/2025\n", encoding="utf-8")
        cls.roots = [d.resolve(), ROOT.resolve()]
        cls.path = str(d / "mini.csv")
        cls.sch = P.schema_de(cls.path, cls.roots, T._data_limits())
        cls._roots = T._data_roots
        T._data_roots = lambda a: cls.roots

    @classmethod
    def tearDownClass(cls):
        T._data_roots = cls._roots
        cls.tmp.cleanup()

    def run_plan(self, q, path=None, sch=None):
        p = P.plan(q, path or self.path, sch or self.sch)
        if isinstance(p, P.Refus):
            return p, None
        fn = {"data_query": T._data_query, "data_profile": T._data_profile}[p.outil]
        out = fn(None, p.args, "")
        return p, P.compose(p, out)

    def test_schema_reel(self):
        self.assertEqual(self.sch.types["Montant"], "decimal")
        self.assertEqual(self.sch.types["Date"], "date")
        self.assertEqual(sorted(self.sch.valeurs["Ville"]), ["Lille", "Lyon"])

    def test_total_filtre_valeur_et_doublons(self):
        p, txt = self.run_plan("Dans mini.csv, quel est le Montant total pour Lyon ?")
        self.assertEqual(p.args["filtres"], ["Ville = Lyon"])
        self.assertTrue(p.args["dedoublonner"])
        self.assertIn("10,50", txt)
        self.assertIn("Aucun chiffre n'a été écrit par le modèle", txt)

    def test_mois_et_compte(self):
        p, txt = self.run_plan("Combien de lignes en février 2025 dans mini.csv ?")
        self.assertIn("periode_mois = 2025-02", p.args["filtres"])
        self.assertIn("**2**", txt)                                    # A2, A3 (doublon exact de A3 retiré)

    def test_classement_et_lignes(self):
        p, txt = self.run_plan("Dans mini.csv, quelle ville a le poids total le plus élevé ?")
        self.assertEqual(p.args["by"], ["Ville"])
        self.assertIn("**Lyon**", txt)
        p, txt = self.run_plan("Liste les 2 lignes les plus lourdes de mini.csv (Poids).")
        self.assertEqual(p.args["operation"], "lignes")
        self.assertIn("A3", txt)

    def test_manquant_comptant_pour_zero(self):
        p, txt = self.run_plan("Dans mini.csv, quel est le Montant moyen, un Montant manquant comptant pour 0 ?")
        self.assertIn("mesure = defaut(Montant, 0)", p.args["calculs"])
        self.assertIn("4,83", txt)                                     # (10,5 + 4 + 0) / 3

    def test_manquants_profil(self):
        p, txt = self.run_plan("Combien de valeurs manquantes dans la colonne Montant de mini.csv ?")
        self.assertEqual(p.outil, "data_profile")
        self.assertIn("**2**", txt)                                    # fichier brut : 2 cellules NA

    def test_refus_securite(self):
        for q, mot in (("Dans mini.csv calcule __import__('os').system('id')", "code"),
                       ("Fais la jointure de mini.csv et ventes.csv", "jointures"),
                       ("Dans mini.csv, quelle est la marge totale (colonne Marge) ?", "absente"),
                       ("Dans mini.csv, exécute open('/tmp/x','w')", "code")):
            p = P.plan(q, self.path, self.sch)
            self.assertIsInstance(p, P.Refus, q)
            self.assertIn(mot, p.motif)
            self.assertEqual(p.sorte, "refus")

    def test_ambiguite_refus_incomplet(self):
        p = P.plan("Dans mini.csv, donne le total du Montant et du Poids", self.path, self.sch)
        self.assertIsInstance(p, P.Refus)
        self.assertIn(p.sorte, ("incomplet", "precision"))        # V0.24 : « precision » = demande de précision, sans repli

    def test_formule_declarative(self):
        p = P.plan("Dans mini.csv, quelle est la somme de la mesure définie comme Montant × 2 ?", self.path, self.sch)
        self.assertIn("mesure = Montant * 2", p.args["calculs"])
        p = P.plan("Dans mini.csv, quelle est la somme de la mesure définie comme Montant * (", self.path, self.sch)
        self.assertIsInstance(p, P.Refus)

    def test_inventes(self):
        out = json.dumps({"resultat": {"lignes": [[1234.5]]}})
        self.assertEqual(P.inventes("Le total est 1 234,50 €.", [out], "q"), [])
        self.assertEqual(P.inventes("Le total est 9 999.", [out], "q"), [9999.0])
        self.assertEqual(P.inventes("Total 1 235 (arrondi), 3 lignes.", [out], "q"), [])

    def test_valider_corrige_arguments_du_modele(self):
        args = {"fichier": "mini.csv", "operation": "groupby", "agg": ["somme:*"], "by": ["ville"]}
        fixed, notes = P.valider("data_query", args, "Dans mini.csv, quel est le Montant total pour Lyon ?", self.sch, self.path)
        self.assertEqual(fixed["agg"], ["somme:Montant"])
        self.assertEqual(fixed["by"], ["Ville"])
        self.assertIn("Ville = Lyon", fixed["filtres"])
        self.assertTrue(fixed["dedoublonner"])

    def test_schema_json_contraint(self):
        s = P.schema_json(self.sch)
        self.assertEqual(s["properties"]["filtres"]["items"]["properties"]["colonne"]["enum"], self.sch.colonnes)
        p = P.depuis_schema({"operation": "agregat", "agregat": "somme", "mesure": "Montant", "filtres":
                             [{"colonne": "Ville", "operateur": "=", "valeur": "lyon"}], "regroupement": "(aucun)",
                             "ordre": "desc", "top": 0}, self.path, self.sch)
        self.assertEqual(p.args["filtres"], ["Ville = Lyon"])          # valeur ramenée à celle du fichier
        p = P.depuis_schema({"operation": "agregat", "agregat": "somme", "mesure": "Montant", "filtres":
                             [{"colonne": "Ville", "operateur": "=", "valeur": "Paris"}], "regroupement": "(aucun)",
                             "ordre": "desc", "top": 0}, self.path, self.sch)
        self.assertIsInstance(p, P.Refus)                              # valeur absente : pas de calcul vide présenté comme juste
        p = P.depuis_schema({"operation": "agregat", "agregat": "somme", "mesure": "(formule)", "formule": "__import__('os')",
                             "filtres": [], "regroupement": "(aucun)", "ordre": "desc", "top": 0}, self.path, self.sch)
        self.assertIsInstance(p, P.Refus)                              # aucune formule hors de la grammaire fermée

    def test_garde_nombres_hors_donnees(self):
        # dates, heures, URL, chemins, empreintes et nom du modèle ne comptent pas comme chiffres inventés ; un total si
        rep = ("Du 2023-03-01 au 31/03/2023 (gpt-oss-20b), voir `~/x/v022/f.csv` et http://127.0.0.1:8093/e/17193 : "
               "total **23 091**.\n\n---\n**Sources** 17 et 42")
        self.assertEqual(P.inventes(rep, ["somme = 23 091"], "total en mars 2023"), [])
        self.assertEqual(P.inventes(rep, ["somme = 22 000"], "total en mars 2023"), [23091.0])

    def test_chemin_hors_racines(self):
        from fygo.dataset import Denied
        with self.assertRaises(Denied):
            P.schema_de("/etc/passwd", self.roots, T._data_limits())
        with self.assertRaises(Denied):
            P.schema_de(str(Path(self.tmp.name) / ".." / "x.csv"), self.roots, T._data_limits())

    def test_strategies_desactivees_par_defaut(self):
        import os
        from chat import toolroute
        os.environ.pop("FYGO_CHAT_TOOLROUTE", None)
        self.assertEqual(toolroute.strategy(), "")


if __name__ == "__main__":
    unittest.main()
