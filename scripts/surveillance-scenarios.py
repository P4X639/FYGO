#!/usr/bin/env python3
"""Scénarios réels et isolés du collecteur de surveillance (V0.18) : de vrais serveurs HTTP jetables sur la boucle locale
(ports 18101 à 18103), le vrai collecteur, les vraies lectures de la machine — mais AUCUN service de production touché :
les services surveillés ici sont ces serveurs jetables (réglage `services_seuls`), systemd et journald ne sont pas lus
(`systemd = false`), et la base est un fichier temporaire.

Scénarios : nominal → service lent (3 s) → API en erreur 503 → service arrêté (port fermé) → retour à la normale (incident
résolu après 2 passages). Usage : python3 scripts/surveillance-scenarios.py [--json]
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fygo.config import Config                                    # noqa: E402
from fygo.surveillance.collector import Collector                # noqa: E402
from fygo.surveillance.store import SurvDB                       # noqa: E402

MODE = {"a": "ok", "b": "ok", "c": "ok"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        m = MODE[self.server.name]
        if m == "lent":
            time.sleep(3)
        code = 503 if m == "503" else 200
        self.send_response(code)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")


def start(name, port):
    s = ThreadingHTTPServer(("127.0.0.1", port), H)
    s.name = name
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class Cfg:
    def __init__(self, base: Config, extra: dict):
        self.base, self.extra = base, extra
        self.data_dir, self.db_path = base.data_dir, base.db_path

    def get(self, k, d=None):
        if k == "surveillance":
            return self.extra
        return self.base.get(k, d)

    def endpoint(self, n):
        return self.base.endpoint(n)


def main():
    tmp = tempfile.TemporaryDirectory()
    srv = {n: start(n, p) for n, p in (("a", 18101), ("b", 18102), ("c", 18103))}
    extra = {"services_seuls": True, "systemd": False, "services": {f"essai-{n}": f"http://127.0.0.1:{s.server_address[1]}/" for n, s in srv.items()}}
    db = SurvDB(Path(tmp.name) / "surveillance.db")
    col = Collector(Cfg(Config(), extra), db)
    out = []

    def step(label, n=1):
        for _ in range(n):
            r = col.run()
        inc = db.rows("SELECT controle, niveau, etat, titre FROM incidents ORDER BY id")
        ctl = {c["controle"]: c["etat"] for c in db.rows("SELECT controle, etat FROM controles WHERE controle LIKE 'service:essai-%:api'")}
        out.append({"scenario": label, "controles": ctl, "incidents": inc, "duree_s": r["duree_s"], "cpu_s": r["cpu_s"]})

    step("nominal", 2)
    MODE["a"] = "lent"
    step("essai-a lent (3 s), 2 passages", 2)
    MODE["b"] = "503"
    step("essai-b répond 503")
    srv["c"].shutdown()
    srv["c"].server_close()
    step("essai-c arrêté (port fermé)")
    MODE.update(a="ok", b="ok")
    srv["c"] = start("c", 18103)
    MODE["c"] = "ok"
    step("retour à la normale, 1 passage")
    step("retour à la normale, 2e passage")
    checks = {
        "lent → avertissement après 2 passages": any(i["controle"] == "service:essai-a:api" and i["niveau"] == "avertissement" for i in out[1]["incidents"]),
        "503 → critique immédiat": out[2]["controles"].get("service:essai-b:api") == "critique" and any(i["controle"] == "service:essai-b:api" for i in out[2]["incidents"]),
        "arrêté → critique immédiat": out[3]["controles"].get("service:essai-c:api") == "critique",
        "encore ouverts après 1 passage normal": all(i["etat"] == "ouvert" for i in out[4]["incidents"]),
        "résolus après 2 passages normaux": out[5]["incidents"] and all(i["etat"] == "résolu" for i in out[5]["incidents"]),
        "un incident par contrôle (anti-doublon)": len(out[5]["incidents"]) == len({i["controle"] for i in out[5]["incidents"]}) == 3,
    }
    for s in srv.values():
        s.shutdown()
    if "--json" in sys.argv:
        print(json.dumps({"etapes": out, "verifications": checks}, ensure_ascii=False, indent=1, default=str))
    for k, v in checks.items():
        print(("OK " if v else "KO ") + k)
    tmp.cleanup()
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
