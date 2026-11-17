"""Version unique (fygo/version.py, ADR-057) : canal stable / développement lu dans le fichier et dans Git."""
import subprocess
import unittest
from pathlib import Path

from fygo import version
from tests.fake import tmpdir


class TestVersion(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir()
        self.root = Path(self.tmp.name)
        (self.root / "fygo").mkdir()
        self.write("1.2.0", "1.3")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "un")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *a):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@localhost", *a], check=True, capture_output=True)

    def write(self, stable, dev):
        (self.root / "fygo" / "__init__.py").write_text(f'__version__ = "{stable}"\n__development__ = "{dev}"\n')

    def test_channels_follow_tags_commits_and_file(self):
        v = version.info(self.root)
        self.assertEqual((v["channel"], v["stable_tag"]), ("développement", None))
        self.assertIn("aucune étiquette Git pour la version stable 1.2.0", v["problems"][0])
        self.git("tag", "-a", "v1.2.0", "-m", "x")
        v = version.info(self.root)
        self.assertEqual((v["channel"], v["development"], v["problems"]), ("stable", None, []))
        self.assertEqual(v["label"], f"FYGO OS 1.2.0 (stable) · commit {v['commit']}")
        (self.root / "a.txt").write_text("x")
        self.git("add", "a.txt")
        self.git("commit", "-qm", "deux")
        v = version.info(self.root)
        self.assertEqual((v["channel"], v["commits_since_stable"], v["development"]), ("développement", 1, "1.3"))
        self.assertIn("FYGO OS 1.2.0 (stable) · Développement V1.3 — 1 commit non publié", v["label"])
        self.write("1.2.0", "1.4")                                      # le fichier est relu à chaque appel, sans redémarrage
        self.assertIn("Développement V1.4", version.info(self.root)["label"])
        self.assertIn("modifications non commitées", version.info(self.root)["label"])

    def test_release_is_one_number_and_one_tag(self):
        self.git("tag", "-a", "v1.2.0", "-m", "x")
        self.write("1.3.0", "")
        self.git("commit", "-qam", "publication 1.3.0")
        self.git("tag", "-a", "v1.3.0", "-m", "x")
        v = version.info(self.root)
        self.assertEqual((v["stable"], v["channel"], v["stable_tag"]), ("1.3.0", "stable", "v1.3.0"))

    def test_repository_reading(self):
        v = version.info()
        self.assertEqual(v["stable"], __import__("fygo").__version__)
        self.assertTrue(v["commit"])


class TestDashboardScript(unittest.TestCase):
    """Sans moteur JavaScript dans les tests : au moins aucune double déclaration `const`/`let` au premier niveau d'une
    fonction (17/11 : `const v` déclaré deux fois dans render() — page bloquée sur « chargement… »)."""

    def test_no_duplicate_declarations(self):
        import re
        src = (Path(__file__).resolve().parent.parent / "fygo" / "dashboard.html").read_text()
        js = src[src.index("<script>") + 8:src.rindex("</script>")]
        for m in re.finditer(r"function (\w+)\([^)]*\)\{", js):
            depth, i, names = 1, m.end(), []
            while depth and i < len(js):
                c = js[i]
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                elif depth == 1:
                    d = re.match(r"(?:const|let)\s+(\w+)\s*=", js[i:])
                    if d and (i == 0 or not (js[i - 1].isalnum() or js[i - 1] == "_")):
                        names.append(d.group(1))
                    for extra in re.finditer(r",\s*(\w+)\s*=", (re.match(r"(?:const|let)\s+[^;]*;", js[i:]) or [""])[0]) if d else ():
                        names.append(extra.group(1))
                i += 1
            dup = {n for n in names if names.count(n) > 1}
            self.assertFalse(dup, f"{m.group(1)}() déclare deux fois : {dup}")
