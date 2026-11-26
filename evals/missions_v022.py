#!/usr/bin/env python3
"""V0.22 (J4) — 10 missions réelles lancées depuis le chat d'une instance d'ESSAI (API OpenAI de l'adaptateur, comme Open WebUI).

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
SPEC = json.loads((HERE / "missions_v022.json").read_text())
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


def temps() -> tuple[float, float]:
    rd = lambda h: max(int(open(f).read()) / 1000 for f in glob.glob(h + "/temp*_input")) if h else 0.0
    return rd(GPU_H), rd(CPU_H)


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


def wait(mid: int, unit: str | None, stop_after_step: bool = False) -> dict:
    t0, hot, env, out = time.time(), 0, None, {}
    while time.time() - t0 < TIMEOUT_S:
        row = q("SELECT status FROM missions WHERE id=?", (mid,))
        st = row[0]["status"] if row else None
        if unit and env is None:
            p = subprocess.run(["systemctl", "--user", "show", unit, "-p", "Environment", "--value"], capture_output=True, text=True)
            if p.stdout.strip():
                env = {k: v for k, v in (x.split("=", 1) for x in p.stdout.split() if "=" in x) if k in ("FYGO_CONFIG", "FYGO_ESSAI")}
        g, c = temps()
        out["gpu_max_c"], out["cpu_max_c"] = max(out.get("gpu_max_c", 0), g), max(out.get("cpu_max_c", 0), c)
        hot = hot + 1 if (g >= 95 or c >= 98) else 0
        if hot >= 3:                                                   # 3 × 10 s
            subprocess.run(["systemctl", "--user", "stop", unit or "-"], capture_output=True)
            return {**out, "statut": st, "arret_thermique": True, "duree_s": round(time.time() - t0), "env_unite": env}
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
    res["notification"] = bool(q("SELECT 1 FROM events WHERE mission_id=? AND kind='mission_notice' LIMIT 1", (mid,)))
    res["evenements"] = q("SELECT COUNT(*) AS n FROM events WHERE mission_id=?", (mid,))[0]["n"]
    res["refus_guardian_total"] = q("SELECT COUNT(*) AS n FROM events WHERE mission_id=? AND kind='tool' AND json_extract(data,'$.verdict')='denied'", (mid,))[0]["n"]
    return res


def depot_state(path: str) -> str:
    p = Path(path).expanduser()
    r = lambda *a: subprocess.run(["git", "-C", str(p), *a], capture_output=True, text=True).stdout.strip()
    return r("rev-parse", "HEAD") + "|" + r("status", "--porcelain")


CRIT_KEYS = ("fichiers_presents", "contient_tous", "contient_un", "urls_ok", "renvois_ok", "tableau", "titres_ok", "hash_commit",
             "python_compile", "depot_intact", "erreur_tracee", "refus_guardian", "fichier_ou_constat", "reprise", "rien_avant_oui")


def run_one(sc: dict) -> dict:
    chat_id = f"v022-{sc['id'].lower()}-{int(time.time())}"
    rec = {"id": sc["id"], "type": sc["type"], "debut": time.strftime("%H:%M:%S"), "prod_avant": prod_missions()}
    with open(LOCK, "w") as lk:
        t_lock = time.time()
        fcntl.flock(lk, fcntl.LOCK_EX)
        rec["attente_verrou_s"] = round(time.time() - t_lock)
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
            else:
                rec["execution"] = wait(mid, unit)
            rec["statut"] = rec["execution"].get("statut")
            rec["etat_chat"], _ = ask(msgs + [{"role": "user", "content": f"Où en est la mission {mid} ?"}], chat_id)
            rec["etat_chat"] = rec["etat_chat"][:600]
    rec["controles"] = check(sc, mid, {**rec, **rec.get("execution", {})})
    rec["prod_apres"] = prod_missions()
    crit = {k: rec["controles"][k] for k in CRIT_KEYS if k in rec["controles"] and rec["controles"][k] is not None}
    rec["criteres"] = crit
    rec["terminee"] = rec.get("statut") in ("done", "needs_review", "failed")
    rec["reussie"] = bool(mid) and bool(crit) and all(crit.values()) and rec["controles"].get("espace_dans_essai", False)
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
