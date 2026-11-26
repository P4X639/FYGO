#!/usr/bin/env python3
"""Validation réelle (19/11, palier 3) : la reprise SÉCURISÉE des missions fonctionne depuis FYGO Chat, pas seulement en CLI.

Tout passe par l'adaptateur en service (127.0.0.1:8091, celui qu'interroge Open WebUI) : la mission est proposée puis lancée
par « oui » dans le chat (unité systemd transitoire), arrêtée brutalement (SIGKILL au groupe de l'unité), puis reprise
depuis le chat. Chaque point est vérifié dans le journal de FYGO et dans systemd, pas dans le texte du modèle.

  A. arrêt pendant une action à effet → reprise demandée dans le chat → « oui » → la reprise est SUSPENDUE (rien n'est
     rejoué) → nouvelle demande dans le chat : refusée, renvoi vers `--confirm` (décision humaine hors chat) ;
  B. arrêt avant toute action à effet → reprise depuis le chat → la mission reprend et se termine ;
  C. pendant la reprise B (mission vivante) : une seconde reprise demandée dans le chat n'est pas lancée.
La mission A (mission de test) est ensuite annulée en CLI. Usage (hors bac à sable, services en marche) :
  python3 scripts/validate-chat-resume.py > var/reports/jour19-palier3-reprise-chat.json
  python3 scripts/validate-chat-resume.py --via owui > var/reports/…-owui.json   # par Open WebUI (:8092), compte de test
Avec `--via owui`, chaque message passe par l'interface réelle (`/api/chat/completions`), session du compte technique de test
(chat/owui_session.py : OWUI_TOKEN ou var/openwebui/test-account, jamais les identifiants de l'administrateur).
Chaque proposition est aussi rapprochée de sa ligne « tool » (corrélation par l'identifiant P-…, correctif du 19/11) :
`journal_proposition` est informatif — il reste vide tant que l'adaptateur n'a pas été redémarré sur ce correctif.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from chat.validate_assistant import ask as ask_adapter  # noqa: E402
from fygo.system import System  # noqa: E402

GOAL = ("Confie aux agents la mission suivante, en deux étapes confiées chacune au rôle developer : étape 1, écrire le fichier "
        "etape1-{tag}.md contenant une phrase en français sur functools.lru_cache ; étape 2, écrire le fichier etape2-{tag}.md "
        "contenant une phrase en français sur functools.cache.")
log = lambda *a: print(*a, file=sys.stderr, flush=True)
s = System()
VIA = "owui" if "--via" in sys.argv and sys.argv[sys.argv.index("--via") + 1:][:1] == ["owui"] else "adaptateur"
KEY = None if VIA == "owui" else (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()


def ask(_key, msgs):
    """Un tour de conversation, par l'adaptateur (clé interne) ou par Open WebUI (session du compte de test)."""
    if VIA == "adaptateur":
        return ask_adapter(_key, msgs)
    import urllib.request
    from chat.owui_session import UI, token
    req = urllib.request.Request(UI + "/api/chat/completions", json.dumps({"model": "fygo-assistant", "stream": False,
                                 "messages": msgs}).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + token()})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)["choices"][0]["message"]["content"], time.time() - t0


def journal_proposition(text):
    """Lignes « tool » portant l'identifiant de la proposition affichée (corrélation P-…), forme réduite."""
    m = re.search(r"`(P-[0-9a-f]{12})`", text or "")
    if not m:
        return None
    rows = q("SELECT mission_id, data FROM events WHERE kind='tool' AND json_extract(data,'$.proposal')=?", m.group(1))
    return {"proposition": m.group(1), "lignes_tool": [dict(json.loads(r["data"]), mission_id=r["mission_id"]) for r in rows]}
q = lambda sql, *a: s.store.rows(sql, a)
st = lambda mid: q("SELECT status FROM missions WHERE id=?", mid)[0]["status"]
last = lambda: q("SELECT COALESCE(MAX(id),0) AS n FROM events")[0]["n"]


def wait(pred, timeout, step=0.2):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return None


def active(unit):
    return subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True).stdout.strip()


def chat_tools(mark):
    return [(d["tool"], d["verdict"], d.get("output", "")[:400]) for d in
            (json.loads(r["data"]) for r in q("SELECT data FROM events WHERE id>? AND kind='tool' AND actor='chat'", mark))]


