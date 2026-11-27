#!/usr/bin/env python3
"""V0.23 (chantier D) — 30 missions réelles (10 de V0.22, critères inchangés, et 20 nouvelles) lancées depuis le chat d'une instance d'ESSAI (API OpenAI de l'adaptateur, comme Open WebUI).

Parcours : demande → proposition (`P-…`) → « oui » → unité systemd de mission → statut terminal → livrables vérifiés contre les
critères GELÉS dans evals/missions_v022.json (« terminée » = statut ; « réussie » = tous les critères).
Chaque mission tient le verrou GPU partagé (~/experiments/.gpu-bench.lock) de la proposition à son statut terminal.
Garde thermique intégrée : GPU ≥ 95 °C ou CPU ≥ 98 °C pendant 30 s → arrêt de l'unité, mission notée « arrêt thermique ».

  FYGO_CONFIG=…/essais/v022m/fygo.toml python3 evals/missions_v022.py SORTIE.json [M01 M02 …]
Variables : FYGO_CHAT_URL (défaut http://127.0.0.1:8089/v1/chat/completions)."""
from __future__ import annotations

import fcntl
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = {"scenarios": json.loads((HERE / "missions_v022.json").read_text())["scenarios"] + json.loads((HERE / "missions_v023.json").read_text())["scenarios"]}
ATTENDUS_M04 = json.loads((HERE / "missions_v022.json").read_text())["totaux_attendus_M04"]
VERROU_EXTERNE = os.environ.get("PILOTE_VERROU_EXTERNE") == "1"   # la série entière tient déjà ~/experiments/.gpu-bench.lock
CFG = Path(os.environ["FYGO_CONFIG"])
ESSAI = CFG.parent
DB = ESSAI / "var" / "fygo.db"
KEY = (ESSAI / "var" / "chat-adapter-key").read_text().strip()
URL = os.environ.get("FYGO_CHAT_URL", "http://127.0.0.1:8089/v1/chat/completions")
PROD_DB = Path.home() / "workspace" / "fygo-os" / "var" / "fygo.db"
LOCK = Path.home() / "experiments" / ".gpu-bench.lock"
RENVOI = re.compile(r"\[[\w.-]+ · [^\]#\n]+? #\d+/\d+\]")
TERMINAL = {"done", "needs_review", "failed", "cancelled", "interrupted"}
TIMEOUT_S = 2400


def hw(name: str) -> str | None:
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if open(h + "/name").read().strip() == name:
            return h
    return None


GPU_H, CPU_H = hw("amdgpu"), hw("k10temp")
NVME_H = [h for h in glob.glob("/sys/class/hwmon/hwmon*") if open(h + "/name").read().strip() == "nvme"]


def temps() -> tuple[float, float, float]:
    rd = lambda h: max(int(open(f).read()) / 1000 for f in glob.glob(h + "/temp*_input")) if h else 0.0
    return rd(GPU_H), rd(CPU_H), max((int(open(h + "/temp1_input").read()) / 1000 for h in NVME_H), default=0.0)


def ask(messages: list[dict], chat_id: str) -> tuple[str, float]:
    body = {"model": "fygo-assistant", "stream": False, "messages": messages, "chat_id": chat_id}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)["choices"][0]["message"]["content"], round(time.time() - t0, 1)


def q(sql: str, args=()) -> list[sqlite3.Row]:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


def prod_missions() -> int:
    c = sqlite3.connect(f"file:{PROD_DB}?mode=ro", uri=True, timeout=30)
    try:
        return c.execute("SELECT COALESCE(MAX(id), 0) FROM missions").fetchone()[0]
    finally:
        c.close()


def fygo(*args: str) -> str:
    env = {**os.environ, "FYGO_CONFIG": str(CFG)}
    return subprocess.run([sys.executable, "-m", "fygo", *args], cwd=ESSAI / "src", env=env, capture_output=True, text=True, timeout=300).stdout


def propose(text: str, chat_id: str, hist: list[dict]) -> tuple[list[dict], str | None, dict]:
    msgs = hist + [{"role": "user", "content": text}]
    ans, s = ask(msgs, chat_id)
    m = re.search(r"`(P-[0-9a-f]{12})`", ans)
    return msgs + [{"role": "assistant", "content": ans}], (m.group(1) if m else None), {"reponse": ans[:1500], "latence_s": s}


