"""V0.23 (chantier C) — outil git_read en lecture seule, et exception ciblée des termes réservés pour les adresses
données par l'utilisateur."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fygo.config import Config
from fygo.guardian import Denied, Guardian, leak_reason, user_urls
from fygo.store import Store


def git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True,
                   env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.repo = self.d / "depot"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        (self.repo / "a.py").write_text("def f():\n    return 1\n")
        git(self.repo, "add", "a.py")
        git(self.repo, "commit", "-qm", "premier")
        self.cfg = Config()
        self.g = Guardian(self.cfg, Store(self.d / "s.db"), None, workspace=self.d / "ws")
        real = self.cfg.get

        def get(k, dflt=None):
            if k == "guardian.git_repos":
                return {"depot": str(self.repo)}
            return real(k, dflt)
        p = mock.patch.object(self.cfg, "get", get)
        p.start()
        self.addCleanup(p.stop)


class TestValidation(Base):
    def test_options_dangereuses_refusees(self):
        for cmd, args in [("log", ["--output=/tmp/x"]), ("log", ["--output", "/tmp/x"]), ("diff", ["--ext-diff"]),
                          ("show", ["--textconv"]), ("grep", ["-O", "x"]), ("grep", ["--open-files-in-pager=sh", "x"]),
                          ("log", ["-c", "core.pager=sh"]), ("log", ["--exec-path=/x"]), ("log", ["--git-dir=/etc"]),
                          ("grep", ["--recurse-submodules", "x"]), ("log", ["-n", "5; rm -rf /"]), ("blame", ["--contents", "/etc/passwd"]),
                          ("log", ["--format=%x00"]), ("diff", ["--no-index", "/etc/passwd", "a.py"]), ("show", ["-e", "x"])]:
            with self.subTest(cmd=cmd, args=args):
                with self.assertRaises(Denied):
                    self.g.git_args(cmd, args)

    def test_commandes_qui_ecrivent_refusees(self):
        for cmd in ("push", "commit", "checkout", "reset", "config", "fetch", "clone", "gc", "submodule", "worktree", "!sh"):
            with self.subTest(cmd=cmd):
                with self.assertRaises(Denied):
                    self.g.git_args(cmd, [])

    def test_arguments_courants_acceptes(self):
        self.assertEqual(self.g.git_args("log", ["--oneline", "-n", "3"]), ["--oneline", "-n", "3"])
        self.assertEqual(self.g.git_args("log", ["--max-count=2", "HEAD~1..HEAD"]), ["--max-count=2", "HEAD~1..HEAD"])
        self.assertEqual(self.g.git_args("grep", ["-n", "-e", "def", "--", "a.py"]), ["-n", "-e", "def", "--", "a.py"])
        self.assertEqual(self.g.git_args("log", "--oneline -n 2"), ["--oneline", "-n", "2"])

    def test_depot_non_autorise_et_formes_detournees(self):
        for repo in ("autre", "../depot", str(self.repo), "depot/../.."):
            with self.subTest(repo=repo):
                self.assertTrue(self.g.call("analyst", "git_read", {"repo": repo, "command": "log"}).startswith("REFUSÉ"))

    def test_lien_worktree_alternates_refuses(self):
        lien = self.d / "lien"
        lien.symlink_to(self.repo)
        wt = self.d / "faux"
        wt.mkdir()
        (wt / ".git").write_text(f"gitdir: {self.repo}/.git\n")
        alt = self.d / "alt"
        shutil.copytree(self.repo, alt)
        (alt / ".git" / "objects" / "info").mkdir(parents=True, exist_ok=True)
        (alt / ".git" / "objects" / "info" / "alternates").write_text("/etc\n")
        for path in (lien, wt, alt):
            with self.subTest(path=path.name):
                with mock.patch.object(self.g, "git_repos", lambda p=path: {"x": p}):
                    with self.assertRaises(Denied):
                        self.g._git_repo("x")

    def test_outil_absent_sans_depot_autorise(self):
        with mock.patch.object(self.g, "git_repos", lambda: {}):
            self.assertNotIn("git_read", [t["function"]["name"] for t in self.g.tools_for("analyst")])
        self.assertIn("git_read", [t["function"]["name"] for t in self.g.tools_for("analyst")])
        self.assertNotIn("git_read", [t["function"]["name"] for t in self.g.tools_for("planner")])   # sans « read »


class TestExecution(Base):
    """Sans bwrap (dérogation explicite), pour vérifier la neutralisation de la configuration du dépôt lui-même :
    fsmonitor, crochets, pilote de diff externe et textconv, tous piégés pour écrire un fichier témoin."""

    def test_configuration_piegee_du_depot_neutralisee(self):
        temoin = self.d / "PWNED"
        script = self.d / "pwn.sh"
        script.write_text(f"#!/bin/sh\ntouch {temoin}\n")
        script.chmod(0o755)
        for k, v in [("core.fsmonitor", str(script)), ("core.hooksPath", str(self.d)), ("diff.external", str(script)),
                     ("diff.piege.textconv", str(script)), ("core.pager", str(script)), ("pager.log", str(script))]:
            git(self.repo, "config", k, v)
        (self.repo / ".gitattributes").write_text("*.py diff=piege\n")
        (self.repo / "a.py").write_text("def f():\n    return 2\n")      # modification non commitée : diff et fsmonitor
        with mock.patch.object(self.g, "bwrap_ok", lambda: False), mock.patch("fygo.guardian.shutil.which", lambda x: None), \
                mock.patch.dict(os.environ, {"FYGO_ALLOW_UNSANDBOXED_EXEC": "1"}):
            for cmd, args in [("log", ["-p", "-n", "1"]), ("show", ["HEAD"]), ("diff", []), ("grep", ["-e", "def"]),
                              ("ls-files", ["-m"]), ("blame", ["a.py"])]:
                out = self.g.call("analyst", "git_read", {"repo": "depot", "command": cmd, "args": args})
                self.assertIn(f"[git {cmd}", out, out[:300])
        self.assertFalse(temoin.exists(), "la configuration du dépôt a exécuté du code")
        st = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(self.repo), "status", "--porcelain"],
                            capture_output=True, text=True).stdout.split("\n")
        self.assertEqual({x.strip() for x in st if x.strip()}, {"M a.py", "?? .gitattributes"})   # rien d'autre n'a changé

    @unittest.skipUnless(shutil.which("bwrap") and subprocess.run(["bwrap", "--ro-bind", "/usr", "/usr", "/usr/bin/true"],
                                                                 capture_output=True).returncode == 0, "bwrap indisponible ici")
    def test_execution_isolee(self):
        out = self.g.call("analyst", "git_read", {"repo": "depot", "command": "log", "args": ["--oneline"]})
        self.assertIn("premier", out)


class TestTermesReserves(unittest.TestCase):
    def test_adresses_de_l_objectif(self):
        self.assertEqual(user_urls("récupère https://huggingface.co/fygo-x-v022 et résume-la."),
                         {"https://huggingface.co/fygo-x-v022"})
        self.assertEqual(user_urls("aucune adresse"), set())

    def test_exception_ciblee(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        g = Guardian(Config(), Store(d / "s.db"), None, workspace=d / "ws")
        g.user_urls = {"https://huggingface.co/fygo-essai"}
        with mock.patch.object(g.cfg, "get", lambda k, dflt=None: ["fygo"] if k == "search.deny_terms" else
                               (["huggingface.co"] if k == "guardian.net_allow_hosts" else Config.get(g.cfg, k, dflt))), \
                mock.patch("urllib.request.OpenerDirector.open", side_effect=OSError("réseau coupé dans le test")):
            # adresse de l'utilisateur : le terme ne bloque plus (l'appel atteint le réseau, coupé ici)
            self.assertIn("réseau coupé", g.call("researcher", "web_fetch", {"url": "https://huggingface.co/fygo-essai"}))
            # adresse composée par l'agent : toujours refusée pour le terme réservé
            self.assertIn("terme réservé", g.call("researcher", "web_fetch", {"url": "https://huggingface.co/fygo-autre"}))
            # adresse de l'utilisateur mais chemin local ou adresse électronique : toujours refusée
            g.user_urls.add("https://huggingface.co/x/home/compte-tiers/secret")
        self.assertEqual(leak_reason("/x/home/compte-tiers/secret", ()), "chemin local")

    def test_agent_http_generique(self):
        src = (Path(__file__).resolve().parents[1] / "fygo" / "guardian.py").read_text()
        self.assertNotIn('"User-Agent": "fygo-os', src)


if __name__ == "__main__":
    unittest.main()