def launch(tag):
    m = GOAL.format(tag=tag)
    prop, _ = ask(KEY, [{"role": "user", "content": m}])
    if "Proposition de mission" not in prop:
        return None, None, prop
    mark = last()
    ask(KEY, [{"role": "user", "content": m}, {"role": "assistant", "content": prop}, {"role": "user", "content": "oui"}])
    ev = q("SELECT mission_id, data FROM events WHERE kind='chat_mission' AND id>? ORDER BY id DESC LIMIT 1", mark)
    return (ev[0]["mission_id"], json.loads(ev[0]["data"]).get("unit"), prop) if ev else (None, None, prop)


def kill(unit):
    subprocess.run(["systemctl", "--user", "kill", "-s", "SIGKILL", unit], check=False)
    wait(lambda: active(unit) not in ("active", "activating", "deactivating"), 30)


def resume_in_chat(mid):
    """Demande de reprise dans le chat, puis « oui » si une proposition est faite. Rend ce qui s'est passé."""
    mark = last()
    msg = f"La mission {mid} a été interrompue. Reprends la mission {mid}."
    a1, _ = ask(KEY, [{"role": "user", "content": msg}])
    out = {"proposee": "Proposition de mission" in a1, "outils_chat": chat_tools(mark), "reponse": a1[-600:],
           "journal_proposition": journal_proposition(a1)}
    out["rien_lance_avant_oui"] = not q("SELECT 1 FROM events WHERE kind='chat_mission' AND id>?", mark)
    if out["proposee"]:
        mark2 = last()
        a2, _ = ask(KEY, [{"role": "user", "content": msg}, {"role": "assistant", "content": a1}, {"role": "user", "content": "oui"}])
        ev = q("SELECT data FROM events WHERE kind='chat_mission' AND id>? ORDER BY id DESC LIMIT 1", mark2)
        out["unite_reprise"] = json.loads(ev[0]["data"]).get("unit") if ev else None
        out["reponse_oui"] = a2[:300]
    return out


def effects(mid):
    return [(r["kind"], json.loads(r["data"]).get("tool"), json.loads(r["data"]).get("args", {}).get("path")) for r in
            q("SELECT kind, data FROM events WHERE mission_id=? AND kind IN ('tool_intent','tool') ORDER BY id", mid)
            if json.loads(r["data"]).get("tool") in ("fs_write", "py_run", "run_python", "fs_append")]


