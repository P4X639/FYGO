"""V0.20 : attente DNS des collectes planifiées et bilan de surveillance sur les périodes sans mesure."""
import importlib.util
import unittest
from pathlib import Path

from fygo import reseau

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bilan", ROOT / "scripts" / "surveillance-bilan.py")
bilan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bilan)


class Horloge:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class TestReseau(unittest.TestCase):
    def test_resolu_au_troisieme_essai(self):
        h, n = Horloge(), {"k": 0}

        def res(_):
            n["k"] += 1
            return n["k"] >= 3
        ok, s, essais = reseau.attendre(["a"], delai=60, pas=5, horloge=h, dormir=h.dormir, resoudre=res)
        self.assertEqual((ok, s, essais), (True, 10.0, 3))

    def test_delai_maximal_respecte(self):
        h = Horloge()
        ok, s, essais = reseau.attendre(["a", "b"], delai=20, pas=5, horloge=h, dormir=h.dormir, resoudre=lambda _: False)
        self.assertFalse(ok)
        self.assertLessEqual(s, 20)
        self.assertEqual(essais, 5)

    def test_code_tempfail(self):
        self.assertEqual(reseau.main(["--delai", "0", "--pas", "1", "--hote", "nexiste-pas.invalid"]), reseau.EX_TEMPFAIL)

    def test_unites_enveloppees(self):
        for u in ("fygo-intel-collect.service", "fygo-observatoire.service"):
            s = (ROOT / "deploy" / u).read_text()
            self.assertIn("ExecStart=/usr/bin/python3 -m fygo.reseau --delai 300 -- ", s)
            self.assertIn("RestartForceExitStatus=75", s)
            self.assertIn("StartLimitBurst=3", s)


class TestBilanTrous(unittest.TestCase):
    IV = 300

    def test_periode_sans_passage_est_un_trou_entier(self):
        self.assertEqual(bilan.trous([], 0, 86400, self.IV), [(0, 86400)])

    def test_bords_comptes(self):
        runs = [{"ts": t} for t in (3600, 3900, 4200)]
        self.assertEqual(bilan.trous(runs, 0, 8000, self.IV), [(0, 3600), (4200, 8000)])

    def test_pas_de_trou(self):
        runs = [{"ts": t} for t in range(0, 3001, 300)]
        self.assertEqual(bilan.trous(runs, 0, 3100, self.IV), [])

    def test_arret_machine_attendu(self):
        boots = [(0, 1000), (5000, 9000)]
        self.assertIn("machine arrêtée", bilan.nature_trou(900, 5100, boots))
        self.assertIn("machine arrêtée", bilan.nature_trou(2000, 5100, boots))     # trou entièrement dans l'arrêt

    def test_collecteur_interrompu_machine_allumee(self):
        boots = [(0, 1000), (5000, 9000)]
        self.assertIn("à examiner", bilan.nature_trou(6000, 7000, boots))

    def test_avant_mise_en_service(self):
        self.assertIn("pas encore en service", bilan.nature_trou(0, 3600, [(0, 9000)], premier=3600))


if __name__ == "__main__":
    unittest.main()
