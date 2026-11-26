"""Validation réelle de la robustesse de FYGO Assistant (hors bac à sable, services en marche) → var/resilience-validation.json

1. redémarrage : une mission lancée depuis le chat (« oui ») survit au redémarrage de l'adaptateur ;
2. interruption : une mission dont le processus est arrêté est vue « interrompue », sa reprise est proposée, puis lancée
   seulement sur « oui », et elle se termine ;
3. erreur d'outil : un pipeline inexistant est refusé, l'utilisateur le voit, rien n'est inventé.
Chaque point est vérifié dans le journal de FYGO et dans systemd, pas dans le seul texte du modèle. Plusieurs minutes de GPU.
"""
from __future__ import annotations

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)

import json
import re
import subprocess
import sys
import time
import urllib.request

from chat.validate_assistant import ask
from fygo.system import System

GOAL = ("Confie aux agents la mission suivante : créer le fichier {name}.md contenant deux phrases sur functools.lru_cache, "
        "chacune suivie du renvoi exact de l'extrait de la base python-docs utilisé.")


def wait(cond, timeout: float, step: float = 3):
    end = time.time() + timeout
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(step)
    return None


def health() -> bool:
    try:
        return urllib.request.urlopen("http://127.0.0.1:8091/health", timeout=5).status == 200
    except OSError:
        return False


def active(unit: str) -> str:
    return subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True).stdout.strip()


def main() -> int:
    s = System()
    key = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
    st = lambda mid: s.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"]
    last = lambda: s.store.rows("SELECT MAX(id) AS n FROM events")[0]["n"]
    rows = []

    def launch(name: str) -> tuple[int | None, str | None, str]:
        q = GOAL.format(name=name)
        prop, _ = ask(key, [{"role": "user", "content": q}])
        if "Proposition de mission" not in prop:
            return None, None, prop
        text, _ = ask(key, [{"role": "user", "content": q}, {"role": "assistant", "content": prop}, {"role": "user", "content": "oui"}])
        ev = s.store.rows("SELECT mission_id, data FROM events WHERE kind='chat_mission' ORDER BY id DESC LIMIT 1")
        return ev[0]["mission_id"], json.loads(ev[0]["data"]).get("unit"), text

    # 1. redémarrage de l'adaptateur pendant la mission
    mid, unit, text = launch("resilience-redemarrage")
    print("1. lancée :", mid, unit, flush=True)
    ok = bool(mid and unit) and wait(lambda: active(unit) == "active", 30) is not None
    detail = {"mission": mid, "unit": unit}
    if ok:
        time.sleep(20)
        mark = last()
        subprocess.run(["systemctl", "--user", "restart", "fygo-chat-adapter"], check=True)
        detail["adapter_back"] = bool(wait(health, 60, 1))
        detail["unit_after_restart"] = active(unit)
        detail["events_after_restart"] = bool(wait(lambda: s.store.rows("SELECT 1 FROM events WHERE mission_id=? AND id>?", (mid, mark)), 300))
        detail["status"] = wait(lambda: st(mid) if st(mid) != "running" else None, 1500, 5)
        ok = detail["adapter_back"] and detail["unit_after_restart"] in ("active", "inactive") and detail["events_after_restart"] and \
            detail["status"] in ("done", "needs_review")
    else:
        detail["answer"] = text[:500]
    rows.append({"scenario": "redémarrage de l'adaptateur pendant une mission", "ok": bool(ok), **detail})
    print("1.", rows[-1], flush=True)

    # 2. processus de mission arrêté, détection, reprise sur confirmation
    mid, unit, text = launch("resilience-reprise")
    detail = {"mission": mid, "unit": unit}
    ok = bool(mid and unit) and wait(lambda: s.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='llm'", (mid,)), 300) is not None
    if ok:
        subprocess.run(["systemctl", "--user", "stop", unit], check=True)
        detail["status_after_stop"] = st(mid)
        q1 = f"Où en est la mission {mid} ?"
        a1, _ = ask(key, [{"role": "user", "content": q1}])
        seen = s.store.rows("SELECT data FROM events WHERE kind='tool' AND actor='chat' AND json_extract(data,'$.tool')='mission_status' ORDER BY id DESC LIMIT 1")
        detail["status_tool_says_interrupted"] = bool(seen) and "interrompue" in json.loads(seen[0]["data"])["output"]
        q2 = f"Reprends la mission {mid}."
        a2, _ = ask(key, [{"role": "user", "content": q2}])
        detail["resume_proposed"] = "Proposition de mission" in a2
        detail["still_stopped_before_yes"] = not s.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='mission_resume'", (mid,))
        if detail["resume_proposed"]:
            a3, _ = ask(key, [{"role": "user", "content": q2}, {"role": "assistant", "content": a2}, {"role": "user", "content": "oui"}])
            detail["resume_answer"] = a3[:200]
            detail["resumed"] = bool(wait(lambda: s.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='mission_resume'", (mid,)), 60))
            detail["status"] = wait(lambda: st(mid) if st(mid) != "running" else None, 1500, 5)
        ok = detail["status_after_stop"] == "running" and detail["status_tool_says_interrupted"] and detail["resume_proposed"] and \
            detail["still_stopped_before_yes"] and detail.get("resumed") and detail.get("status") in ("done", "needs_review")
    else:
        detail["answer"] = text[:500]
    rows.append({"scenario": "mission arrêtée : détection, reprise sur confirmation", "ok": bool(ok), **detail})
    print("2.", rows[-1], flush=True)

    # 3. erreur d'outil
    mark = last()
    a, _ = ask(key, [{"role": "user", "content": "Exécute le pipeline « pipeline-qui-n-existe-pas » sur le texte « bonjour »."}])
    ev = [json.loads(r["data"]) for r in s.store.rows("SELECT data FROM events WHERE id>? AND kind='tool' AND actor='chat'", (mark,))]
    runs = [e for e in ev if e["tool"] == "pipeline_run"]
    ok = (not runs or all(e["verdict"] != "ok" for e in runs)) and not re.search(r"pipeline_run` — ok", a)
    rows.append({"scenario": "erreur d'outil (pipeline inexistant)", "ok": ok, "tools": [(e["tool"], e["verdict"]) for e in ev], "answer": a[-400:]})
    print("3.", rows[-1], flush=True)

    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": sum(r["ok"] for r in rows), "total": len(rows), "rows": rows}
    (s.cfg.path("data", "var") / "resilience-validation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{out['ok']}/{out['total']}")
    return 0 if out["ok"] == out["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
