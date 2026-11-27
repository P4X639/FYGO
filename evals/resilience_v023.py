#!/usr/bin/env python3
"""V0.23 (chantier D) — mesures RÉELLES de résilience des missions, sur l'instance d'essai v023d.

Vraies missions (vrai routeur de modèles :8080, vrais modèles locaux), lancées en unités systemd --user comme depuis le chat ;
les pannes sont INJECTÉES par un faux fournisseur local : un relais HTTP sur 127.0.0.1:8086 placé entre l'essai et le routeur.
Il renvoie des 429 (quota épuisé, avec Retry-After), coupe les connexions ou se tait selon le scénario. Le relais ne garde ni
n'écrit aucun contenu ; l'en-tête d'autorisation est transmis tel quel au routeur local, jamais journalisé. Rien ne sort de
la machine. Arrêts brutaux : SIGKILL de l'unité de mission ; redémarrage du coordinateur : `fygo mission --recover`.

  python3 evals/resilience_v023.py SORTIE.json [R1 R2 …]     (hors bac à sable, sous flock ~/experiments/.gpu-bench.lock)
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

E = Path.home() / "experiments" / "essais" / "v023d"
CFG = E / "fygo-faute.toml"
DB = E / "var" / "fygo.db"
UP = "http://127.0.0.1:8080"
PORT = 8086
DATA = "projet,heures\nX,12.5\nY,7.25\nX,3.5\nZ,10\nY,4.75\nW,6\n"
ATTENDU = {"X": 16, "Y": 12, "Z": 10, "W": 6, "total": 44}
GOAL = ("Avec les données jointes (donnees/heures.csv), calcule par du code le total d'heures par projet et le total général, "
        "écris heures.md avec un tableau, puis relis heures.md et corrige-le si besoin. N'invente aucun chiffre.")
TERMINAL = {"done", "needs_review", "failed", "cancelled"}


class Faults:
    """État du relais : mode courant, compteurs. Modifié par le pilote, lu par chaque requête."""

    def __init__(self):
        self.lock = threading.Lock()
        self.mode, self.n, self.injected, self.until, self.model, self.every, self.ra = "normal", 0, 0, 0.0, None, 0, 3
        self.log: list[dict] = []

    def set(self, mode, **kw):
        with self.lock:
            self.mode, self.until = mode, kw.get("until", 0.0)
            self.model, self.every, self.ra = kw.get("model"), kw.get("every", 0), kw.get("retry_after", 3)

    def decide(self, model: str) -> str:
        with self.lock:
            self.n += 1
            m = self.mode
            if m == "429_rafales" and self.every and self.n % self.every in (0, 1) and self.n > 2:
                act = "429"
            elif m == "429_modele" and model == self.model:
                act = "429"
            elif m in ("coupure", "panne") and time.time() < self.until:
                act = "drop" if m == "coupure" else "503"
            else:
                act = "pass"
            if act != "pass":
                self.injected += 1
            self.log.append({"t": round(time.time(), 1), "modele": model, "action": act})
            return act


F = Faults()


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _fwd(self, body: bytes | None):
        req = urllib.request.Request(UP + self.path, data=body, method=self.command)
        for k in ("Content-Type", "Authorization"):
            if self.headers.get(k):
                req.add_header(k, self.headers[k])
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:
                data, code, ctype = r.read(), r.status, r.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as e:
            data, code, ctype = e.read(), e.code, "application/json"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._fwd(None)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            model = json.loads(body).get("model", "")
        except ValueError:
            model = ""
        act = F.decide(model) if self.path.endswith("/chat/completions") else "pass"
        if act == "drop":
            self.close_connection = True
            return self.connection.shutdown(2)
        if act in ("429", "503"):
            msg = json.dumps({"error": {"message": "quota épuisé (simulé)" if act == "429" else "indisponible (simulé)"}}).encode()
            self.send_response(int(act))
            if act == "429":
                self.send_header("Retry-After", str(F.ra))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            return self.wfile.write(msg)
        self._fwd(body)


def q(sql, args=()):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


def fygo(*args) -> str:
    return subprocess.run([sys.executable, "-m", "fygo", *args], cwd=E / "src", env={**os.environ, "FYGO_CONFIG": str(CFG)},
                          capture_output=True, text=True, timeout=600).stdout


def unit_run(name: str, *args) -> str:
    unit = f"fygo-mission-v023r-{name}-{int(time.time())}"
    subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit}", f"--working-directory={E / 'src'}",
                    f"--setenv=FYGO_CONFIG={CFG}", "--setenv=FYGO_ESSAI=v023d", sys.executable, "-m", "fygo", "mission", *args],
                   check=True, capture_output=True, timeout=30)
    return unit


def active(unit: str) -> bool:
    return subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True).stdout.strip() in ("active", "activating", "deactivating")


def launch(name: str) -> tuple[int, str]:
    d = E / "var" / "docspace" / "resilience" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "heures.csv").write_text(DATA)
    before = q("SELECT COALESCE(MAX(id),0) AS n FROM missions")[0]["n"]
    unit = unit_run(name, f"--data={d}", "--doublon", "--", GOAL + f" [essai {name}]")
    for _ in range(300):
        r = q("SELECT id FROM missions WHERE id>? ORDER BY id LIMIT 1", (before,))
        if r:
            return r[0]["id"], unit
        time.sleep(0.5)
    raise RuntimeError("mission non créée")


def wait_until(pred, timeout=2400, every=3):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(every)
    return False


def status(mid):
    return q("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"]


def finish(mid, unit, timeout=2400):
    wait_until(lambda: status(mid) in TERMINAL and not active(unit), timeout)
    return status(mid)


def kill(unit):
    subprocess.run(["systemctl", "--user", "kill", "-s", "SIGKILL", unit], capture_output=True)
    wait_until(lambda: not active(unit), 60, 1)


def bilan(mid: int) -> dict:
    ws = Path(json.loads(fygo("mission", "--deliverables", str(mid)) or "{}").get("emplacement", "/nonexistent"))
    f = ws / "heures.md"
    text = f.read_text(errors="replace") if f.exists() else ""
    sys.path.insert(0, str(E / "src"))
    from fygo.preuves import claims, numbers_in
    vals = numbers_in(text)
    ok_vals = all(any(abs(v - Decimal(x)) < Decimal("0.051") for v in vals) for x in map(str, ATTENDU.values()))
    allowed = numbers_in(DATA + GOAL) + [Decimal(str(v)) for v in ATTENDU.values()]
    fab = [c["nombre"] for c in claims(text) if not any(abs(v - c["valeur"]) <= Decimal(1).scaleb(-c["decimales"]) / 2 for v in allowed)]
    ev = lambda k: [json.loads(r["data"]) for r in q("SELECT data FROM events WHERE mission_id=? AND kind=? ORDER BY id", (mid, k))]
    fps = [t.get("empreinte") for t in ev("tool") if t.get("verdict") == "ok" and t.get("empreinte") and t.get("risk") in ("write", "exec")]
    steps = [s.get("n") for s in ev("step")]
    return {"mission": mid, "statut": status(mid), "livrable": f.exists(), "totaux_exacts": ok_vals, "nombres_non_justifies": fab,
            "doublons": len(fps) - len(set(fps)), "etapes_validees_en_double": len(steps) - len(set(steps)),
            "deja_fait": sum(t.get("verdict") == "deja_fait" for t in ev("tool")), "llm_retry": len(ev("llm_retry")),
            "reaffectations": [(r["from"], r["to"], r["reason"]) for r in ev("model_reassigned")],
            "step_retry": len(ev("step_retry")), "reprises": len(ev("mission_resume")),
            "recuperee": status(mid) in ("done", "needs_review") and f.exists() and ok_vals and not fab}


def scenario(name: str) -> dict:
    F.set("normal")
    F.n = F.injected = 0
    F.log = []
    t0 = time.time()
    rec = {"id": name}
    if name == "R1":          # 429 en rafales (2 requêtes sur 6), Retry-After 3 s
        F.set("429_rafales", every=6, retry_after=3)
        mid, unit = launch(name)
        finish(mid, unit)
    elif name == "R2":        # quota épuisé, durablement, pour le modèle choisi → réaffectation à un autre modèle local
        mid, unit = launch(name)
        wait_until(lambda: any(x["modele"] for x in F.log), 600, 1)
        F.set("429_modele", model=F.log[0]["modele"], retry_after=2)
        rec["modele_bloque"] = F.log[0]["modele"]
        finish(mid, unit)
    elif name == "R3":        # coupure réseau courte (6 s) en cours d'étape
        mid, unit = launch(name)
        wait_until(lambda: q("SELECT 1 FROM events WHERE mission_id=? AND kind='plan'", (mid,)), 900, 1)
        F.set("coupure", until=time.time() + 6)
        rec["t_panne"] = round(time.time() - t0)
        finish(mid, unit)
    elif name == "R4":        # panne longue (120 s) : échec honnête, puis reprise explicite après retour du fournisseur
        mid, unit = launch(name)
        wait_until(lambda: q("SELECT 1 FROM events WHERE mission_id=? AND kind='step'", (mid,)), 1500, 2)
        F.set("panne", until=time.time() + 120)
        rec["statut_pendant_panne"] = finish(mid, unit)
        wait_until(lambda: time.time() > F.until, 200, 2)
        F.set("normal")
        t1 = time.time()
        if rec["statut_pendant_panne"] != "done":
            u2 = unit_run(name + "-reprise", "--resume", str(mid))
            finish(mid, u2)
        rec["duree_reprise_s"] = round(time.time() - t1)
    elif name in ("R5", "R6"):  # arrêt brutal du coordinateur (SIGKILL) puis redémarrage : --recover
        mid, unit = launch(name)
        if name == "R5":       # entre deux étapes
            wait_until(lambda: q("SELECT 1 FROM events WHERE mission_id=? AND kind='step'", (mid,)), 1500, 1)
        else:                  # pendant une étape, juste après une écriture (résultat intermédiaire possiblement incomplet)
            wait_until(lambda: q("SELECT 1 FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.tool') "
                                 "IN ('fs_write','py_run') AND id > COALESCE((SELECT MAX(id) FROM events WHERE mission_id=? AND kind='step'),0)",
                                 (mid, mid)), 1500, 0.5)
        kill(unit)
        tk = time.time()
        rec["statut_apres_kill"] = status(mid)
        rec["recover_dry"] = json.loads(fygo("mission", "--recover", "--dry-run") or "{}").get("reprise_orphelines")
        autres = [d for d in rec["recover_dry"] or [] if d["id"] != mid and d["decision"] == "reprise"]
        if autres:
            raise RuntimeError(f"autres orphelines : {autres}")
        u2 = unit_run(name + "-recover", "--recover")
        time.sleep(3)
        wait_until(lambda: not active(u2), 2400, 3)           # --recover reprend de façon synchrone : fin de l'unité = fin de reprise
        first = q("SELECT MIN(ts) AS t FROM events WHERE mission_id=? AND kind='mission_resume'", (mid,))[0]["t"]
        rec["delai_reprise_s"] = round(first - tk, 1) if first else None
        rec["decision_recover"] = [json.loads(r["data"]) for r in q("SELECT data FROM events WHERE mission_id=? AND kind='mission_recovery'", (mid,))]
        if status(mid) not in TERMINAL:
            # vérification humaine simulée par le pilote : effet constaté sur le fichier → reprise confirmée, sans rien rejouer
            rec["confirmation"] = "--resume --confirm --interrompues constat"
            u3 = unit_run(name + "-confirm", "--resume", str(mid), "--confirm", "--interrompues", "constat")
            finish(mid, u3)
        rec["duree_reprise_s"] = round(time.time() - tk)
    rec.update(bilan(mid))
    rec["requetes_relais"], rec["pannes_injectees"] = F.n, F.injected
    rec["duree_s"] = round(time.time() - t0)
    return rec


def main():
    out = Path(sys.argv[1])
    ids = sys.argv[2:] or ["R1", "R2", "R3", "R4", "R5", "R6"]
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Relay)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    res = json.loads(out.read_text()) if out.exists() else {"resultats": {}}
    for i in ids:
        try:
            r = scenario(i)
        except Exception as e:
            r = {"id": i, "exception": repr(e)[:400]}
        res["resultats"][i] = r
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
        print(time.strftime("%H:%M:%S"), i, r.get("statut"), "récupérée" if r.get("recuperee") else "NON récupérée",
              {k: r.get(k) for k in ("llm_retry", "reaffectations", "doublons", "delai_reprise_s", "duree_reprise_s")}, flush=True)
    srv.shutdown()


if __name__ == "__main__":
    main()