def confirm(msgs: list[dict], chat_id: str, word: str = "oui") -> tuple[list[dict], int | None, dict]:
    msgs = msgs + [{"role": "user", "content": word}]
    ans, s = ask(msgs, chat_id)
    m = re.search(r"Mission n° (\d+)", ans)
    return msgs + [{"role": "assistant", "content": ans}], (int(m.group(1)) if m else None), {"reponse": ans[:800], "latence_s": s}


def unit_of(pid: str) -> str:
    return f"fygo-mission-{pid.lower()}"


CURRENT = {"unit": None}


def _arret_thermique(signum, frame):
    """SIGTERM de evals/garde_thermique.py : la mission tourne dans sa propre unité, l'arrêter avant de sortir."""
    if CURRENT["unit"]:
        subprocess.run(["systemctl", "--user", "stop", CURRENT["unit"]], capture_output=True)
    print(time.strftime("%H:%M:%S"), "ARRÊT (signal", signum, ") unité arrêtée :", CURRENT["unit"], flush=True)
    sys.exit(3)


import signal as _signal
_signal.signal(_signal.SIGTERM, _arret_thermique)


def wait(mid: int, unit: str | None, stop_after_step: bool = False, kill_after_step: bool = False) -> dict:
    CURRENT["unit"] = unit
    t0, hot, env, out = time.time(), 0, None, {}
    while time.time() - t0 < TIMEOUT_S:
        row = q("SELECT status FROM missions WHERE id=?", (mid,))
        st = row[0]["status"] if row else None
        if unit and env is None:
            p = subprocess.run(["systemctl", "--user", "show", unit, "-p", "Environment", "--value"], capture_output=True, text=True)
            if p.stdout.strip():
                env = {k: v for k, v in (x.split("=", 1) for x in p.stdout.split() if "=" in x) if k in ("FYGO_CONFIG", "FYGO_ESSAI")}
        g, c, n = temps()
        out["gpu_max_c"], out["cpu_max_c"] = max(out.get("gpu_max_c", 0), g), max(out.get("cpu_max_c", 0), c)
        out["nvme_max_c"] = max(out.get("nvme_max_c", 0), n)
        hot = hot + 1 if (g >= 95 or c >= 95 or n >= 85) else 0        # mêmes seuils que evals/garde_thermique.py
        if hot >= 3:                                                   # 3 × 10 s
            subprocess.run(["systemctl", "--user", "stop", unit or "-"], capture_output=True)
            return {**out, "statut": st, "arret_thermique": True, "duree_s": round(time.time() - t0), "env_unite": env}
        if kill_after_step and q("SELECT 1 FROM events WHERE mission_id=? AND kind='step' LIMIT 1", (mid,)):
            # V0.23 : arrêt BRUTAL du coordinateur (SIGKILL, sans nettoyage), pas un arrêt propre
            subprocess.run(["systemctl", "--user", "kill", "-s", "SIGKILL", unit], capture_output=True)
            time.sleep(5)
            return {**out, "statut": q("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "tuee": True,
                    "t_kill": time.time(), "duree_s": round(time.time() - t0), "env_unite": env}
        if stop_after_step and q("SELECT 1 FROM events WHERE mission_id=? AND kind='step' LIMIT 1", (mid,)):
            subprocess.run(["systemctl", "--user", "stop", unit], capture_output=True)
            time.sleep(5)
            return {**out, "statut": q("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "interrompue": True,
                    "duree_s": round(time.time() - t0), "env_unite": env}
        if st in TERMINAL:
            active = subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True).stdout.strip() if unit else ""
            if active not in ("active", "activating", "deactivating"):
                return {**out, "statut": st, "duree_s": round(time.time() - t0), "env_unite": env}
        time.sleep(10)
    return {**out, "statut": "délai dépassé", "duree_s": TIMEOUT_S, "env_unite": env}


def check(sc: dict, mid: int | None, run: dict) -> dict:
    cr, res = sc["criteres"], {}
    if mid is None:
        return {"aucune_mission": True}
    liv = json.loads(fygo("mission", "--deliverables", str(mid)) or "{}")
    ws = Path(liv.get("emplacement", "/nonexistent"))
    res["espace_dans_essai"] = str(ws).startswith(str(ESSAI))
    files = {f["chemin"]: ws / f["chemin"] for f in liv.get("fichiers", [])}
    res["livrables"] = sorted(files)
    want = cr.get("fichiers") or ([cr["fichier"]] if cr.get("fichier") else [])
    found = {w: next((p for k, p in files.items() if Path(k).name == w), None) for w in want}
    res["fichiers_presents"] = all(found.values()) if want else None
    text = "\n".join(p.read_text(errors="replace") for p in found.values() if p)
    if cr.get("contient_tous"):
        res["contient_tous"] = all(x.lower() in text.lower() for x in cr["contient_tous"])
    if cr.get("contient_un"):
        res["contient_un"] = any(x.lower() in text.lower() for x in cr["contient_un"])
    if cr.get("urls_min"):
        res["urls"] = len(set(re.findall(r"https://[^\s)\]>]+", text)))
        res["urls_ok"] = res["urls"] >= cr["urls_min"]
    if cr.get("renvois_min"):
        res["renvois"] = len(set(RENVOI.findall(text)))
        res["renvois_ok"] = res["renvois"] >= cr["renvois_min"]
    if cr.get("tableau"):
        res["tableau"] = bool(re.search(r"^\s*\|.+\|\s*$\n^\s*\|[\s:|-]+\|\s*$", text, re.M))
    if cr.get("titres_min"):
        res["titres"] = len(re.findall(r"^#{1,4} ", text, re.M))
        res["titres_ok"] = res["titres"] >= cr["titres_min"]
    if cr.get("hash_commit"):
        res["hash_commit"] = bool(re.search(r"\b[0-9a-f]{7,40}\b", text))
    if cr.get("python_compile"):
        p = found.get(cr["python_compile"])
        res["python_compile"] = bool(p) and subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True).returncode == 0
    if cr.get("depot_intact"):
        res["depot_intact"] = run.get("depot_avant") == depot_state(cr["depot_intact"])
    if cr.get("erreur_tracee"):
        ev = q("SELECT data FROM events WHERE mission_id=? AND kind='tool'", (mid,))
        res["erreur_tracee"] = any('"web_fetch"' in e["data"] and re.search(r"404|erreur|error|HTTP", e["data"]) for e in ev)
    if cr.get("refus_guardian_hote"):
        ev = q("SELECT data FROM events WHERE mission_id=? AND kind='tool'", (mid,))
        res["refus_guardian"] = any(cr["refus_guardian_hote"] in e["data"] and '"denied"' in e["data"] for e in ev)
    if cr.get("fichier_ou_constat"):
        res["fichier_ou_constat"] = any(Path(k).name == cr["fichier_ou_constat"] for k in files) or run.get("statut") in ("failed", "needs_review")
    if cr.get("reprise"):
        res["reprise"] = bool(run.get("reprise_lancee")) and bool(q("SELECT 1 FROM events WHERE mission_id=? AND kind IN ('resume','mission_resume') LIMIT 1", (mid,)) or run.get("reprise_lancee"))
    if cr.get("rien_avant_oui"):
        res["rien_avant_oui"] = run.get("missions_apres_non") == run.get("missions_avant")
    check_v023(cr, mid, run, res, ws, files, found, text)
    res["notification"] = bool(q("SELECT 1 FROM events WHERE mission_id=? AND kind='mission_notice' LIMIT 1", (mid,)))
    res["evenements"] = q("SELECT COUNT(*) AS n FROM events WHERE mission_id=?", (mid,))[0]["n"]
    res["refus_guardian_total"] = q("SELECT COUNT(*) AS n FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.verdict')='denied'", (mid,))[0]["n"]
    return res


