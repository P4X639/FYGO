import subprocess
import sys
import os
import unittest

class TestVerifScript(unittest.TestCase):
    def run_verif(self, path):
        # Run the script as a subprocess
        result = subprocess.run([sys.executable, "verif.py", path], capture_output=True, text=True)
        return result.stdout.strip()

    def test_existing_path(self):
        output = self.run_verif(".")
        self.assertEqual(output, "Le chemin existe")

    def test_non_existing_path(self):
        output = self.run_verif("/inexistant/absolu")
        self.assertEqual(output, "Le chemin n’existe pas")

if __name__ == "__main__":
    unittest.main()
