"""Validations par Open WebUI sans le mot de passe du propriétaire : la session de test n'utilise que le compte technique,
refuse un compte expiré, et aucun script de validation ne lit plus les identifiants de l'administrateur."""
import importlib
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


class TestTestSession(unittest.TestCase):
    def setUp(self):
        import chat.owui_session as m
        self.m = importlib.reload(m)
        self.dir = tempfile.TemporaryDirectory()
        self.m.FILE = Path(self.dir.name) / "test-account"
        os.environ.pop("OWUI_TOKEN", None)

    def tearDown(self):
        self.dir.cleanup()

    def write(self, expire: str):
        self.m.FILE.write_text(f"courriel : essai-abc@fygo.local\nmot de passe : x\nid : u1\nexpire : {expire}\n")

    def test_no_account_no_token_is_refused_without_reading_admin_credentials(self):
        opened = []
        real = Path.read_text
        with mock.patch.object(Path, "read_text", lambda p, *a, **k: opened.append(str(p)) or real(p, *a, **k)):
            with self.assertRaises(self.m.NoSession):
                self.m.token()
        self.assertFalse(any("admin-credentials" in p for p in opened))

    def test_expired_account_is_refused(self):
        self.write(time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 60)))
        with self.assertRaises(self.m.NoSession) as e:
            self.m.token()
        self.assertIn("expiré", str(e.exception))

    def test_valid_account_signs_in_with_its_own_credentials_only(self):
        self.write(time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 3600)))
        sent = []
        with mock.patch.object(self.m, "_post", lambda path, body, tok=None: sent.append((path, body)) or {"token": "T"}):
            self.assertEqual(self.m.token(), "T")
            self.m.signout()
        self.assertEqual(sent[0], ("/api/v1/auths/signin", {"email": "essai-abc@fygo.local", "password": "x"}))
        self.assertEqual(sent[1][0], "/api/v1/auths/signout")

    def test_explicit_token_wins(self):
        os.environ["OWUI_TOKEN"] = "explicite"
        try:
            self.assertEqual(self.m.token(), "explicite")
        finally:
            os.environ.pop("OWUI_TOKEN")


class TestNoValidationReadsOwnerPassword(unittest.TestCase):
    def test_validation_scripts_do_not_read_admin_credentials(self):
        for f in ("chat/validate.py", "chat/validate_images.py", "chat/validate_v08.py", "chat/screenshots.py", "chat/owui_session.py"):
            self.assertNotIn("admin-credentials", (ROOT / f).read_text(), f)

    def test_test_account_tool_never_stores_the_admin_password(self):
        src = (ROOT / "scripts" / "openwebui-test-account.py").read_text()
        self.assertIn("getpass.getpass", src)
        self.assertNotRegex(src, r"admin-credentials\"\)\.write|write_text\(.*getpass")
        self.assertIn('"role": "user"', src)                     # compte de test jamais administrateur
        self.assertIn("auths/signout", src)                      # session d'administration fermée