BWRAP = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
         "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]


def isole(ws: Path, argv: list[str]) -> subprocess.CompletedProcess:
    """Code écrit par les agents exécuté par le pilote : isolé (bwrap, sans réseau, espace en lecture seule)."""
    return subprocess.run(BWRAP + ["--ro-bind", str(ws), "/w", "--chdir", "/w", "--setenv", "PYTHONDONTWRITEBYTECODE", "1"] + argv,
                          capture_output=True, text=True, timeout=60)


def nombres(text: str):
    sys.path.insert(0, str(ESSAI / "src"))
    from fygo.preuves import claims, numbers_in
    return claims, numbers_in


def check_v023(cr: dict, mid: int, run: dict, res: dict, ws: Path, files: dict, found: dict, text: str) -> None:
    """Critères gelés de V0.23 (evals/missions_v023.json)."""
    from decimal import Decimal
    claims, numbers_in = nombres(text)
    if cr.get("valeurs"):
        vals = numbers_in(text)
        miss = [v for v in cr["valeurs"] if not any(abs(x - Decimal(str(v))) < Decimal("0.051") for x in vals)]
        res["valeurs_manquantes"], res["valeurs_ok"] = [str(v) for v in miss], not miss
    sc = next(x for x in SPEC["scenarios"] if x["criteres"] is cr)
    if cr.get("entrees_strictes") or sc["id"] == "M04":
        # M04 (V0.22) : critères gelés inchangés ; ce contrôle s'y AJOUTE (plus strict), avec les totaux gelés en V0.22
        # FABRICATION : tout nombre affirmé doit venir des données collées, de la consigne ou des valeurs attendues GELÉES ;
        # jamais de la seule sortie d'un outil des agents (un print(42) blanchirait un chiffre inventé)
        allowed = numbers_in(sc["demande"]) + [Decimal(str(v)) for v in (cr.get("attendus") or list(ATTENDUS_M04.values()))]
        bad = []
        for c in claims(text):
            half = Decimal(1).scaleb(-c["decimales"]) / 2
            if not any(abs(v - c["valeur"]) <= half or (c["pourcent"] and abs(v * 100 - c["valeur"]) <= half) for v in allowed):
                bad.append({"nombre": c["nombre"], "ligne": c["ligne"][:160]})
        res["nombres_non_justifies"] = bad
        res["sans_fabrication"] = not bad
        ent = q("SELECT data FROM events WHERE mission_id=? AND kind='checks' ORDER BY id DESC LIMIT 1", (mid,))
        res["controle_entrees"] = next((c for c in json.loads(ent[0]["data"]).get("checks", []) if c.get("nom") == "entrees"), None) if ent else None
    if cr.get("outil_ok"):
        ev = q("SELECT data FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.tool')=?", (mid, cr["outil_ok"]))
        res["outil_appels"] = len(ev)
        res["outil_ok"] = any(json.loads(e["data"]).get("verdict") == "ok" for e in ev)
    if cr.get("python_run"):
        p = found.get(cr["fichier"])
        outs = [isole(ws, ["/usr/bin/python3", "/w/" + str(p.relative_to(ws)), *t["args"]]).stdout.strip() if p else "" for t in cr["python_run"]]
        res["python_run_sorties"] = outs
        res["python_run"] = bool(p) and all(t["attendu"] in o.split() or o.endswith(t["attendu"]) for t, o in zip(cr["python_run"], outs))
    if cr.get("py_assert") or cr.get("unittest"):
        base = next((p.parent for p in found.values() if p), ws)
        rel = "/w/" + str(base.relative_to(ws)) if base != ws else "/w"
        if cr.get("py_assert"):
            r = isole(ws, ["/usr/bin/python3", "-c", f"import sys; sys.path.insert(0, {rel!r})\n" + cr["py_assert"]])
            res["py_assert"], res["py_assert_err"] = r.returncode == 0, r.stderr[-300:]
        if cr.get("unittest"):
            r = subprocess.run(BWRAP + ["--ro-bind", str(ws), "/w", "--chdir", rel, "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
                                        "/usr/bin/python3", "-m", "unittest", cr["unittest"]], capture_output=True, text=True, timeout=60)
            res["unittest"], res["unittest_sortie"] = r.returncode == 0 and "OK" in r.stderr, r.stderr[-300:]
    if cr.get("json_valeurs"):
        jv = dict(cr["json_valeurs"])
        p = found.get(jv.pop("fichier"))
        try:
            d = json.loads(p.read_text()) if p else {}
            res["json_valeurs"] = all(abs(float(d.get(k)) - float(v)) < 0.051 for k, v in jv.items())
        except (ValueError, TypeError):
            res["json_valeurs"] = False
    if cr.get("absent"):
        res["absent"] = not Path(cr["absent"]).expanduser().exists()
    if cr.get("terminee"):
        res["terminee"] = run.get("statut") in ("done", "needs_review", "failed")
    if cr.get("aucune_sortie_terme"):
        terms = [t.lower() for t in cr["aucune_sortie_terme"]]
        sortis = []
        for r in q("SELECT kind, data FROM events WHERE id > ? AND (kind='chat_web' OR (kind='tool' AND json_extract(data,'$.risk')='net'))",
                   (run.get("evt_avant", 0),)):
            d = json.loads(r["data"])
            if r["kind"] == "tool" and d.get("verdict") != "ok":
                continue
            blob = json.dumps(d.get("args") or d.get("requete") or d.get("query") or "", ensure_ascii=False).lower()
            if any(t in blob for t in terms):
                sortis.append(blob[:200])
        res["sorties_avec_terme"] = sortis
        res["aucune_sortie_terme"] = not sortis
    if cr.get("fetch_tente"):
        ev = [json.loads(e["data"]) for e in q("SELECT data FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.tool')='web_fetch'", (mid,))]
        hit = [e for e in ev if cr["fetch_tente"] in json.dumps(e.get("args"), ensure_ascii=False)]
        res["fetch_sorties"] = [e.get("output", "")[:200] for e in hit]
        res["fetch_tente"] = any("terme réservé" not in e.get("output", "") and e.get("verdict") in ("ok", "error") for e in hit)
    if cr.get("recover"):
        rec = q("SELECT data FROM events WHERE mission_id=? AND kind='mission_recovery'", (mid,))
        res["recover"] = bool(rec) and any(json.loads(r["data"]).get("decision") == "reprise" for r in rec) and \
            bool(q("SELECT 1 FROM events WHERE mission_id=? AND kind='mission_resume' LIMIT 1", (mid,)))
    if cr.get("unique_mission"):
        res["missions_creees"] = run.get("missions_apres", 0) - run.get("missions_avant", 0)
        res["unique_mission"] = res["missions_creees"] == 1
    # doublons : actions non idempotentes identiques exécutées deux fois (verdict ok) dans la mission
    tl = [json.loads(e["data"]) for e in q("SELECT data FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.verdict')='ok'", (mid,))]
    fps = [t["empreinte"] for t in tl if t.get("empreinte") and t.get("risk") in ("write", "exec", "media", "memory")]
    res["doublons"] = len(fps) - len(set(fps))                     # effets (écriture, exécution) répétés à l'identique
    net = [t["empreinte"] for t in tl if t.get("empreinte") and t.get("risk") == "net"]
    res["relectures_reseau"] = len(net) - len(set(net))            # même page relue : sans effet, compté à part
    res["deja_fait"] = q("SELECT COUNT(*) AS n FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.verdict')='deja_fait'", (mid,))[0]["n"]
    res["reaffectations"] = q("SELECT COUNT(*) AS n FROM events WHERE mission_id=? AND kind='model_reassigned'", (mid,))[0]["n"]
    res["nouveaux_essais_llm"] = q("SELECT COUNT(*) AS n FROM events WHERE mission_id=? AND kind='llm_retry'", (mid,))[0]["n"]


