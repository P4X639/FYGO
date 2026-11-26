"""V0.22 (sécurité F) — l'aide ne fait rien : `--help` de chaque script et de chaque module de chat à point d'entrée, et les
commandes de consultation corrigées, n'écrivent rien (audit evals/audit_cli.py, docs/V022-SECURITE.md).

Origine : le 25/11, `scripts/kb-fygo-docs.py --help` a réindexé fygo-docs en production ; l'audit du 26/11 a trouvé 36 scripts
dont `--help` exécutait le travail (évaluations, comptes d'essai, sauvegardes) et `mutations-securite.py --help` qui
neutralisait un contrôle de sécurité dans le code."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def entry_points() -> list[list[str]]:
    out = [[str(p.relative_to(ROOT))] for p in sorted((ROOT / "scripts").glob("*.py"))]
    for p in sorted((ROOT / "chat").glob("*.py")):
        if p.name != "__init__.py" and "if __name__" in p.read_text():
            out.append(["-m", f"chat.{p.stem}"])
    return out


class TestAideSansEffet(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "var").mkdir()
        (self.tmp / "home").mkdir()
        toml = (ROOT / "fygo.toml").read_text().replace('data = "var"', f'data = "{self.tmp / "var"}"', 1)
        (self.tmp / "fygo.toml").write_text(toml)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("FYGO_")} | {
            "FYGO_CONFIG": str(self.tmp / "fygo.toml"), "HOME": str(self.tmp / "home"), "PYTHONDONTWRITEBYTECODE": "1"}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def files(self) -> set[str]:
        return {str(p.relative_to(self.tmp)) for p in self.tmp.rglob("*") if p.is_file() and p.name != "fygo.toml"}

    def test_help_n_ecrit_rien(self):
        code_var = ROOT / "var"
        before_code = {str(p) for p in code_var.rglob("*")} if code_var.exists() else set()
        bad = []
        for ep in entry_points():
            for opt in ("--help", "-h"):
                before = self.files()
                p = subprocess.run([sys.executable, *ep, opt], cwd=ROOT, env=self.env, capture_output=True, text=True, timeout=60,
                                   stdin=subprocess.DEVNULL)
                new = self.files() - before
                if new or p.returncode not in (0,):
                    bad.append((" ".join(ep), opt, p.returncode, sorted(new)[:3], (p.stderr or p.stdout)[-120:]))
        after_code = {str(p) for p in code_var.rglob("*")} if code_var.exists() else set()
        self.assertEqual(bad, [])
        self.assertEqual(after_code - before_code, set(), "écriture dans le var/ du dossier de code")

    def test_version_n_ouvre_pas_la_base(self):
        p = subprocess.run([sys.executable, "-m", "fygo", "version"], cwd=ROOT, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertFalse((self.tmp / "var" / "fygo.db").exists())

    def test_mutations_refuse_sans_argument_et_en_production(self):
        p = subprocess.run([sys.executable, "scripts/mutations-securite.py", "--help"], cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("M1 Host hors boucle locale True", p.stdout)          # aucune mutation exécutée
        self.assertFalse((ROOT / "--help").exists())
        q = subprocess.run([sys.executable, str(ROOT / "scripts/mutations-securite.py"), str(self.tmp / "o.json")], cwd=self.tmp,
                           capture_output=True, text=True, timeout=30)
        self.assertNotEqual(q.returncode, 0)                                 # hors de la racine du clone : refus
        self.assertFalse((self.tmp / "o.json").exists())


class TestConsultationSansEcriture(unittest.TestCase):
    def test_plan_cli_ne_journalise_pas(self):
        from fygo import plan
        src = (ROOT / "fygo" / "__main__.py").read_text()
        self.assertIn("journal=False", src)
        self.assertIn("journal: bool = True", Path(plan.__file__).read_text())

    def test_stats_bilingue_ne_cree_pas_le_cache(self):
        from fygo.bilingual import Bilingual
        from fygo.config import Config
        with tempfile.TemporaryDirectory() as d:
            b = Bilingual(Config(), None, cache_path=Path(d) / "c.sqlite") if "cache_path" in Bilingual.__init__.__code__.co_varnames else None
            if b is None:
                self.skipTest("constructeur différent")
            st = b.stats()
            self.assertTrue(st.get("absent"))
            self.assertFalse((Path(d) / "c.sqlite").exists())

    def test_images_du_chat_sous_le_dossier_de_donnees(self):
        src = (ROOT / "chat" / "adapter.py").read_text()
        self.assertIn('return self.system.cfg.data_dir / "media" / "chat"', src)
        self.assertNotIn('cfg.base / "var" / "media"', src)


if __name__ == "__main__":
    unittest.main()


class TestDonneesDeMission(unittest.TestCase):
    """V0.22 (J4) : les données collées dans la demande suivent la mission ; une entrée fabriquée par les agents bloque."""

    def test_extraction_csv_et_bloc(self):
        from chat.tools import donnees_collees
        t = "Calcule.\n\nregion,mois,ventes\nNord,janvier,1200\nNord,février,1350\nSud,janvier,980\n\nfin"
        self.assertEqual(donnees_collees(t), [{"nom": "donnees-1.csv", "contenu": "region,mois,ventes\nNord,janvier,1200\nNord,février,1350\nSud,janvier,980\n"}])
        self.assertEqual(donnees_collees("```json\n{\"a\": 1}\n```")[0]["nom"], "donnees-1.json")
        self.assertEqual(donnees_collees("Une phrase, avec, des virgules."), [])

    def test_entree_fabriquee_bloque(self):
        from fygo import checks
        from fygo.store import Store
        with tempfile.TemporaryDirectory() as d:
            st = Store(Path(d) / "s.db")
            mid = st.mission_create("Analyse les données fournies et écris ventes.md")
            ws = Path(d) / "ws"
            (ws / "donnees").mkdir(parents=True)
            (ws / "donnees" / "ventes.csv").write_text("a,b\n1,2\n")
            (ws / "ventes.md").write_text("# Ventes\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
            r = checks.check("Analyse les données fournies et écris ventes.md", ws, st, mission_id=mid, claims_blocking=False)
            ent = [c for c in r["checks"] if c["check"] == "entrees"]
            self.assertTrue(ent and all(c["ok"] is False and c["blocking"] for c in ent), r["checks"])
            self.assertFalse(r["ok"])
            st.event("mission_data", {"origine": "x", "fichiers": [["ventes.csv", "0" * 16]]}, mid)
            r2 = checks.check("Analyse les données fournies et écris ventes.md", ws, st, mission_id=mid, claims_blocking=False)
            self.assertFalse([c for c in r2["checks"] if c["check"] == "entrees"], r2["checks"])


class TestPerimetreFichiers(unittest.TestCase):
    def test_lien_physique_refuse(self):
        from fygo.config import Config
        from fygo.guardian import Guardian
        from fygo.store import Store
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ws = d / "ws"
            ws.mkdir()
            (d / "secret.txt").write_text("SECRET")
            os.link(d / "secret.txt", ws / "dur")
            g = Guardian(Config(), Store(d / "s.db"), workspace=ws)
            self.assertNotIn("SECRET", g.call("developer", "fs_read", {"path": "dur"}))
            g.call("developer", "fs_write", {"path": "dur", "content": "x"})
            self.assertEqual((d / "secret.txt").read_text(), "SECRET")
