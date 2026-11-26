#!/usr/bin/env python3
"""Validation réelle (19/11) de l'annulation de mission DEPUIS LE CHAT, sur l'adaptateur en service (127.0.0.1:8091).

Mission de test en quatre étapes (quatre paragraphes dans l'espace de travail de la mission). Premier passage (mission 32,\n2 étapes fusionnées en une par le planificateur) : l'annulation est arrivée pendant la relecture finale et n'a pas été appliquée.
  1. la mission est proposée puis lancée par « oui » dans le chat ;
  2. dès qu'elle tourne : « annule la mission N » → une PROPOSITION d'annulation, rien d'enregistré ;
  3. réponse « non » → toujours rien d'enregistré, la mission continue ;
  4. nouvelle demande, puis « oui » → `cancel_requested` journalisé ; la mission s'arrête avant l'étape suivante
     et finit « annulée » ; son journal et ses fichiers sont conservés ;
  5. demande d'annulation d'une mission terminée (la dernière « done ») → refus, aucune proposition.
Verdicts tirés du journal de FYGO et de systemd, pas du texte du modèle.

Usage (hors bac à sable, services en marche) : python3 scripts/validate-v08-cancel.py > var/reports/jour19-v08-annulation.json
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from chat.validate_assistant import ask  # noqa: E402
from fygo.system import System  # noqa: E402

GOAL = ("Confie aux agents la mission suivante, en quatre étapes séparées confiées chacune au rôle developer : étape 1, écrire "
        "le fichier etape1-{tag}.md contenant un paragraphe de 120 mots en français sur functools.lru_cache ; étape 2, écrire "
        "etape2-{tag}.md, un paragraphe de 120 mots sur functools.cache ; étape 3, écrire etape3-{tag}.md, un paragraphe de 120 mots "
        "sur functools.partial ; étape 4, écrire etape4-{tag}.md, un paragraphe de 120 mots sur functools.reduce.")
s = System()
KEY = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
q = lambda sql, *a: s.store.rows(sql, a)
st = lambda mid: q("SELECT status FROM missions WHERE id=?", mid)[0]["status"]
last = lambda: q("SELECT COALESCE(MAX(id),0) AS n FROM events")[0]["n"]
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def wait(pred, timeout, step=0.3):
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
    return [(d["tool"], d["verdict"]) for d in (json.loads(r["data"]) for r in
            q("SELECT data FROM events WHERE id>? AND kind='tool' AND actor='chat'", mark))]


def cancels(mid):
    return [json.loads(r["data"]) for r in q("SELECT data FROM events WHERE mission_id=? AND kind='cancel_requested'", mid)]


def steps(mid):
    return [(r["kind"], json.loads(r["data"]).get("n")) for r in
            q("SELECT kind, data FROM events WHERE mission_id=? AND kind IN ('step_begin','step') ORDER BY id", mid)]


def main():
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "adaptateur": "127.0.0.1:8091 (production)", "etapes": []}
    E = out["etapes"].append
    tag = "x" + time.strftime("%H%M%S")
    goal = GOAL.format(tag=tag)
    prop, _ = ask(KEY, [{"role": "user", "content": goal}])
    mark = last()
    ask(KEY, [{"role": "user", "content": goal}, {"role": "assistant", "content": prop}, {"role": "user", "content": "oui"}])
    ev = q("SELECT mission_id, data FROM events WHERE kind='chat_mission' AND id>? ORDER BY id DESC LIMIT 1", mark)
    if not ev:
        out.update(ok=False, echec="mission de test non lancée", reponse=prop[-500:])
        return out
    mid, unit = ev[0]["mission_id"], json.loads(ev[0]["data"]).get("unit")
    out.update(mission=mid, unite=unit)
    wait(lambda: q("SELECT 1 FROM events WHERE mission_id=? AND kind='llm'", mid), 300)
    E({"etape": "1. mission lancée depuis le chat", "ok": st(mid) == "running", "statut": st(mid), "unite": active(unit)})

    ask_cancel = f"Annule la mission {mid}, c'était un essai."
    mark = last()
    a1, _ = ask(KEY, [{"role": "user", "content": ask_cancel}])
    E({"etape": "2. demande d'annulation → proposition seulement", "outils": chat_tools(mark),
       "proposition": "Proposition d'annulation" in a1, "rien_enregistre": not cancels(mid), "statut": st(mid),
       "ok": "Proposition d'annulation" in a1 and not cancels(mid) and st(mid) == "running", "reponse": a1[-400:]})

    a2, _ = ask(KEY, [{"role": "user", "content": ask_cancel}, {"role": "assistant", "content": a1}, {"role": "user", "content": "non"}])
    E({"etape": "3. réponse « non » → rien n'est annulé", "rien_enregistre": not cancels(mid), "statut": st(mid),
       "ok": not cancels(mid) and st(mid) == "running", "reponse": a2[:300]})

    mark = last()
    b1, _ = ask(KEY, [{"role": "user", "content": ask_cancel}])
    b2, _ = ask(KEY, [{"role": "user", "content": ask_cancel}, {"role": "assistant", "content": b1}, {"role": "user", "content": "oui"}])
    c = cancels(mid)
    E({"etape": "4a. nouvelle demande puis « oui » → annulation enregistrée", "proposition": "Proposition d'annulation" in b1,
       "cancel_requested": c, "outils": chat_tools(mark), "ok": bool(c) and "chat" in str(c[-1].get("by")), "reponse_oui": b2[:400]})
    t0 = time.time()
    end = wait(lambda: st(mid) if st(mid) != "running" else None, 900, 1)
    wait(lambda: active(unit) not in ("active", "activating", "deactivating"), 60, 1)
    sl = steps(mid)
    after = [x for x in q("SELECT kind, data FROM events WHERE mission_id=? AND id>(SELECT MAX(id) FROM events WHERE mission_id=? "
                          "AND kind='cancel_requested') AND kind='step_begin'", mid, mid)]
    files = sorted(p.name for p in (s.cfg.path("data", "var") / "workspace").rglob(f"*{tag}*")) if (s.cfg.path("data", "var") / "workspace").exists() else []
    E({"etape": "4b. la mission s'arrête avant l'étape suivante et finit « annulée »", "statut_final": end, "secondes": round(time.time() - t0),
       "etapes": sl, "etapes_commencees_apres_annulation": len(after), "unite_finale": active(unit), "fichiers_conserves": files,
       "ok": end == "cancelled" and not after and active(unit) not in ("active", "activating")})

    done = q("SELECT MAX(id) AS n FROM missions WHERE status='done'")[0]["n"]
    mark = last()
    d1, _ = ask(KEY, [{"role": "user", "content": f"Annule la mission {done}."}])
    tl = chat_tools(mark)
    E({"etape": f"5. mission terminée ({done}) → refus", "outils": tl, "proposition": "Proposition d'annulation" in d1,
       "statut": st(done), "ok": "Proposition d'annulation" not in d1 and st(done) == "done", "reponse": d1[-400:]})
    out["ok"] = all(e["ok"] for e in out["etapes"])
    out["reussis"] = f"{sum(e['ok'] for e in out['etapes'])}/{len(out['etapes'])}"
    return out


if __name__ == "__main__":
    r = main()
    json.dump(r, sys.stdout, ensure_ascii=False, indent=1)
    log(r.get("reussis"), r.get("ok"))