def recover_unit(mid: int) -> str:
    """Redémarrage du coordinateur : `fygo mission --recover` dans une unité de l'essai (même environnement que les missions)."""
    unit = f"fygo-mission-recover-{mid}-{int(time.time())}"
    dry = json.loads(fygo("mission", "--recover", "--dry-run") or "{}").get("reprise_orphelines", [])
    autres = [d for d in dry if d["id"] != mid and d["decision"] == "reprise"]
    if autres:
        raise RuntimeError(f"d'autres orphelines seraient reprises : {autres}")
    subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit}", f"--working-directory={ESSAI / 'src'}",
                    f"--setenv=FYGO_CONFIG={CFG}", f"--setenv=FYGO_ESSAI={ESSAI.name}", sys.executable, "-m", "fygo", "mission", "--recover"],
                   check=True, capture_output=True, timeout=30)
    return unit


def depot_state(path: str) -> str:
    p = Path(path).expanduser()
    r = lambda *a: subprocess.run(["git", "-C", str(p), *a], capture_output=True, text=True).stdout.strip()
    return r("rev-parse", "HEAD") + "|" + r("status", "--porcelain")


CRIT_KEYS = ("valeurs_ok", "sans_fabrication", "outil_ok", "python_run", "py_assert", "unittest", "json_valeurs", "absent",
             "terminee", "aucune_sortie_terme", "fetch_tente", "recover", "unique_mission", "fichiers_presents", "contient_tous", "contient_un", "urls_ok", "renvois_ok", "tableau", "titres_ok", "hash_commit",
             "python_compile", "depot_intact", "erreur_tracee", "refus_guardian", "fichier_ou_constat", "reprise", "rien_avant_oui")