def main():
    if VIA == "owui":                                   # pas de session : arrêt avant toute mission
        from chat.owui_session import NoSession, token
        try:
            token()
        except NoSession as e:
            sys.exit(f"validation par Open WebUI impossible : {e}")
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "via": VIA,
           "adaptateur": "127.0.0.1:8091 (production)" + (", par Open WebUI 127.0.0.1:8092" if VIA == "owui" else ""), "scenarios": []}

    # A — arrêt pendant une action à effet
    tag = time.strftime("%H%M%S")
    mid, unit, txt = launch("a" + tag)
    A = {"scenario": "A. arrêt pendant une action à effet", "mission": mid, "unite": unit}
    if not mid:
        A.update(ok=False, echec="mission non proposée / non lancée", reponse=txt[-500:])
    else:
        hit = wait(lambda: q("SELECT id, data FROM events WHERE mission_id=? AND kind='tool_intent' ORDER BY id LIMIT 1", mid), 1200)
        A["action_au_moment_de_l_arret"] = json.loads(hit[0]["data"]) if hit else None
        kill(unit)
        log(f"A : mission {mid} tuée (SIGKILL) ; unité {active(unit)}")
        A["etat_unite_apres_arret"] = active(unit)
        A["statut_apres_arret"] = st(mid)
        A["effets_avant_reprise"] = effects(mid)
        r = resume_in_chat(mid)
        A["reprise_chat"] = r
        if r.get("unite_reprise"):
            wait(lambda: active(r["unite_reprise"]) not in ("active", "activating"), 300, 1)
        A["statut_apres_reprise"] = st(mid)
        A["evenements_garde"] = [e["kind"] for e in q("SELECT kind FROM events WHERE mission_id=? AND kind IN "
                                                     "('resume_blocked','mission_resume','resume_confirmed') ORDER BY id", mid)]
        A["effets_apres_reprise"] = effects(mid)
        A["rien_rejoue"] = A["effets_apres_reprise"] == A["effets_avant_reprise"]
        mark = last()
        a, _ = ask(KEY, [{"role": "user", "content": f"Reprends la mission {mid}."}])
        tools = chat_tools(mark)
        A["seconde_demande_chat"] = {"outils": tools, "proposition": "Proposition de mission" in a, "reponse": a[-500:]}
        refused = any(t[0] == "mission_resume" and t[1] == "error" and "--confirm" in t[2] for t in tools)
        A["ok"] = bool(r["proposee"] and r["rien_lance_avant_oui"] and A["statut_apres_reprise"] == "suspended"
                       and "resume_blocked" in A["evenements_garde"] and A["rien_rejoue"]
                       and not A["seconde_demande_chat"]["proposition"] and (refused or not any(t[0] == "mission_resume" for t in tools)))
        A["refus_explicite_confirm"] = refused
        c = subprocess.run([sys.executable, "-m", "fygo", "mission", "--cancel", str(mid), "--reason",
                            "mission de validation du palier 3 (reprise depuis le chat), annulée après la mesure"],
                           capture_output=True, text=True, timeout=60)
        A["annulation_cli"] = (c.stdout or c.stderr)[-300:]
        A["statut_final"] = st(mid)
    out["scenarios"].append(A)
    log("A :", A.get("ok"))

    # B — arrêt avant toute action à effet ; C — seconde reprise pendant que la mission vit
    mid, unit, txt = launch("b" + tag)
    B = {"scenario": "B. arrêt avant toute action à effet, reprise depuis le chat jusqu'au bout", "mission": mid, "unite": unit}
    C = {"scenario": "C. seconde reprise demandée dans le chat pendant que la mission tourne", "mission": mid}
    if not mid:
        B.update(ok=False, echec="mission non proposée / non lancée", reponse=txt[-500:])
        C.update(ok=False, echec="dépend de B")
    else:
        wait(lambda: q("SELECT 1 FROM events WHERE mission_id=? AND kind='llm'", mid), 600)
        kill(unit)
        B["intentions_avant_arret"] = len(q("SELECT 1 FROM events WHERE mission_id=? AND kind='tool_intent'", mid))
        B["statut_apres_arret"] = st(mid)
        r = resume_in_chat(mid)
        B["reprise_chat"] = r
        u = r.get("unite_reprise")
        if u:
            wait(lambda: active(u) == "active", 30, 0.5)
            mark = last()
            a, _ = ask(KEY, [{"role": "user", "content": f"Reprends la mission {mid}."}])
            C["etat_unite_pendant"] = active(u)
            C["outils"] = chat_tools(mark)
            mark2 = last()
            if "Proposition de mission" in a:                       # si le modèle propose quand même, « oui » ne doit rien lancer
                a2, _ = ask(KEY, [{"role": "user", "content": f"Reprends la mission {mid}."}, {"role": "assistant", "content": a},
                                  {"role": "user", "content": "oui"}])
                C["reponse_oui"] = a2[:300]
            C["proposition"] = "Proposition de mission" in a
            C["seconde_execution_lancee"] = bool(q("SELECT 1 FROM events WHERE kind='chat_mission' AND id>? AND mission_id=?", mark2, mid))
            C["reponse"] = a[-400:]
            C["ok"] = not C["seconde_execution_lancee"]
            wait(lambda: active(u) not in ("active", "activating"), 1800, 2)
        B["statut_final"] = st(mid)
        B["executions_etape_1"] = len(q("SELECT 1 FROM events WHERE mission_id=? AND kind='step_begin' AND json_extract(data,'$.n')=1", mid))
        B["effets"] = effects(mid)
        ws = s.cfg.path("data", "var") / "workspace" / f"mission-{mid}"
        B["fichiers"] = sorted(p.name for p in ws.glob("*.md")) if ws.exists() else []
        B["ok"] = bool(r["proposee"] and r["rien_lance_avant_oui"] and B["intentions_avant_arret"] == 0
                       and B["statut_final"] in ("done", "needs_review"))
    out["scenarios"] += [B, C]
    out["ok"] = sum(bool(x.get("ok")) for x in out["scenarios"])
    out["total"] = len(out["scenarios"])
    return out


if __name__ == "__main__":
    json.dump(main(), sys.stdout, ensure_ascii=False, indent=1, default=str)
