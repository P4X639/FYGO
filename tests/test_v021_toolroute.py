"""V0.21 (chantier D) : présélection des outils de données — chat/toolroute.py. Désactivée par défaut."""
import os
import unittest
from unittest import mock

from chat import toolroute as tr


def T(n):
    return {"type": "function", "function": {"name": n, "description": "", "parameters": {}}}


ALL = [T(n) for n in ("kb_search", "docspace_inventory", "data_profile", "data_query", "data_analyse", "mission_propose")]
names = lambda ts: [t["function"]["name"] for t in ts]


class TestToolRoute(unittest.TestCase):
    def test_desactive_par_defaut(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FYGO_CHAT_TOOLROUTE", None)
            self.assertEqual(tr.strategy(), "")
            out, extra, _ = tr.route("Dans ventes.csv, total ?", ALL)
            self.assertEqual(out, ALL)
            self.assertEqual(extra, "")

    def test_valeur_inconnue_ignoree(self):
        with mock.patch.dict(os.environ, {"FYGO_CHAT_TOOLROUTE": "nimporte"}):
            self.assertEqual(tr.strategy(), "")

    def test_detection(self):
        self.assertTrue(tr.is_data_request("Dans releves_magasins.csv, quel est le total ?"))
        self.assertTrue(tr.is_data_request("Analyse le fichier de ventes par région"))
        self.assertFalse(tr.is_data_request("Qu'est-ce qu'un fichier CSV ?"))
        self.assertFalse(tr.is_data_request("Comment lire ventes.csv avec pandas ?"))
        self.assertFalse(tr.is_data_request("Combien font 17 × 23 ?"))

    def test_hybride(self):
        out, extra, _ = tr.route("Dans ventes.csv, le CA par région ?", ALL, "hybride")
        self.assertEqual(set(names(out)), {"docspace_inventory", "data_profile", "data_query", "data_analyse"})
        self.assertIn("data_analyse", extra)
        out, extra, _ = tr.route("Bonjour, que sais-tu faire ?", ALL, "hybride")
        self.assertNotIn("data_analyse", names(out))
        self.assertIn("kb_search", names(out))
        self.assertEqual(extra, "")

    def test_regles(self):
        self.assertEqual(names(tr.route("Dans ventes.csv, total ?", ALL, "regles")[0]), ["data_analyse"])
        self.assertEqual(names(tr.route("Liste les 5 premières lignes de ventes.csv", ALL, "regles")[0]), ["data_query"])
        self.assertEqual(names(tr.route("Quelles colonnes contient ventes.csv ?", ALL, "regles")[0]), ["data_profile"])

    def test_jamais_d_ajout(self):
        sans = [t for t in ALL if t["function"]["name"] not in tr.DATA]    # compte sans droits sur les données
        for s in tr.STRATEGIES:
            out, _, _ = tr.route("Dans ventes.csv, total ?", sans, s)
            self.assertEqual(out, sans)

    def test_descriptions(self):
        out, extra, _ = tr.route("Dans ventes.csv, total ?", ALL, "descriptions")
        self.assertEqual(out, ALL)
        self.assertIn("UN appel", extra)


if __name__ == "__main__":
    unittest.main()


class TestNormalisationArguments(unittest.TestCase):
    """V0.21 : notations du modèle relevées sur le jeu outils_v021 (× −, IFNULL / COALESCE, colonne sans accent)."""

    def test_operateurs_et_alias(self):
        from chat.tools import _normalise_ops
        out, ch = _normalise_ops({"mesure": "CA = Quantité × Prix − IFNULL(Remise, 0)", "filtres": ["Retour = non"]})
        self.assertEqual(out["mesure"], "CA = Quantité * Prix - defaut(Remise, 0)")
        self.assertIn("mesure", ch)
        self.assertNotIn("filtres", ch)

    def test_mesure_sans_nom(self):
        from chat.tools import _normalise_ops
        self.assertEqual(_normalise_ops({"mesure": "Quantité * Prix"})[0]["mesure"], "valeur = Quantité * Prix")
        self.assertEqual(_normalise_ops({"mesure": "Montant TTC"})[0]["mesure"], "Montant TTC")

    def test_colonnes_sans_accent(self):
        from chat.tools import _columns_fold
        new, ch = {"filtres": ["region = Grand Est", "Retour = non"], "dimensions": ["categorie"]}, {}
        _columns_fold(new, ["Région", "Catégorie", "Retour"], ch)
        self.assertEqual(new["filtres"], ["Région = Grand Est", "Retour = non"])
        self.assertEqual(new["dimensions"], ["Catégorie"])

    def test_declare(self):
        import json as j
        from chat.tools import _declare_norm
        self.assertIn("expressions_normalisees", j.loads(_declare_norm('{"a": 1}', {"mesure": ["x"]})))
        self.assertEqual(_declare_norm('{"a": 1}', {}), '{"a": 1}')


class TestLancementMissionConfig(unittest.TestCase):
    def test_fygo_config_transmis(self):
        from chat.assistant import Assistant
        seen = {}

        def run(cmd, **kw):
            seen["cmd"] = cmd
            return mock.Mock(returncode=0, stdout="", stderr="")
        a = Assistant.__new__(Assistant)
        with mock.patch.dict(os.environ, {"FYGO_CONFIG": "/x/essai/fygo.toml", "FYGO_CHAT_MISSIONS": "systemd"}), \
                mock.patch("chat.assistant.subprocess.run", run), mock.patch("chat.assistant.shutil.which", lambda n: "/usr/bin/systemd-run"):
            a._launch(["run", "x"], "P-1")
        self.assertIn("--setenv=FYGO_CONFIG=/x/essai/fygo.toml", seen["cmd"])
