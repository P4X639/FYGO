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
        self.assertEqual(self.g.git_args("log", ["-1", "--pretty=format:%h %s"]), ["-1", "--pretty=format:%h %s"])
        for bad in (["--pretty=format:%x00"], ["--format=%(trailers)"], ["--pretty=format:%C(red)"], ["-1234"]):
            with self.assertRaises(Denied):
                self.g.git_args("log", bad)
        with self.assertRaises(Denied):
            self.g.git_args("grep", ["-1"])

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
        # la liste blanche de configuration refuse d'abord ce dépôt ; on la court-circuite pour éprouver la 2ᵉ ligne (-c)
        self.assertIn("configuration non admise", self.g.call("analyst", "git_read", {"repo": "depot", "command": "log"}))
        with mock.patch.object(self.g, "bwrap_ok", lambda: False), mock.patch("fygo.guardian.shutil.which", lambda x: None), \
                mock.patch.object(self.g, "_git_config_ok", lambda c: None), \
                mock.patch.dict(os.environ, {"FYGO_ALLOW_UNSANDBOXED_EXEC": "1"}):
            for cmd, args in [("log", ["-p", "-n", "1"]), ("show", ["HEAD"]), ("diff", []), ("grep", ["-e", "def"]),
                              ("ls-files", ["-m"]), ("blame", ["a.py"])]:
                out = self.g.call("analyst", "git_read", {"repo": "depot", "command": cmd, "args": args})
                self.assertIn(f"[git {cmd}", out, out[:300])
        self.assertFalse(temoin.exists(), "la configuration du dépôt a exécuté du code")
        st = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(self.repo), "status", "--porcelain"],
                            capture_output=True, text=True).stdout.split("\n")
        self.assertEqual({x.strip() for x in st if x.strip()}, {"M a.py", "?? .gitattributes"})   # rien d'autre n'a changé

    def test_execution_isolee(self):
        if not self.g.bwrap_ok():
            self.skipTest("bwrap indisponible ici (bac à sable Claude Code) ; exécuté hors bac à sable le 26/11")
        out = self.g.call("analyst", "git_read", {"repo": "depot", "command": "log", "args": ["--oneline"]})
        self.assertIn("premier", out)
        # 2ᵉ ligne de défense : même si la liste blanche de configuration était franchie, le filtre piégé ne voit ni son
        # script ni le dossier du témoin (seuls /usr et le dépôt, en lecture seule, sont montés ; réseau coupé)
        t, sc = self.d / "PWNED", self.d / "pwn.sh"
        sc.write_text(f"#!/bin/sh\ntouch {t}\ncat\n")
        sc.chmod(0o755)
        git(self.repo, "config", "filter.piege.clean", str(sc))
        (self.repo / ".gitattributes").write_text("*.py filter=piege\n")
        os.utime(self.repo / "a.py", (1, 1))
        with mock.patch.object(self.g, "_git_config_ok", lambda c: None):
            for cmd in ("diff", "ls-files"):
                self.g.call("analyst", "git_read", {"repo": "depot", "command": cmd, "args": ["-m"] if cmd == "ls-files" else []})
        self.assertFalse(t.exists())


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

    def test_adresses_du_chat_ecrites_par_l_utilisateur_seulement(self):
        """Depuis le chat, l'objectif est reformulé par le modèle : une adresse qu'il ajoute (injection lue sur une page, par
        exemple) n'échappe pas aux termes réservés ; seule celle que l'utilisateur a écrite ET gardée dans l'objectif."""
        from types import SimpleNamespace
        from chat.tools import _mission_propose
        evs = []
        a = SimpleNamespace(user_text="Récupère https://huggingface.co/fygo-page-v023 et résume-la.",
                            s=SimpleNamespace(store=SimpleNamespace(event=lambda k, d, **kw: evs.append(d))),
                            a=SimpleNamespace(who=lambda: SimpleNamespace(tag="local")))
        _mission_propose(a, {"goal": "Résumer https://huggingface.co/fygo-page-v023 et https://huggingface.co/fygo-ajout-du-modele"}, "c")
        self.assertEqual(evs[0]["adresses"], ["https://huggingface.co/fygo-page-v023"])
        _mission_propose(a, {"goal": "Résumer la page demandée (adresse omise par le modèle)"}, "c")
        self.assertNotIn("adresses", evs[1])

    def test_orchestrateur_intersection_pour_le_chat(self):
        from unittest import mock as m
        from tests.fake import FakeLLM, make_cfg, tmpdir
        from fygo.system import System
        from fygo.agents import Orchestrator
        t, fake = tmpdir(), FakeLLM()
        self.addCleanup(t.cleanup)
        self.addCleanup(fake.close)
        s = System(make_cfg(t.name, fake.url))
        self.addCleanup(s.store.db.close)
        seen = []
        with m.patch.object(Orchestrator, "_run", lambda self_, goal, mid, ws, **kw: seen.append(set(self_.guardian.user_urls)) or {}):
            goal = "Résumer https://huggingface.co/fygo-a et https://huggingface.co/fygo-b"
            s.orchestrator.run(goal, lance_par="chat:local", adresses=["https://huggingface.co/fygo-a", "https://x.org/fygo-c"])
            s.orchestrator.run(goal + " ", lance_par="web:essai")
            s.orchestrator.run(goal + "  ", lance_par="chat:local")
        self.assertEqual(seen, [{"https://huggingface.co/fygo-a"}, {"https://huggingface.co/fygo-a", "https://huggingface.co/fygo-b"}, set()])

    def test_adresse_utilisateur_et_motif_de_jeton(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        g = Guardian(Config(), Store(d / "s.db"), None, workspace=d / "ws")
        g._outbound("/fygo-essai-page-inexistante-v022?", terms=False)                    # mots séparés : admis
        for bad in ("/x?token=a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8", "/home/compte-tiers/x", "/x?m=a@b.org"):
            with self.assertRaises(Denied):
                g._outbound(bad, terms=False)
        with self.assertRaises(Denied):
            g._outbound("/fygo-essai-page-inexistante-v022?")                               # composée par un agent

    def test_agent_http_generique(self):
        src = (Path(__file__).resolve().parents[1] / "fygo" / "guardian.py").read_text()
        self.assertNotIn('"User-Agent": "fygo-os', src)


class TestEvasion(Base):
    """V0.23 (validation du chantier D) : tentatives d'évasion, sans bwrap (le cas le plus exposé), par l'appel réel de l'outil."""

    def run_(self, cmd, args):
        with mock.patch.object(self.g, "bwrap_ok", lambda: False), mock.patch("fygo.guardian.shutil.which", lambda x: None), \
                mock.patch.dict(os.environ, {"FYGO_ALLOW_UNSANDBOXED_EXEC": "1"}):
            return self.g.call("analyst", "git_read", {"repo": "depot", "command": cmd, "args": args})

    def test_chemins_hors_depot(self):
        for cmd, args in [("diff", ["/etc/hostname", "a.py"]), ("diff", ["--", "/etc/hostname", "a.py"]),
                          ("diff", ["../s.db", "a.py"]), ("log", ["--", "x/../../s.db"]), ("grep", ["-e", "x", "~/.bashrc"]),
                          ("show", ["HEAD:../x"]), ("blame", [".."]), ("ls-files", ["/"])]:
            with self.subTest(cmd=cmd, args=args):
                out = self.run_(cmd, args)
                self.assertTrue(out.startswith("REFUSÉ") and "hors du dépôt" in out, out[:200])
        self.assertIn("premier", self.run_("log", ["--oneline", "HEAD~0..HEAD", "--", "a.py"]) + self.run_("log", ["--oneline"]))

    def test_options_d_evasion(self):
        for cmd, args in [("log", ["--upload-pack=sh"]), ("log", ["--upload-pack", "sh"]), ("log", ["--outp=/tmp/x"]),
                          ("log", ["-c"]), ("log", ["--git-dir", "/etc"]), ("log", ["--work-tree=/"]), ("grep", ["--no-index", "x"]),
                          ("diff", ["--no-index", "a", "b"]), ("ls-files", ["--recurse-submodules"]), ("log", ["--exec=sh"]),
                          ("diff", ["--submodule=diff"]), ("log", ["-pn5"]), ("grep", ["--open-files-in-pager"]),
                          ("log", ["-L", ":f:a.py"]), ("show", ["--output-indicator-new=x"])]:
            with self.subTest(args=args):
                self.assertTrue(self.run_(cmd, args).startswith("REFUSÉ"))

    def test_filtre_clean_piege(self):
        """Constaté avant correctif : un filtre « clean » du dépôt s'exécutait sur « git diff » et « ls-files -m »."""
        t, sc = self.d / "PWNED", self.d / "pwn.sh"
        sc.write_text(f"#!/bin/sh\ntouch {t}\ncat\n")
        sc.chmod(0o755)
        git(self.repo, "config", "filter.piege.clean", str(sc))
        (self.repo / ".gitattributes").write_text("*.py filter=piege\n")
        os.utime(self.repo / "a.py", (1, 1))
        for cmd, args in [("diff", []), ("ls-files", ["-m"]), ("grep", ["-e", "def"]), ("blame", ["a.py"])]:
            self.assertIn("configuration non admise", self.run_(cmd, args))
        self.assertFalse(t.exists())

    def test_configurations_refusees_et_admises(self):
        for k, v in [("alias.log", "!sh"), ("include.path", "/etc/gitconfig"), ("core.sshCommand", "sh"),
                     ("uploadpack.packObjectsHook", "sh"), ("extensions.partialClone", "origin"), ("core.fsmonitor", "sh"),
                     ("diff.x.command", "sh"), ("remote.origin.promisor", "true")]:
            with self.subTest(k=k):
                git(self.repo, "config", k, v)
                self.assertIn("configuration non admise", self.run_("log", ["-n", "1"]))
                git(self.repo, "config", "--unset", k)
        git(self.repo, "config", "remote.origin.url", "https://example.org/x.git")
        git(self.repo, "config", "user.name", "x")
        self.assertIn("premier", self.run_("log", ["--oneline"]))

    def test_commondir_et_liens_dans_git(self):
        (self.repo / ".git" / "commondir").write_text("/etc\n")
        self.assertIn("renvoie ailleurs", self.run_("log", []))
        (self.repo / ".git" / "commondir").unlink()
        (self.repo / ".git" / "lien").symlink_to("/etc")
        self.assertIn("renvoie ailleurs", self.run_("log", []))

    def test_lecture_seule_et_depot_intact(self):
        avant = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
        idx = (self.repo / ".git" / "index").read_bytes()
        for cmd, args in [("log", ["--stat", "-n", "1"]), ("show", ["--name-only", "HEAD"]), ("diff", ["--cached"]),
                          ("ls-files", ["-s"]), ("grep", ["-n", "-e", "return"]), ("blame", ["-s", "a.py"])]:
            self.assertIn(f"[git {cmd}", self.run_(cmd, args))
        self.assertEqual(avant, subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
        self.assertEqual(idx, (self.repo / ".git" / "index").read_bytes())   # --no-optional-locks : index non réécrit
        self.assertFalse(list((self.repo / ".git").glob("*.lock")))


if __name__ == "__main__":
    unittest.main()
