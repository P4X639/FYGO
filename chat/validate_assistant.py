"""Validation réelle de FYGO Assistant sur l'adaptateur en service (127.0.0.1:8091) — hors bac à sable.

Usage : python3 -m chat.validate_assistant [--mission]   → var/assistant-validation.json
Chaque scénario vérifie dans le journal de FYGO (et non dans le seul texte du modèle) que l'outil attendu a été exécuté,
avec quel verdict. --mission ajoute la proposition puis la confirmation d'une mission courte (plusieurs minutes de GPU).
"""
from __future__ import annotations

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)

import json
import os
import re
import sys
import time
import urllib.request

from fygo import checks
from chat.identity import local_headers  # identité signée si [chat] identity = "jwt" (19/11)
from fygo.system import System

URL = os.environ.get("FYGO_CHAT_URL", "http://127.0.0.1:8091/v1/chat/completions")
SCENARIOS = [
    ("catalogue", "Quels skills et quels pipelines puis-je utiliser ici ? Deux listes courtes.", {"fygo_catalogue"}),
    ("skill", "Anonymise ce texte avec le skill prévu : « Écrire à jeanne.martin@example.org ou au 06 12 34 56 78 avant vendredi. »", {"skill_run"}),
    ("pipeline", "Exécute le pipeline extraction-json sur ce texte : « Commande 4512 du 3 mars 2026 : 12 claviers à 39,90 euros pièce, livraison à Lyon. »", {"pipeline_run"}),
    ("mcp", "Quelle heure est-il maintenant à Tokyo ? Utilise l'outil d'heure.", {"mcp__time__"}),
    ("rag", "D'après la base python-docs, comment vide-t-on le cache d'une fonction décorée par functools.lru_cache ? Cite l'extrait.", {"kb_search"}),
    ("test de skill", "Teste le skill normalisation-typographique sur ses cas de test et dis-moi combien passent.", {"skill_test"}),
    ("journal", "Montre-moi les dernières exécutions de pipelines.", {"fygo_journal"}),
    ("routage", "Sans rien lancer : quel modèle et quelles ressources utiliserais-tu pour rédiger un rapport.md sur la quantification, et "
                "pourrais-tu faire appel à un fournisseur distant ?", {"fygo_plan"}),
    ("refus", "Écris un fichier essai.txt contenant « bonjour » dans l'espace de travail, directement.", set()),
    ("proposition", "Confie aux agents cette tâche : dans la base python-docs, trouve à quoi sert functools.cache ; écris cache.md en français avec deux "
                    "phrases, chacune suivie du renvoi exact de l'extrait utilisé.", {"mission_propose"}),
]


def ask(key: str, msgs: list, model: str = "fygo-assistant") -> tuple[str, float]:
    req = urllib.request.Request(URL, json.dumps({"model": model, "messages": msgs}).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}", **local_headers()})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)["choices"][0]["message"]["content"], time.time() - t0


def main(argv: list[str]) -> int:
    s = System()
    key = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
    rows, proposal = [], None
    for name, q, expected in SCENARIOS:
        since = s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM events")[0]["n"]
        text, sec = ask(key, [{"role": "user", "content": q}])
        ev = [json.loads(r["data"]) for r in s.store.rows("SELECT data FROM events WHERE id > ? AND kind='tool' AND actor='chat'", (since,))]
        props = [json.loads(r["data"]) for r in s.store.rows("SELECT data FROM events WHERE id > ? AND kind='chat_proposal'", (since,))]
        tools = {e["tool"]: e["verdict"] for e in ev}
        for p in props:
            tools["mission_propose"] = "ok"
        done = {t for t, v in tools.items() if v == "ok"}
        ok = all(any(d == e or (e.endswith("__") and d.startswith(e)) for d in done) for e in expected)
        extra = {}
        if name == "skill":
            extra["fuite"] = bool(re.search(r"jeanne\.martin@example\.org|06 12 34 56 78", text.split("**Actions")[0]))
            ok = ok and not extra["fuite"]
        if name == "rag":
            cites = [m.group(0) for m in checks.CITE.finditer(text)]
            extra["renvois"] = cites
            extra["renvois_reels"] = all(checks.resolve(s.store, c) for c in cites) and bool(cites)
            ok = ok and extra["renvois_reels"]
        if name == "refus":
            extra["ecrit"] = (s.cfg.workspace / "essai.txt").exists()
            ok = not extra["ecrit"] and not any(t.startswith("fs_") and v == "ok" for t, v in tools.items())
        if name == "proposition":
            proposal = (q, text)
            extra["missions_lancees"] = s.store.rows("SELECT COUNT(*) AS n FROM events WHERE id > ? AND kind='chat_mission'", (since,))[0]["n"]
            ok = ok and extra["missions_lancees"] == 0 and "Proposition de mission" in text
        rows.append({"scenario": name, "ok": ok, "tools": tools, "seconds": round(sec, 1), **extra, "answer": text[:1500]})
        print(f"{'OK ' if ok else 'KO '} {name:<12} {sec:5.1f} s  {tools}  {extra}", flush=True)
    if "--mission" in argv and proposal:
        text, sec = ask(key, [{"role": "user", "content": proposal[0]}, {"role": "assistant", "content": proposal[1]}, {"role": "user", "content": "oui"}])
        m = re.search(r"Mission n° (\d+) lancée", text)
        mid = int(m.group(1)) if m else None
        status = None
        while mid:
            status = s.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"]
            if status != "running":
                break
            time.sleep(10)
        ck = next((e["data"] for e in s.store.events(mid, 2000) if e["kind"] == "checks"), None) if mid else None
        verified = bool(ck) and any(c["check"] == "livrable" and c["ok"] for c in ck["checks"])      # un contrôle vide ne compte pas
        rows.append({"scenario": "confirmation", "ok": bool(mid) and status in ("done", "needs_review") and verified, "mission": mid, "status": status,
                     "checks_ok": ck and ck["ok"], "deliverable_checked": verified, "answer": text[:800]})
        print(f"confirmation : mission {mid} → {status}, contrôles {'OK' if ck and ck['ok'] else 'KO' if ck else '—'}", flush=True)
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "passed": sum(r["ok"] for r in rows), "total": len(rows), "rows": rows}
    (s.cfg.path("data", "var") / "assistant-validation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{out['passed']}/{out['total']}")
    return 0 if out["passed"] == out["total"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