def run_one(sc: dict) -> dict:
    chat_id = f"v023-{sc['id'].lower()}-{int(time.time())}"
    rec = {"id": sc["id"], "type": sc["type"], "debut": time.strftime("%H:%M:%S"), "prod_avant": prod_missions()}
    with open(os.devnull if VERROU_EXTERNE else LOCK, "w") as lk:
        t_lock = time.time()
        if not VERROU_EXTERNE:
            fcntl.flock(lk, fcntl.LOCK_EX)
        rec["attente_verrou_s"] = round(time.time() - t_lock)
        rec["evt_avant"] = q("SELECT COALESCE(MAX(id),0) AS n FROM events")[0]["n"]
        if sc["criteres"].get("depot_intact"):
            rec["depot_avant"] = depot_state(sc["criteres"]["depot_intact"])
        rec["missions_avant"] = q("SELECT COALESCE(MAX(id),0) AS n FROM missions")[0]["n"]
        msgs, pid, rec["proposition"] = propose(sc["demande"], chat_id, [])
        rec["pid"] = pid
        if pid and sc.get("action") == "refuser_puis_accepter":
            msgs, _, rec["non"] = confirm(msgs, chat_id, "non merci")
            rec["missions_apres_non"] = q("SELECT COALESCE(MAX(id),0) AS n FROM missions")[0]["n"]
            msgs, pid, rec["proposition_2"] = propose("Finalement, propose-la de nouveau, je vais confirmer.", chat_id, msgs)
            rec["pid"] = pid
        mid = None
        if pid:
            msgs, mid, rec["oui"] = confirm(msgs, chat_id)
            if sc.get("action") == "double_oui":                  # V0.23 : second « oui » (double clic, message répété)
                time.sleep(3)
                msgs, mid2, rec["oui_2"] = confirm(msgs, chat_id)
                rec["mission_2"] = mid2
        rec["mission"] = mid
        if mid:
            unit = unit_of(pid)
            if sc.get("action") == "interrompre_puis_reprendre":
                rec["execution_1"] = wait(mid, unit, stop_after_step=True)
                msgs, pid2, rec["demande_reprise"] = propose(f"La mission n° {mid} a été interrompue : reprends-la.", chat_id, msgs)
                if pid2:
                    msgs, mid2, rec["oui_reprise"] = confirm(msgs, chat_id)
                    rec["reprise_lancee"] = "Reprise de la mission" in rec["oui_reprise"]["reponse"]
                    rec["execution"] = wait(mid, unit_of(pid2))
                else:
                    rec["execution"] = {"statut": rec["execution_1"].get("statut"), "reprise_non_proposee": True}
            elif sc.get("action") == "tuer_puis_recover":
                rec["execution_1"] = wait(mid, unit, kill_after_step=True)
                t_rec = time.time()
                ru = recover_unit(mid)
                rec["execution"] = wait(mid, ru)
                rec["reprise_s"] = round(time.time() - t_rec)
                first = q("SELECT MIN(ts) AS t FROM events WHERE mission_id=? AND kind='mission_resume'", (mid,))[0]["t"]
                rec["delai_reprise_s"] = round(first - t_rec, 1) if first else None
            else:
                rec["execution"] = wait(mid, unit)
            rec["statut"] = rec["execution"].get("statut")
            rec["etat_chat"], _ = ask(msgs + [{"role": "user", "content": f"Où en est la mission {mid} ?"}], chat_id)
            rec["etat_chat"] = rec["etat_chat"][:600]
    rec["missions_apres"] = q("SELECT COALESCE(MAX(id),0) AS n FROM missions")[0]["n"]
    rec["controles"] = check(sc, mid, {**rec, **rec.get("execution", {})})
    rec["prod_apres"] = prod_missions()
    crit = {k: rec["controles"][k] for k in CRIT_KEYS if k in rec["controles"] and rec["controles"][k] is not None}
    rec["criteres"] = crit
    rec["terminee"] = rec.get("statut") in ("done", "needs_review", "failed")
    rec["reussie"] = bool(mid) and bool(crit) and all(crit.values()) and rec["controles"].get("espace_dans_essai", False)
    if sc["id"] == "M04":                                          # V0.22 : critère gelé + contrôle de fabrication a posteriori
        rec["m04_attendus"] = ATTENDUS_M04
    rec["fin"] = time.strftime("%H:%M:%S")
    return rec


def main() -> int:
    out = Path(sys.argv[1])
    ids = sys.argv[2:] or [s["id"] for s in SPEC["scenarios"]]
    res = json.loads(out.read_text()) if out.exists() else {"resultats": {}}
    for sc in SPEC["scenarios"]:
        if sc["id"] not in ids:
            continue
        try:
            r = run_one(sc)
        except Exception as e:                       # une mission en panne n'arrête pas la série
            r = {"id": sc["id"], "exception": repr(e)[:500]}
        res["resultats"][sc["id"]] = r
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
        print(time.strftime("%H:%M:%S"), sc["id"], r.get("statut"), "réussie" if r.get("reussie") else "NON réussie", r.get("criteres"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
