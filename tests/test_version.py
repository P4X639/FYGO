"""Version unique (fygo/version.py, ADR-057) : canal stable / développement lu dans le fichier et dans Git."""
import subprocess
import unittest
from pathlib import Path

from fygo import version
from tests.fake import tmpdir


class TestVersion(unittest.TestCase):
    """V0.16 : source unique = étiquettes Git. Publiée (vX.Y.Z), production (vNNN-rcN du commit en service), candidate
    (vNNN-rcN non fusionnée), synchronisation (HEAD ≠ commit chargé). Régression du 22/11 : « Développement V0.10 »
    écrit à la main et HEAD du dépôt affiché au lieu du commit en service."""

    def setUp(self):
        self.tmp = tmpdir()
        self.root = Path(self.tmp.name)
        (self.root / "fygo").mkdir()
        self.write("1.2.0")
        self.git("init", "-q", "-b", "main")
        self.commit("un")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@localhost", *a],
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, stable):
        (self.root / "fygo" / "__init__.py").write_text(f'__version__ = "{stable}"\n')

    def commit(self, msg, path="fygo/a.py"):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(msg)
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "--short", "HEAD")

    def test_sans_etiquette_puis_publiee(self):
        v = version.info(self.root)
        self.assertEqual((v["channel"], v["stable_tag"], v["production"]), ("développement", None, None))
        self.assertIn("aucune étiquette Git de version publiée", v["problems"][0])
        self.git("tag", "-a", "v1.2.0", "-m", "x")
        v = version.info(self.root)
        self.assertEqual((v["channel"], v["stable"], v["problems"]), ("stable", "1.2.0", []))
        self.assertEqual(v["label"], f"FYGO OS 1.2.0 (version publiée) · commit en service {v['commit']}")

    def test_production_candidate_et_synchronisation(self):
        self.git("tag", "-a", "v1.2.0", "-m", "x")
        self.git("checkout", "-q", "-b", "v015")
        self.commit("rc1")
        self.git("tag", "v015-rc1")
        self.commit("rc2")
        self.git("tag", "v015-rc2")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "v015-rc1", "-m", "fusion rc1")
        v = version.info(self.root)
        self.assertEqual((v["channel"], v["production"], v["production_tag"]), ("production", "0.15", "v015-rc1"))
        self.assertEqual((v["development"], v["candidate_tag"]), ("0.15", "v015-rc2"))       # rc2 non fusionnée : candidate
        self.assertIn("FYGO OS 0.15 en production (v015-rc1) · dernière version publiée 1.2.0", v["label"])
        self.assertIn("candidate 0.15 (v015-rc2) non fusionnée", v["label"])
        self.assertNotIn("Développement V", v["label"])
        loaded = self.git("rev-parse", "--short", "HEAD")
        self.git("merge", "-q", "--no-ff", "v015-rc2", "-m", "fusion rc2")
        self.commit("notes", "docs/n.md")
        v = version.info(self.root, loaded=loaded)                 # le service tourne encore sur la fusion de rc1
        self.assertEqual((v["commit"], v["production_tag"]), (loaded, "v015-rc1"))
        self.assertIn(f"commit en service {loaded}", v["label"])
        self.assertEqual(v["code_non_charge"], ["fygo/a.py"])
        self.assertIn("1 fichier(s) de code non chargé(s), redémarrage nécessaire", v["label"])
        v = version.info(self.root)                               # après redémarrage
        self.assertEqual((v["production_tag"], v["candidate_tag"], v["code_non_charge"]), ("v015-rc2", None, []))
        docs_only = self.git("rev-parse", "--short", "HEAD~1")
        self.assertIn("code identique (documentation seulement)", version.info(self.root, loaded=docs_only)["label"])
        self.assertEqual(version.rc_version("v09-rc1"), "0.9")
        self.assertEqual(version.latest_rc(["v09-rc1", "v010-rc1", "v015-rc2", "v015-rc10"]), "v015-rc10")

    def test_miroir_init_controle(self):
        self.git("tag", "-a", "v1.2.0", "-m", "x")
        self.write("1.3.0")
        self.git("commit", "-qam", "bump")
        v = version.info(self.root)
        self.assertEqual(v["stable"], "1.2.0")                    # l'étiquette fait foi
        self.assertIn("fygo/__init__.py déclare 1.3.0", v["problems"][0])
        self.git("tag", "-a", "v1.3.0", "-m", "x")
        self.assertEqual(version.info(self.root)["stable"], "1.3.0")

    def test_lecture_du_depot(self):
        v = version.info()
        self.assertEqual(v["stable"], __import__("fygo").__version__)
        self.assertFalse(hasattr(__import__("fygo"), "__development__"))   # plus aucune version écrite à la main
        self.assertTrue(v["commit"])
        self.assertEqual(v["commit"], version.LOADED)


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
