"""Une clé révoquée ne revient jamais, même après la restauration d'une ancienne sauvegarde."""
import io
import os
import secrets
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from chat import cle

ROOT = Path(__file__).resolve().parent.parent


class TestRevocation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.reg = self.d / "ailleurs" / "cles-revoquees.txt"
        p = mock.patch.dict(os.environ, {"FYGO_CLES_REVOQUEES": str(self.reg)})
        p.start()
        self.addCleanup(p.stop)
        self.vieille, self.f = secrets.token_urlsafe(32), self.d / "chat-adapter-key"

    def archive(self, cle_=None, nom="var.tar.gz", membre="var/chat-adapter-key"):
        a = self.d / nom
        with tarfile.open(a, "w:gz") as t:
            for n, v in (("var/donnee.txt", b"utile"), (membre, (cle_ or self.vieille).encode()), ("var/chat-identity-key", b"0123456789abcdef" * 4)):
                m = tarfile.TarInfo(n)
                m.size, m.mode = len(v), 0o600
                t.addfile(m, io.BytesIO(v))
        return a

    def run_(self, *a):
        p = subprocess.run([sys.executable, str(ROOT / "scripts/cles-revoquees.py"), *map(str, a)], capture_output=True, text=True, timeout=30)
        self.assertNotIn(self.vieille, p.stdout + p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        return p.returncode

    def poser(self, k):
        self.f.unlink(missing_ok=True)
        self.f.write_text(k)
        self.f.chmod(0o600)

    def test_cle_restauree_refusee_nouvelle_acceptee_et_archive_intacte(self):
        a = self.archive()
        avant = a.read_bytes()
        self.poser(self.vieille)
        with self.assertRaisesRegex(cle.CleInvalide, "déclaré mais absent"):
            cle.lire(self.f)
        with mock.patch.dict(os.environ, {"HOME": str(self.d)}):
            os.environ.pop("FYGO_CLES_REVOQUEES")
            self.assertEqual(cle.lire(self.f), self.vieille)              # registre ni déclaré ni présent
        self.assertEqual(self.run_("revoquer", a), 0)
        self.assertEqual(self.run_("revoquer", a), 0)                     # sans doublon
        self.assertEqual(self.reg.read_text().count(cle.empreinte(self.vieille)), 1)
        self.assertNotIn(self.vieille, self.reg.read_text())
        self.assertEqual(self.reg.stat().st_mode & 0o777, 0o600)
        for f in (lambda: cle.lire(self.f),):
            with self.assertRaisesRegex(cle.CleInvalide, "RÉVOQUÉE"):
                f()
        self.assertEqual(self.run_("verifier", self.f), 1)
        self.assertEqual(self.run_("archive", a), 1)
        neuve = self.archive(secrets.token_urlsafe(32), "neuve.tar.gz")
        self.assertEqual(self.run_("archive", neuve), 0)
        self.poser(secrets.token_urlsafe(32))
        self.assertEqual(self.run_("verifier", self.f), 0)
        self.assertEqual(a.read_bytes(), avant)

    def test_extraction_sans_les_cles(self):
        for i, membre in enumerate(("var/chat-adapter-key", "./var/chat-adapter-key", "var/./chat-adapter-key")):
            dest = self.d / f"dest{i}"
            self.assertEqual(self.run_("extraire", self.archive(membre=membre, nom=f"{i}.tar.gz"), dest), 0)
            self.assertEqual(sorted(str(p.relative_to(dest)) for p in dest.rglob("*") if p.is_file()), ["var/donnee.txt"])
        self.assertEqual(self.run_("extraire", self.archive(), self.d / "dest0"), 1)      # jamais dans un dossier non vide

    def test_registre_douteux_refus(self):
        self.poser(secrets.token_urlsafe(32))
        self.reg.parent.mkdir()
        for contenu, mode in (("", 0o600), ("# vide\n", 0o600), ("pas-une-empreinte\n", 0o600), ("a" * 64 + "\n", 0o666)):
            self.reg.write_text(contenu)
            self.reg.chmod(mode)
            with self.assertRaises(cle.CleInvalide):
                cle.lire(self.f)
        self.reg.unlink()
        self.reg.symlink_to(self.f)
        with self.assertRaises(cle.CleInvalide):
            cle.lire(self.f)

    def test_remplacer_revoque_d_abord_l_ancienne(self):
        conf = self.d / "fygo.toml"
        conf.write_text((ROOT / "fygo.toml").read_text())
        (self.d / "var").mkdir()
        self.f = self.d / "var" / "chat-adapter-key"
        self.poser(self.vieille)
        run = lambda: subprocess.run([sys.executable, "-m", "chat.cle", "remplacer", "adaptateur", "--je-confirme"], cwd=ROOT,
                                     capture_output=True, text=True, timeout=30, env={**os.environ, "FYGO_CONFIG": str(conf)})
        self.reg.parent.mkdir()
        self.reg.write_text("mal formé\n")                                # registre douteux : l'ancienne clé reste en place
        self.reg.chmod(0o600)
        self.assertEqual(run().returncode, cle.EX_CONFIG)
        self.assertEqual(self.f.read_text(), self.vieille)
        self.reg.write_text("a" * 64 + "\n")
        self.assertEqual(run().returncode, 0)
        self.assertNotEqual(cle.lire(self.f), self.vieille)
        self.assertIn(cle.empreinte(self.vieille), cle.revoquees())
        self.poser("")                                                    # clé déjà inutilisable : remplacement possible
        self.assertEqual(run().returncode, 0)
        self.poser(self.vieille)                                          # clé révoquée restaurée : remplacement possible
        self.assertEqual(run().returncode, 0)

    def test_registre_perdu_recree_meme_avec_une_cle_en_service(self):
        racine = self.d / "depot"                                # copie minimale : jamais la vraie clé ni le vrai registre
        (racine / "scripts").mkdir(parents=True)
        (racine / "chat").mkdir()
        (racine / "var").mkdir()
        for f in ("scripts/cles-revoquees.py", "chat/cle.py"):
            (racine / f).write_text((ROOT / f).read_text())
        (racine / "chat/__init__.py").write_text("")
        service = racine / "var/chat-adapter-key"
        service.write_text(secrets.token_urlsafe(32))
        service.chmod(0o600)
        archive = self.archive()
        run = lambda: subprocess.run([sys.executable, "scripts/cles-revoquees.py", "revoquer", str(archive)], cwd=racine,
                                     capture_output=True, text=True, timeout=30,
                                     env={**os.environ, "FYGO_CLES_REVOQUEES": str(self.reg)})
        self.assertFalse(self.reg.exists())
        p = run()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(cle.revoquees(), {cle.empreinte(self.vieille)})
        self.reg.unlink()
        service.write_text(self.vieille)                         # la clé en service n'est jamais révoquée
        self.assertEqual(run().returncode, 1)
        self.assertFalse(self.reg.exists())

    def test_initialiser_une_seule_fois(self):
        run = lambda: subprocess.run([sys.executable, "scripts/cles-revoquees.py", "initialiser"], cwd=ROOT, capture_output=True,
                                     text=True, timeout=30, env={**os.environ, "FYGO_CLES_REVOQUEES": str(self.reg)})
        self.assertEqual(run().returncode, 0)
        avant = self.reg.read_text()
        self.assertEqual((self.reg.stat().st_mode & 0o777, len(cle.revoquees())), (0o600, 1))
        self.assertEqual(run().returncode, 1)
        self.assertEqual(self.reg.read_text(), avant)

    def test_unites_exigent_le_registre(self):
        for u in ("fygo-chat-adapter", "fygo-chat"):
            self.assertIn("Environment=FYGO_CLES_REVOQUEES=%h/.local/share/fygo/cles-revoquees.txt",
                          (ROOT / f"deploy/{u}.service").read_text())

    def test_archive_anormale_refusee(self):
        self.assertEqual(self.run_("revoquer", self.archive("faible")), 1)
        (self.d / "x.tar.gz").write_bytes(b"rien")
        self.assertEqual(self.run_("archive", self.d / "x.tar.gz"), 1)
        self.assertFalse(self.reg.exists())


if __name__ == "__main__":
    unittest.main()
