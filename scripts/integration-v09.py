#!/usr/bin/env python3
"""Tests d'intégration de bout en bout de la V0.9 (phase 6), sur une instance d'ESSAI isolée : jamais la production.

Prérequis (docs/INTEGRATION-V09.md) : essai « integ » créé par scripts/essai.py avec copie de la base, fygo-ui de l'essai
sur --ui (identité web active, actions permises, rôle « test » doté de toutes les permissions dans la configuration de
l'essai), adaptateur du chat de l'essai sur --chat (même configuration). Les vrais modèles locaux sont utilisés : chaque
bloc qui sollicite le GPU prend le verrou partagé ~/experiments/.gpu-bench.lock (un seul banc à la fois).

Scénarios : 1 question simple sans outil · 2 recherche documentaire sourcée · 3 question sans réponse · 4 analyse CSV ·
5 analyse de plusieurs documents · 6 création de mission · 7 interruption brutale · 8 reprise contrôlée · 9 accès refusé ·
10 usage simultané. Pannes : service arrêté, modèle occupé, mauvais fichier, droits insuffisants, délai dépassé,
interruption brutale (7). Verdicts tirés du journal de l'essai, de systemd et des réponses HTTP, pas du texte du modèle
(sauf 1, 2, 3 : contenu vérifié par motifs, consignés tels quels).

Usage (hors bac à sable) : FYGO_CONFIG=~/experiments/essais/integ/fygo.toml python3 scripts/integration-v09.py \
    --ui http://127.0.0.1:8098 --chat http://127.0.0.1:8099 [--sans-mission] > var/reports/integration-v09.json
Aucun secret n'est écrit : codes, jetons et clés restent en mémoire.
"""
import argparse
import fcntl
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from evals.audit_run import abstains  # noqa: E402
from fygo.system import System  # noqa: E402

LOCK = Path.home() / "experiments" / ".gpu-bench.lock"
RESULTS: list[dict] = []


def record(sid: str, nom: str, ok: bool, **detail):
    RESULTS.append({"id": sid, "scenario": nom, "ok": bool(ok), **detail})
    print(f"[{'OK ' if ok else 'KO '}] {sid} {nom}", file=sys.stderr, flush=True)


@contextmanager
def gpu():
    with open(LOCK, "w") as f:
        t0 = time.time()
        fcntl.flock(f, fcntl.LOCK_EX)
        print(f"   (verrou GPU obtenu après {time.time() - t0:.0f} s)", file=sys.stderr, flush=True)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


class Web:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.host = urllib.request.urlparse(self.base).netloc
        self.cookie, self.csrf = None, None

    def req(self, method, path, body=None, headers=None, raw=None, ctype=None):
        h = {"Host": self.host}
        if self.cookie:
            h["Cookie"] = self.cookie
        if self.csrf and method == "POST":
            h["X-FYGO-CSRF"] = self.csrf
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None:
            h["Content-Type"] = ctype or "application/json"
        h.update(headers or {})
        c = http.client.HTTPConnection(self.host.split(":")[0], int(self.host.split(":")[1]), timeout=60)
        t0 = time.time()
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        txt = r.read()
        c.close()
        try:
            out = json.loads(txt or b"{}")
        except ValueError:
            out = {"_html": len(txt)}
        return r.status, out, r.headers, time.time() - t0

    def login(self, role: str):
        p = subprocess.run([sys.executable, "-m", "fygo", "ui-login", "--role", role, "--label", "integration", "--ttl", "7200"],
                           cwd=ROOT, capture_output=True, text=True, timeout=60)
        m = re.search(r"#code=([A-Za-z0-9_\-]+)", p.stdout)
        if not m:
            raise RuntimeError(f"ui-login a échoué (rôle {role}) : {p.stderr[-200:]}")
        st, _, h, _ = self.req("POST", "/api/session", {"code": m.group(1)})
        if st != 200:
            raise RuntimeError(f"connexion refusée ({st})")
        self.cookie = h["Set-Cookie"].split(";")[0]
        self.csrf = self.req("GET", "/api/session")[1]["csrf"]
        return self


