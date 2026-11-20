"""scripts/essai.py : configuration d'essai, noms, ports (sans lancer de processus)."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("essai", ROOT / "scripts" / "essai.py")
essai = importlib.util.module_from_spec(spec)
spec.loader.exec_module(essai)


class EssaiTest(unittest.TestCase):
    def test_config_rewrites_data_and_port_only(self):
        with tempfile.TemporaryDirectory() as t:
            text = essai.config_for(ROOT, Path(t), 8097)
        self.assertIn(f'data = "{t}/var"', text)
        self.assertRegex(text, r'\[ui\]\s*\nhost = "127\.0\.0\.1"\s*\nport = 8097')
        self.assertNotRegex(text, r'(?m)^port = 8090')
        self.assertIn('host = "127.0.0.1"', text)

    def test_bad_names_refused(self):
        for bad in ("../x", "X", "a/b", "", "a" * 40, "-x"):
            with self.assertRaises(SystemExit):
                essai.folder(bad)
        self.assertEqual(essai.folder("portail-2").name, "portail-2")

    def test_ports_never_overlap_production(self):
        self.assertFalse(set(essai.PORTS) & essai.PROD_PORTS)

    def test_foreign_pid_not_adopted(self):
        import os
        self.assertIsNone(essai.proc_of("nexistepas", os.getpid()))   # ce processus ne porte pas FYGO_ESSAI=nexistepas
        self.assertIsNone(essai.proc_of("x", None))


if __name__ == "__main__":
    unittest.main()
