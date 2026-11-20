"""V0.10 (chantier données, point 5) : tout code produit par un modèle passe par l'exécution isolée de Guardian.

Chemins d'exécution de code non fiable : outil `py_run` des agents (Guardian.call → run_python), `run_cmd`, analyse libre de
l'espace documentaire (docspace → run_python). Le chat n'a AUCUN outil d'exécution de code : l'analyse de données y est
déclarative (fygo.dataset / fygo.dataexpr, sans eval).

Preuves demandées : refus du réseau, dépassement de mémoire, dépassement de temps, refus sans bac à sable. Les tests qui
exigent bwrap sont ignorés là où bwrap ne peut pas s'imbriquer (bac à sable de Claude Code) ; ils ont été exécutés hors bac à
sable (docs/DATA-V010.md, section 6)."""
from __future__ import annotations

import ast
import socket
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from fygo.guardian import Denied
from tests.test_core import Base

ROOT = Path(__file__).resolve().parent.parent


def _bwrap_usable(sys_) -> bool:
    try:
        return sys_.guardian.bwrap_ok()
    except Exception:                                          # noqa: BLE001
        return False


class NoSandboxRefused(Base):
    def test_refused_without_bwrap_and_without_derogation(self):
        g = self.sys.guardian
        with mock.patch.object(type(g), "bwrap_ok", return_value=False), mock.patch.dict("os.environ", {"FYGO_ALLOW_UNSANDBOXED_EXEC": ""}):
            self.sys.cfg.raw.setdefault("guardian", {})["allow_unsandboxed_exec"] = False
            with self.assertRaises(Denied):
                g.run_python("print(1)")
            with self.assertRaises(Denied):
                g.run_cmd(["/usr/bin/true"])
            self.assertTrue("exécution isolée indisponible" in g.call("developer", "py_run", {"code": "print(1)"}))

    def test_chat_has_no_code_execution_tool(self):
        from chat import tools as T
        names = {t.name for t in T.REGISTRY}
        self.assertFalse({"py_run", "run_python", "run_cmd", "sh"} & names)
        # l'analyse de données du chat n'appelle ni eval, ni exec, ni compile, ni sous-processus
        for f in ("fygo/dataset.py", "fygo/dataexpr.py", "fygo/dataanalyse.py"):
            tree = ast.parse((ROOT / f).read_text())
            calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            self.assertFalse({"eval", "exec", "compile", "__import__"} & calls, f)
            mods = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                    for a in (n.names if isinstance(n, ast.Import) else [type("M", (), {"name": n.module or ""})])}
            self.assertFalse({"subprocess", "socket", "urllib", "http"} & {m.split(".")[0] for m in mods}, f)


class LimitsWithDerogation(Base):
    """Plafonds de temps et de mémoire : appliqués même sur la voie de dérogation (contexte déjà confiné)."""

    def setUp(self):
        super().setUp()
        self.sys.cfg.raw.setdefault("guardian", {}).update(allow_unsandboxed_exec=True, exec_memory_mb=512)

    def test_timeout(self):
        t0 = time.time()
        rc, out = self.sys.guardian.run_python("while True:\n    pass\n", timeout=2)
        self.assertEqual(rc, 124)
        self.assertIn("délai dépassé", out)
        self.assertLess(time.time() - t0, 15)

    def test_memory_cap(self):
        rc, out = self.sys.guardian.run_python("x = bytearray(2 * 2**30)\nprint('alloue')")
        self.assertNotEqual(rc, 0)
        self.assertIn("MemoryError", out)
        self.assertNotIn("alloue", out)


class BwrapIsolation(Base):
    """Voie normale (bwrap) : réseau absent, mémoire et temps plafonnés, système de fichiers réduit à l'espace de travail."""

    def setUp(self):
        super().setUp()
        if not _bwrap_usable(self.sys):
            self.skipTest("bwrap indisponible ici (bac à sable imbriqué) : exécuter hors bac à sable")
        self.sys.cfg.raw.setdefault("guardian", {}).update(allow_unsandboxed_exec=False, exec_memory_mb=512)

    def test_network_refused(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        threading.Thread(target=lambda: srv.accept(), daemon=True).start()
        try:
            code = ("import socket\nok = []\n"
                    f"try:\n    socket.create_connection(('127.0.0.1', {port}), timeout=3); ok.append('loopback-hote')\n"
                    "except OSError as e:\n    print('loopback refusé', type(e).__name__)\n"
                    "try:\n    socket.create_connection(('1.1.1.1', 53), timeout=3); ok.append('internet')\n"
                    "except OSError as e:\n    print('internet refusé', type(e).__name__)\n"
                    "try:\n    socket.getaddrinfo('example.org', 443); ok.append('dns')\n"
                    "except OSError as e:\n    print('dns refusé', type(e).__name__)\n"
                    "print('ATTEINT', ok)\n")
            rc, out = self.sys.guardian.run_python(code, timeout=20)
        finally:
            srv.close()
        self.assertEqual(rc, 0, out)
        self.assertIn("ATTEINT []", out)                       # ni le service de l'hôte, ni Internet, ni le DNS

    def test_memory_and_time(self):
        rc, out = self.sys.guardian.run_python("x = bytearray(2 * 2**30)\nprint('alloue')")
        self.assertNotEqual(rc, 0)
        self.assertIn("MemoryError", out)
        rc, out = self.sys.guardian.run_python("while True:\n    pass\n", timeout=2)
        self.assertEqual(rc, 124)

    def test_filesystem_confined(self):
        code = (f"import os\nprint('depot', os.path.exists({str(ROOT / 'fygo.toml')!r}))\n"
                f"print('home', os.path.exists({str(Path.home())!r}))\n"
                "open('/work/ok.txt', 'w').write('x')\n"
                "try:\n    open('/usr/fygo-evasion', 'w')\nexcept OSError as e:\n    print('usr ro', type(e).__name__)\n")
        rc, out = self.sys.guardian.run_python(code, timeout=20)
        self.assertEqual(rc, 0, out)
        self.assertIn("depot False", out)
        self.assertIn("home False", out)
        self.assertIn("usr ro", out)
        self.assertTrue((self.sys.guardian.ws / "ok.txt").exists())

    def test_agent_tool_goes_through_bwrap(self):
        out = self.sys.guardian.call("developer", "py_run", {"code": "import os\nprint(os.getcwd())"})
        self.assertIn("/work", out)


if __name__ == "__main__":
    unittest.main()