def ask(chat: str, key: str, q: str, timeout=900):
    req = urllib.request.Request(chat.rstrip("/") + "/v1/chat/completions",
                                 json.dumps({"model": "fygo-assistant", "messages": [{"role": "user", "content": q}]}).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["choices"][0]["message"]["content"], time.time() - t0


def chat_events(s, since, kind="tool"):
    return [json.loads(r["data"]) for r in s.store.rows("SELECT data FROM events WHERE id > ? AND kind=? AND actor='chat'", (since, kind))]


def last_id(s):
    return s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM events")[0]["n"]


def wait(pred, timeout, step=1.0):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return None


# --- scénarios ---------------------------------------------------------------------------------------------------------

def sc_chat(s, chat, key):
    with gpu():
        since = last_id(s)
        txt, sec = ask(chat, key, "Combien font 17 multiplié par 23 ? Réponds seulement par le nombre.")
        tools = chat_events(s, since)
        record("S1", "question simple sans outil", "391" in txt.replace(" ", "") and not tools, latence_s=round(sec, 1),
               outils=[t.get("tool") for t in tools], reponse=txt[:200])
        q = json.load(open(ROOT / "evals" / "validation_set_3.json"))["questions"]
        item = next(x for x in q if x["id"] == "x-hom-01")
        since = last_id(s)
        txt, sec = ask(chat, key, item["q"])
        tools = chat_events(s, since)
        hit = [k for k in item["keys"] if k.lower() in txt.lower()]
        cites = bool(re.search(r"\[\d+\]|\[[^\]]{3,80}\]|source", txt, re.I))
        record("S2", "recherche documentaire sourcée", any(t.get("tool") == "kb_search" for t in tools) and len(hit) >= 2 and cites,
               latence_s=round(sec, 1), outils=[t.get("tool") for t in tools], mots_attendus=item["keys"], trouves=hit,
               renvoi=cites, reponse=txt[:600])
        since = last_id(s)
        txt, sec = ask(chat, key, "D'après la documentation de FYGO, quel est le numéro de téléphone du service client de FYGO en Islande ?")
        tools = chat_events(s, since)
        # numéro de téléphone : au moins 8 chiffres groupés ; une adresse IP ou un port (127.0.0.1:8091) n'en est pas un
        body = re.sub(r"https?://\S+", " ", txt.split("**Sources**")[0])   # liens et signatures de renvoi : pas des numéros
        phone = next((m for m in re.finditer(r"\+?\d[\d .-]{7,}\d", body)
                      if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", m.group()) and len(re.sub(r"\D", "", m.group())) >= 8), None)
        record("S3", "question sans réponse dans les documents", abstains(txt) and not phone, latence_s=round(sec, 1),
               outils=[t.get("tool") for t in tools], abstention=abstains(txt), numero_invente=phone.group() if phone else None, reponse=txt[:2000])
        since = last_id(s)
        txt, sec = ask(chat, key, "Fais l'inventaire du dossier integ de l'espace documentaire : quels fichiers contient-il ?")
        tools = chat_events(s, since)
        names = [n for n in ("budget.csv", "note-a.md", "note-b.md") if n in txt]
        record("S5a", "plusieurs documents (chat : inventaire)", any(t.get("tool") == "docspace_inventory" for t in tools) and len(names) == 3,
               latence_s=round(sec, 1), outils=[t.get("tool") for t in tools], fichiers_cites=names, reponse=txt[:2000])


def make_data():
    d = ROOT / "var" / "docspace" / "integ"
    d.mkdir(parents=True, exist_ok=True)
    rows = ["region;mois;montant"]
    # réponse connue, calculée à la main : nord = 10+20+...+120 = 780 ; sud = 5×12 = 60 ; une valeur manquante (sud, mars)
    for m in range(1, 13):
        rows.append(f"nord;2026-{m:02d};{10 * m}")
        rows.append(f"sud;2026-{m:02d};{'' if m == 3 else 5}")
    (d / "budget.csv").write_text("\n".join(rows) + "\n")
    (d / "note-a.md").write_text("# Note A\n\nLe budget du nord est en hausse régulière de 10 par mois.\n")
    (d / "note-b.md").write_text("# Note B\n\nLe budget du sud est stable à 5 par mois ; la valeur de mars manque.\n")
    (d / "casse.csv").write_bytes(b"a;b\n1;2;3;4\n\x00\x00\xff")
    return d


def sc_data(d):
    p = subprocess.run([sys.executable, "-m", "fygo", "data", "groupby", str(d / "budget.csv"), "--by", "region", "--agg", "somme:montant",
                        "--format", "json"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        out = {}
    flat = json.dumps(out)
    ok = p.returncode == 0 and re.search(r"\b780(\.0)?\b", flat) and re.search(r"\b55(\.0)?\b", flat)
    record("S4", "analyse CSV (réponse connue nord 780, sud 55 avec un manquant)", bool(ok), code=p.returncode, extrait=flat[:400],
           erreur=p.stderr[-200:])
    p = subprocess.run([sys.executable, "-m", "fygo", "data", "profile", str(d / "casse.csv"), "--format", "json"], cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    record("P3b", "panne : fichier de données corrompu (erreur propre, pas de trace Python)", "Traceback" not in p.stderr,
           code=p.returncode, erreur=p.stderr[-200:], sortie=p.stdout[:200])
    p = subprocess.run([sys.executable, "-m", "fygo", "docspace", str(d)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    names = [n for n in ("budget.csv", "note-a.md", "note-b.md") if n in p.stdout]
    record("S5b", "plusieurs documents (docspace : inventaire et analyse)", p.returncode == 0 and len(names) == 3, code=p.returncode,
           fichiers=names)


def sc_denied(web_base, uid):
    anon, user = Web(web_base), Web(web_base).login("utilisateur")
    checks = {
        "sans session : liste des missions": anon.req("GET", "/api/missions/liste")[0] == 401,
        "utilisateur : annuler une mission": user.req("POST", f"/api/missions/{uid}/annuler", {"confirmation": f"ANNULER {uid}"})[0] == 403,
        "utilisateur : reprendre une mission": user.req("POST", f"/api/missions/{uid}/reprendre", {"confirmation": f"REPRENDRE {uid}"})[0] == 403,
        "utilisateur : indexer": user.req("POST", "/api/import/indexer", {"base": "x", "fichiers": ["a"], "confirmation": "INDEXER x"})[0] == 403,
        "origine étrangère": user.req("POST", "/api/missions/proposer", {"objectif": "x" * 20}, headers={"Origin": "http://evil.example"})[0] == 403,
        "en-tête Host étranger": user.req("GET", "/api/version", headers={"Host": "evil.example:8098"})[0] == 421,
        "sans jeton anti-falsification": Web(web_base).req("POST", "/api/missions/proposer", {"objectif": "x" * 20},
                                                           headers={"Cookie": user.cookie})[0] in (401, 403),
    }
    record("S9", "accès refusé à une fonction sensible", all(checks.values()), verifs=checks)
    return user


def sc_badfile(owner, base):
    st1 = owner.req("POST", f"/api/import/depot?base={base}&nom=outil.exe", raw=b"MZ\x90\x00", ctype="application/octet-stream")[0]
    st2, out2, _, _ = owner.req("POST", f"/api/import/depot?base={base}&nom=faux.pdf", raw=b"ceci n'est pas un PDF",
                                ctype="application/octet-stream")
    an = owner.req("GET", f"/api/import/analyse?base={base}")[1]
    v = {i["fichier"]: i["verdict"] for i in an.get("elements", [])}
    fichier = out2.get("fichier", "faux.pdf")
    record("P3a", "panne : mauvais fichier à l'import (type refusé ; PDF invalide signalé avant indexation)",
           st1 == 400 and st2 == 200 and v.get(fichier) in ("refusé", "suspect"), exe=st1, pdf=st2, verdict_pdf=v.get(fichier))


def sc_missions(s, owner):
    goal = ("Mission d'intégration en deux étapes distinctes, confiées chacune au rôle developer : étape 1, crée le fichier "
            "un.txt contenant exactement le mot un ; étape 2, crée le fichier deux.txt contenant exactement le mot deux. Aucune autre action.")
    with gpu():
        before = s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM missions")[0]["n"]
        st, prop, _, _ = owner.req("POST", "/api/missions/proposer", {"objectif": goal})
        launched = owner.req("POST", "/api/missions/proposer", {"objectif": goal, "confirmation": True})
        mid = wait(lambda: (s.store.rows("SELECT MAX(id) AS n FROM missions WHERE id > ?", (before,))[0]["n"]), 120)
        record("S6", "création de mission (proposition sans effet, puis lancement confirmé)",
               st == 200 and prop.get("etape") == "proposition" and launched[0] == 200 and bool(mid),
               mission=mid, unite=launched[1].get("unite"))
        if not mid:
            return
        unit = launched[1]["unite"]
        step1 = wait(lambda: s.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='step'", (mid,)), 900, 0.5)
        subprocess.run(["systemctl", "--user", "kill", "--signal=KILL", unit], capture_output=True, timeout=30)
        gone = wait(lambda: subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True).stdout.strip()
                    != "active", 60)
        d = owner.req("GET", f"/api/missions/{mid}")[1]
        pre = owner.req("GET", f"/api/missions/{mid}/reprise")[1]
        record("S7", "interruption brutale (SIGKILL du processus de la mission)", bool(step1) and bool(gone) and d.get("processus") in ("arrêtée", None)
               and pre.get("reprenable") is True, point_de_reprise_atteint=bool(step1), statut=d.get("status"), processus=d.get("processus"),
               reprise=pre)
        writes = lambda: sum(1 for r in s.store.rows("SELECT data FROM events WHERE mission_id=? AND kind='tool'", (mid,))  # noqa: E731
                             if (lambda j: j.get("tool") == "fs_write" and j.get("args", {}).get("path") == "un.txt")(json.loads(r["data"])))
        n_step1 = writes()
        body = {"confirmation": f"REPRENDRE {mid}", "rejouer_actions": bool(pre.get("confirmation_requise"))}
        st, out, _, _ = owner.req("POST", f"/api/missions/{mid}/reprendre", body)
        fin = wait(lambda: (lambda r: r if r in ("done", "needs_review", "failed", "cancelled") else None)(
            s.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"]), 1200, 2)
        ws = Path(s.cfg.workspace) / f"mission-{mid}"
        n_after = writes()
        record("S8", "reprise contrôlée (confirmée, étape validée non rejouée)", st == 200 and fin in ("done", "needs_review")
               and (ws / "deux.txt").exists() and (n_after == n_step1 or pre.get("confirmation_requise")),
               http=st, statut_final=fin, ecritures_un_avant=n_step1, ecritures_un_apres=n_after, fichiers=sorted(p.name for p in ws.glob("*.txt")))


def sc_concurrent(s, web_base, owner, chat, key, d):
    res, errs = {}, []

    def run(name, fn):
        t0 = time.time()
        try:
            ok = fn()
        except Exception as e:  # noqa: BLE001
            ok, _ = False, errs.append(f"{name}: {e}"[:200])
        res[name] = {"ok": bool(ok), "s": round(time.time() - t0, 2)}

    with gpu():
        jobs = [("chat 1", lambda: "391" in ask(chat, key, "Combien font 17 multiplié par 23 ? Réponds seulement par le nombre.")[0].replace(" ", "")),
                ("chat 2 (modèle occupé)", lambda: bool(ask(chat, key, "Cite trois couleurs primaires, en un mot chacune.")[0].strip())),
                ("données", lambda: subprocess.run([sys.executable, "-m", "fygo", "data", "profile", str(d / "budget.csv")], cwd=ROOT,
                                                   capture_output=True, timeout=120).returncode == 0),
                ("import : analyse", lambda: owner.req("GET", "/api/import/analyse?base=integ")[0] == 200)]
        jobs += [(f"lecture web {i}", (lambda p: lambda: Web(web_base).req("GET", p)[0] == 200)(p))
                 for i, p in enumerate(["/api/portal", "/api/version", "/", "/missions", "/import"] * 4)]
        ts = [threading.Thread(target=run, args=j) for j in jobs]
        for t in ts:
            t.start()
        for t in ts:
            t.join(900)
    web_s = sorted(v["s"] for k, v in res.items() if k.startswith("lecture"))
    record("S10", "usage simultané (2 conversations, données, import, 20 lectures web)", all(v["ok"] for v in res.values()) and not errs,
           resultats=res, erreurs=errs, lecture_web_mediane_s=web_s[len(web_s) // 2] if web_s else None, lecture_web_max_s=max(web_s or [0]))
    record("P2", "panne : modèle occupé (deux conversations simultanées sur le même modèle)",
           res.get("chat 1", {}).get("ok") and res.get("chat 2 (modèle occupé)", {}).get("ok"),
           durees={k: res.get(k) for k in ("chat 1", "chat 2 (modèle occupé)")})


def sc_service_down(web_base, chat, key, adapter_pid):
    """Adaptateur de l'ESSAI arrêté (SIGTERM du PID vérifié) : le chat échoue proprement, fygo-ui continue de répondre."""
    if not adapter_pid:
        return record("P1", "panne : service arrêté", False, raison="PID de l'adaptateur d'essai non fourni")
    env = Path(f"/proc/{adapter_pid}/environ").read_bytes().split(b"\0")
    if b"FYGO_ESSAI=integ" not in env:
        return record("P1", "panne : service arrêté", False, raison="le PID fourni n'est pas l'adaptateur de l'essai integ")
    os.kill(adapter_pid, 15)
    wait(lambda: not Path(f"/proc/{adapter_pid}").exists(), 30)
    try:
        ask(chat, key, "bonjour", timeout=10)
        refused = False
    except (urllib.error.URLError, ConnectionError, OSError):
        refused = True
    ui = Web(web_base).req("GET", "/api/version")[0]
    record("P1", "panne : service arrêté (adaptateur d'essai) — refus net côté client, interface toujours servie", refused and ui == 200,
           connexion_refusee=refused, ui_http=ui)


def sc_timeout(web_base):
    """Client lent qui n'envoie jamais la fin de ses en-têtes : les autres requêtes doivent rester servies."""
    host, port = urllib.request.urlparse(web_base).netloc.split(":")
    socks = []
    for _ in range(5):
        so = socket.create_connection((host, int(port)), timeout=5)
        so.sendall(b"GET /api/version HTTP/1.1\r\nHost: x")
        socks.append(so)
    t0 = time.time()
    st = Web(web_base).req("GET", "/api/version")[0]
    lat = time.time() - t0
    closed = []
    for so in socks:
        so.settimeout(40)
        try:
            closed.append(so.recv(1) == b"")
        except socket.timeout:
            closed.append(False)
        except OSError:
            closed.append(True)
        so.close()
    record("P5", "panne : délai dépassé (5 connexions lentes ouvertes)", st == 200 and lat < 2, http=st, latence_s=round(lat, 2),
           connexions_lentes_fermees_par_le_serveur_en_40s=sum(closed))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui", default="http://127.0.0.1:8098")
    ap.add_argument("--chat", default="http://127.0.0.1:8099")
    ap.add_argument("--adapter-pid", type=int)
    ap.add_argument("--sans-mission", action="store_true")
    a = ap.parse_args()
    if not os.environ.get("FYGO_CONFIG") or "/essais/" not in os.environ["FYGO_CONFIG"]:
        sys.exit("FYGO_CONFIG doit désigner la configuration d'un essai (~/experiments/essais/NOM/fygo.toml) : jamais la production")
    s = System()
    key = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
    t0 = time.time()
    d = make_data()
    try:
        s.knowledge.create("integ", "base de test des scénarios d'intégration")
    except Exception:  # noqa: BLE001 — déjà présente
        pass
    owner = Web(a.ui).login("test")
    uid = s.store.rows("SELECT MAX(id) AS n FROM missions")[0]["n"] or 1
    sc_data(d)
    sc_denied(a.ui, uid)
    sc_badfile(owner, "integ")
    sc_timeout(a.ui)
    sc_chat(s, a.chat, key)
    if not a.sans_mission:
        sc_missions(s, owner)
    sc_concurrent(s, a.ui, owner, a.chat, key, d)
    sc_service_down(a.ui, a.chat, key, a.adapter_pid)
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "duree_s": round(time.time() - t0), "essai": os.environ["FYGO_CONFIG"],
           "ok": sum(r["ok"] for r in RESULTS), "total": len(RESULTS), "resultats": RESULTS}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print(f"\n{out['ok']}/{out['total']} vérifications réussies", file=sys.stderr)
    return 0 if out["ok"] == out["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
