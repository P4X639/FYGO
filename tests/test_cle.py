"""Clés locales : l'adaptateur refuse de démarrer et refuse tout accès si sa clé n'est pas sûre (chat/cle.py)."""
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from chat import cle
from chat.adapter import Adapter, load_key
from chat.identity import IdentityError, load_secret, local_headers, principal

from tests.test_chat_adapter import AdapterCase

ROOT = Path(__file__).resolve().parent.parent
BONNE = "Zk3_" + "aB9-xY7qLm" * 4
MAUVAISES = {"vide": "", "espaces": " \n\t ", "courte": "abcDEF123", "42 caractères": "aB9-xY7qLm" * 4 + "Zk", "répétée": "a" * 43,
             "espace au milieu": "aB9-xY7qLm" * 2 + " " + "aB9-xY7qLm" * 3, "deux lignes": BONNE + "\n" + BONNE,
             "accent": "é" + "aB9-xY7qLm" * 5, "caractère interdit": "aB9-xY7qLm" * 5 + "$", "énorme": "aB9-xY7qLm" * 300}


def ecrire(p: Path, texte, mode=0o600):
    p.unlink(missing_ok=True)
    p.write_bytes(texte if isinstance(texte, bytes) else texte.encode())
    p.chmod(mode)


class TestLecture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = Path(self.tmp.name) / "chat-adapter-key"

    def refuse(self, motif=cle.ADAPTATEUR):
        with self.assertRaises(cle.CleInvalide) as c:
            cle.lire(self.f, motif)
        if os.path.lexists(self.f):                             # une clé existante, même mauvaise, n'est jamais remplacée
            with self.assertRaises(cle.CleInvalide):
                cle.provisionner(self.f, lambda: self.fail("aucune clé ne doit être générée"), motif)
        return str(c.exception)

    def test_valeurs_refusees_sans_les_afficher_ni_les_remplacer(self):
        for nom, v in MAUVAISES.items():
            with self.subTest(nom):
                ecrire(self.f, v)
                msg = self.refuse()
                if v.strip():
                    self.assertNotIn(v.strip()[:8], msg)
                self.assertEqual(self.f.read_bytes(), v.encode())
        ecrire(self.f, b"\xff\x00" * 30)
        self.refuse()

    def test_droits_trop_larges_refuses(self):
        for mode in (0o640, 0o604, 0o660, 0o644, 0o620):
            with self.subTest(oct(mode)):
                ecrire(self.f, BONNE, mode)
                self.refuse()

    @unittest.skipIf(os.getuid() == 0, "root lit tout")
    def test_fichier_illisible(self):
        ecrire(self.f, BONNE, 0o000)
        self.refuse()

    def test_autre_proprietaire_refuse(self):
        ecrire(self.f, BONNE)
        with mock.patch("os.getuid", return_value=os.getuid() + 1):
            self.refuse()

    def test_lien_dossier_et_tube_refuses(self):
        cible = self.f.with_name("cible")
        ecrire(cible, BONNE)
        self.f.symlink_to(cible)
        self.refuse()
        self.f.unlink()
        self.f.symlink_to(self.f.with_name("inexistante"))      # lien cassé : ni suivi, ni remplacé
        self.refuse()
        self.f.unlink()
        self.f.mkdir()
        self.refuse()
        self.f.rmdir()
        os.mkfifo(self.f, 0o600)                                # ne doit pas bloquer le démarrage
        self.refuse()

    def test_cle_valide_et_fin_de_ligne(self):
        for fin in ("", "\n"):
            ecrire(self.f, BONNE + fin)
            self.assertEqual(cle.lire(self.f), BONNE)

    def test_absente_refusee_sans_creation(self):
        self.assertIn("provisionner", self.refuse())
        self.assertEqual(list(self.f.parent.iterdir()), [])
        with self.assertRaises(cle.CleAbsente):
            cle.lire(self.f.parent / "dossier-absent" / "chat-adapter-key")

    def test_provisionnement_explicite(self):
        cle.provisionner(self.f, lambda: secrets.token_urlsafe(32))
        k = cle.lire(self.f)
        self.assertEqual(self.f.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(cle.CleInvalide):                # seconde création refusée, clé intacte
            cle.provisionner(self.f, lambda: BONNE)
        self.assertEqual(cle.lire(self.f), k)
        cle.provisionner(self.f, lambda: BONNE, remplacer=True)
        self.assertEqual(cle.lire(self.f), BONNE)
        self.assertEqual([p.name for p in self.f.parent.iterdir()], [self.f.name])

    def test_echec_de_creation_ne_laisse_rien_et_garde_l_ancienne(self):
        for remplacer in (False, True):
            if remplacer:
                ecrire(self.f, BONNE)
            with mock.patch("os.fsync", side_effect=OSError("disque plein")), self.assertRaises(cle.CleInvalide):
                cle.provisionner(self.f, lambda: secrets.token_urlsafe(32), remplacer=remplacer)
            for mauvaise in ("", "faible"):                     # générateur défaillant : contrôlé avant la mise en place
                with self.assertRaises(cle.CleInvalide):
                    cle.provisionner(self.f, lambda: mauvaise, remplacer=remplacer)
            self.assertEqual([p.name for p in self.f.parent.iterdir()], [self.f.name] if remplacer else [])
        self.assertEqual(cle.lire(self.f), BONNE)

    @unittest.skipIf(os.getuid() == 0, "root écrit partout")
    def test_dossier_non_modifiable(self):
        self.f.parent.chmod(0o500)
        try:
            with self.assertRaises(cle.CleInvalide):
                cle.provisionner(self.f, lambda: BONNE)
        finally:
            self.f.parent.chmod(0o700)

    def test_creations_simultanees_une_seule_reussit(self):
        b = threading.Barrier(8)

        def un(_):
            b.wait()
            try:
                cle.provisionner(self.f, lambda: secrets.token_urlsafe(32))
                return cle.lire(self.f)
            except cle.CleInvalide:
                return None
        with ThreadPoolExecutor(8) as ex:
            ok = [k for k in ex.map(un, range(8)) if k]
        self.assertEqual(ok, [cle.lire(self.f)])


class TestAdaptateur(AdapterCase):
    def fichier(self):
        return self.sys.cfg.path("data", "var") / "chat-adapter-key"

    def test_construction_refusee_avec_une_cle_inutilisable(self):
        for nom, v in MAUVAISES.items():
            with self.subTest(nom):
                ecrire(self.fichier(), v)
                for f in (lambda: load_key(self.sys), lambda: Adapter(self.sys, "http://127.0.0.1:1")):
                    with self.assertRaises(cle.CleInvalide):
                        f()

    def test_cle_faible_en_memoire_tout_acces_refuse(self):
        """Défense en profondeur : même si une clé vide arrivait en mémoire, l'API resterait fermée."""
        for k in ("", "x", "a" * 43):
            self.adapter.key = k
            for h in (None, "", k or " "):
                with self.subTest(cle=len(k), entete=h):
                    self.assertEqual(self.call("/v1/models", key=h)[0], 401)
                    self.assertEqual(self.call("/v1/chat/completions", {"model": "fygo-rag", "messages": []}, key=h)[0], 401)

    def test_acces_normal_et_refus_habituels(self):
        self.assertEqual(self.call("/v1/models")[0], 200)
        for h in (None, "", "fausse"):
            self.assertEqual(self.call("/v1/models", key=h)[0], 401)

    def test_absente_construction_refusee_et_rien_n_est_cree(self):
        self.fichier().unlink()
        for f in (lambda: load_key(self.sys), lambda: Adapter(self.sys, "http://127.0.0.1:1")):
            with self.assertRaises(cle.CleAbsente):
                f()
        self.assertFalse(self.fichier().exists())


class TestIdentite(AdapterCase):
    def test_secret_inutilisable_refuse(self):
        d = self.sys.cfg.path("data", "var")
        f = d / "chat-identity-key"
        self.sys.cfg.raw.setdefault("chat", {})["identity"] = "jwt"
        for v in ("", "\n", "abc", "0" * 64, "g" * 64):
            with self.subTest(len(v)):
                ecrire(f, v)
                with self.assertRaises(cle.CleInvalide):
                    load_secret(d)
                with self.assertRaises(cle.CleInvalide):
                    Adapter(self.sys, "http://127.0.0.1:1")
                with self.assertRaises(IdentityError):
                    local_headers(self.sys.cfg)
        with self.assertRaises(IdentityError):
            principal(self.sys.cfg, {"X-OpenWebUI-User-Jwt": "a.b.c"}, "")
        f.unlink()
        for appel in (lambda: load_secret(d), lambda: Adapter(self.sys, "http://127.0.0.1:1")):
            with self.assertRaises(cle.CleAbsente):
                appel()
        with self.assertRaises(IdentityError):
            local_headers(self.sys.cfg)
        self.assertFalse(f.exists())
        _, motif, creer = cle.CLES["identite"]
        cle.provisionner(f, creer, motif)
        self.assertRegex(load_secret(d), r"^[0-9a-f]{64}$")


class TestProgramme(unittest.TestCase):
    """Le vrai programme, dans un dossier de données temporaire."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.var = self.d / "var"
        self.var.mkdir()
        self.conf = self.d / "fygo.toml"
        self.conf.write_text((ROOT / "fygo.toml").read_text())
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    def test_refus_de_demarrer_sans_base_ni_port_ni_fuite(self):
        for nom, v, mode in (("absente", None, 0), ("vide", "", 0o600), ("faible", "motdepasse", 0o600), ("droits", BONNE, 0o644)):
            with self.subTest(nom):
                if v is not None:
                    ecrire(self.var / "chat-adapter-key", v, mode)
                p = subprocess.run([sys.executable, "-m", "chat.adapter"], cwd=ROOT, capture_output=True, text=True, timeout=60,
                                   env={**os.environ, "FYGO_CONFIG": str(self.conf), "FYGO_CHAT_ADAPTER_PORT": str(self.port)})
                self.assertEqual(p.returncode, cle.EX_CONFIG, p.stderr[-500:])
                self.assertIn("REFUS DE DÉMARRER", p.stderr)
                self.assertNotIn("Traceback", p.stderr)
                if v:
                    self.assertNotIn(v, p.stdout + p.stderr)
                self.assertEqual([x.name for x in self.var.iterdir()], [] if v is None else ["chat-adapter-key"])    # ni base, ni clé
                with socket.socket() as s:
                    self.assertNotEqual(s.connect_ex(("127.0.0.1", self.port)), 0)

    def test_open_webui_ne_recoit_jamais_une_cle_inutilisable(self):
        racine = self.d / "depot"
        (racine / "scripts").mkdir(parents=True)
        (racine / "var").mkdir()
        (racine / "chat").symlink_to(ROOT / "chat")
        (racine / "scripts/openwebui.sh").write_text((ROOT / "scripts/openwebui.sh").read_text())
        bin_ = self.d / "bin"
        bin_.mkdir()
        temoin = self.d / "podman-appele"
        (bin_ / "podman").write_text(f"#!/bin/sh\ntouch '{temoin}'\n")
        (bin_ / "podman").chmod(0o700)
        env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(self.d), "FYGO_OPENWEBUI_NAME": "essai",
               "FYGO_OPENWEBUI_DATA": str(self.d / "donnees"), "PYTHONDONTWRITEBYTECODE": "1"}
        run = lambda: subprocess.run(["bash", str(racine / "scripts/openwebui.sh"), "run"], capture_output=True, text=True, timeout=30, env=env)
        for v, mode in ((None, 0), ("", 0o600), ("faible", 0o600), (BONNE, 0o644)):
            if v is not None:
                ecrire(racine / "var/chat-adapter-key", v, mode)
            p = run()
            self.assertEqual(p.returncode, cle.EX_CONFIG, p.stderr)
            self.assertFalse(temoin.exists())
        ecrire(racine / "var/chat-adapter-key", BONNE)
        self.assertEqual(run().returncode, 0)
        self.assertTrue(temoin.exists())

    def test_commandes_explicites(self):
        f = self.var / "chat-adapter-key"
        reg = self.conf.parent / "registre-essai.txt"           # jamais le vrai registre : « remplacer » y écrit
        ecrire(reg, "a" * 64 + "\n")
        maison = self.conf.parent / "maison"
        maison.mkdir()

        def run(*a):
            p = subprocess.run([sys.executable, "-m", "chat.cle", *a], cwd=ROOT, capture_output=True, text=True, timeout=30,
                               env={**os.environ, "FYGO_CONFIG": str(self.conf), "FYGO_CLES_REVOQUEES": str(reg),
                                    "HOME": str(maison)})
            if f.exists() and f.read_text():
                self.assertNotIn(f.read_text(), p.stdout + p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            return p.returncode
        for a in ((), ("provisionner",), ("remplacer", "adaptateur"), ("remplacer", "adaptateur", "oui"), ("provisionner", "autre"),
                  ("provisionner", "adaptateur", "--je-confirme")):
            self.assertEqual(run(*a), 2, a)
        self.assertEqual(run("verifier", "adaptateur"), cle.EX_CONFIG)
        self.assertEqual(list(self.var.iterdir()), [])
        self.assertEqual(run("provisionner", "adaptateur"), 0)
        k = cle.lire(f)
        self.assertEqual(run("verifier", "adaptateur"), 0)
        self.assertEqual(run("provisionner", "adaptateur"), cle.EX_CONFIG)
        self.assertEqual(cle.lire(f), k)
        self.assertEqual(run("remplacer", "adaptateur", "--je-confirme"), 0)
        self.assertNotEqual(cle.lire(f), k)
        self.assertIn(cle.empreinte(k), reg.read_text())
        self.assertEqual(list(maison.iterdir()), [])            # rien n'est écrit dans le dossier personnel

    def test_unites_sans_relance_en_boucle(self):
        for u in ("fygo-chat-adapter", "fygo-chat"):
            self.assertIn(f"RestartPreventExitStatus={cle.EX_CONFIG}", (ROOT / f"deploy/{u}.service").read_text())


if __name__ == "__main__":
    unittest.main()
