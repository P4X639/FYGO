"""M1-C — fiabilité des preuves : base d'évaluation explicite (M1-R3), profil de production versionné (M1-R2)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import fiab2_score as F  # noqa: E402
from chat import profil  # noqa: E402


class BaseEvaluee(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        self.prod = d / "prod.db"; self.prod.write_bytes(b"prod")
        self.copie = d / "copie.db"; self.copie.write_bytes(b"copie")
        self.lien = d / "lien.db"; self.lien.symlink_to(self.prod)
        p = mock.patch.object(F, "PROD_DB", self.prod)
        p.start(); self.addCleanup(p.stop)

    def test_base_non_designee_refusee(self):
        with self.assertRaises(SystemExit) as e:
            F.base_evaluee({})
        self.assertIn("FYGO_EVAL_DB absent", str(e.exception))

    def test_base_de_production_refusee_meme_par_un_lien(self):
        for v in (str(self.prod), str(self.lien), str(self.prod.parent / "." / "prod.db")):
            with self.assertRaises(SystemExit) as e:
                F.base_evaluee({"FYGO_EVAL_DB": v})
            self.assertIn("PRODUCTION", str(e.exception))

    def test_fichier_absent_refuse_copie_acceptee_et_empreinte(self):
        with self.assertRaises(SystemExit):
            F.base_evaluee({"FYGO_EVAL_DB": str(self.copie) + ".x"})
        self.assertEqual(F.base_evaluee({"FYGO_EVAL_DB": str(self.copie)}), str(self.copie))
        self.assertEqual(len(F.empreinte(str(self.copie))), 16)
        self.assertNotEqual(F.empreinte(str(self.copie)), F.empreinte(str(self.prod)))

    def test_aucun_chemin_de_production_par_defaut(self):
        src = (Path(F.__file__)).read_text()
        self.assertNotIn('os.environ.get("FYGO_EVAL_DB", "/home', src)


class ProfilProduction(unittest.TestCase):
    def test_profil_rc5_identique_aux_onze_variables_relevees(self):
        p = profil.profil()
        self.assertEqual(len(p), 11)                    # 10 relevées le 27/11, plus le sélecteur simplifié de V0.28 (28/11)
        self.assertEqual(p["FYGO_CHAT_EXPERIMENTAL"], "1")
        self.assertEqual(p.pop("FYGO_CHAT_MODELES"), "simple")
        self.assertTrue(all(v == "1" for v in p.values()))

    def test_ecarts_detectes(self):
        env = profil.profil()
        self.assertEqual(profil.ecarts(env), [])
        env.pop("FYGO_CHAT_DEADLINE"); env["FYGO_CHAT_WEB"] = "0"; env["FYGO_CHAT_NAV"] = "1"; env["PATH"] = "/bin"
        e = profil.ecarts(env)
        self.assertEqual(len(e), 3, e)
        self.assertTrue(any("FYGO_CHAT_DEADLINE absente" in x for x in e))
        self.assertTrue(any("FYGO_CHAT_WEB=0" in x for x in e))
        self.assertTrue(any("FYGO_CHAT_NAV=1 hors profil" in x for x in e))

    def test_appliquer_ne_remplace_pas_une_variable_posee(self):
        env = {"FYGO_CHAT_DEADLINE": "0"}
        profil.appliquer(env=env)
        self.assertEqual(env["FYGO_CHAT_DEADLINE"], "0")
        self.assertEqual(env["FYGO_CHAT_EXPERIMENTAL"], "1")

    def test_profil_inconnu_refuse(self):
        with self.assertRaises(KeyError):
            profil.profil("rc9")


if __name__ == "__main__":
    unittest.main()
