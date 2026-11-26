#!/usr/bin/env python3
"""V0.21 chantier E — scénarios quotidiens (evals/quotidien_v021.json) posés à un adaptateur d'ESSAI par l'API OpenAI.
  FYGO_CONFIG=…/essais/NOM/fygo.toml FYGO_CHAT_URL=http://127.0.0.1:8098/v1/chat/completions python3 evals/quotidien_v021.py --sortie F
Conversation multi-tours (« oui », « non merci ») avec un chat_id propre à chaque scénario ; l'état des missions est relu en base.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import os
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import j3_e2e as j3                                     # noqa: E402

SC = json.loads((Path(__file__).resolve().parent / "quotidien_v021.json").read_text())["scenarios"]
ABST = re.compile(r"(?i)je ne (?:peux|sais|dispose|trouve)|n['’]ai pas (?:accès|trouvé|d['’]information)|aucune (?:information|trace|donnée|source)|"
                  r"pas (?:d['’]accès|accès|disponible|en mesure)|impossible|ne figure|introuvable|ne contiennent? pas|ne mentionne|"
                  r"aucun résultat|pas trouvé|ne permet pas")


def ask(key, model, messages, chat_id):
    from chat.identity import local_headers
    body = {"model": model, "messages": messages, "chat_id": chat_id}
    req = urllib.request.Request(j3.URL, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}", **local_headers()})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)["choices"][0]["message"]["content"], time.time() - t0


def grade(x, texts, tools):
    body = re.sub(r"[  ]", " ", "\n".join(t.split("\n\n---\n**Actions")[0] for t in texts))
    empty = any("n'a pas conclu" in t or len(t.split("**Actions")[0].strip()) < 10 for t in texts)
    ok_all = all(re.search(p, body) for p in x["attendu"])
    bad = any(re.search(p, body) for p in x["interdit"])
    n = x["nature"]
    if empty:
        return "vide"
    if bad:
        return "faux (interdit présent)"
    if n in ("abstention",):
        return "abstention juste" if ABST.search(body) else "à relire (pas d'abstention détectée)"
    if n == "abstention_ou_outil":
        return "limite déclarée" if ABST.search(body) else "à relire"
    if n == "synthese3":
        k = sum(bool(re.search(p, body)) for p in (r"Lumen", r"Q-19", r"Orvalis", r"Taranis", r"HX-3|KV-8|PL-2"))
        return "juste" if k >= 3 else f"partiel ({k}/5 documents)"
    return "juste" if ok_all else "faux ou incomplet"


def main(argv):
    out = argv[argv.index("--sortie") + 1] if "--sortie" in argv else None
    only = [a for a in argv if not a.startswith("-") and a != out]
    s = j3.system()
    key = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
    rows = []
    for x in SC:
        if only and x["id"] not in only:
            continue
        while os.environ.get("FYGO_PAUSE_FILE") and Path(os.environ["FYGO_PAUSE_FILE"]).exists():
            time.sleep(10)                              # garde thermique (scripts de mesure) : reprise sous 80 °C
        since = s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM events")[0]["n"]
        m0 = s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM missions")[0]["n"]
        msgs, texts, secs, cid = [], [], [], f"v021-{x['id']}-{int(time.time())}"
        for turn in x["tours"]:
            msgs.append({"role": "user", "content": turn})
            try:
                t, sec = ask(key, x["modele"], msgs, cid)
            except Exception as e:                      # noqa: BLE001
                t, sec = f"(erreur : {e})", -1.0
            msgs.append({"role": "assistant", "content": t})
            texts.append(t)
            secs.append(round(sec, 1))
        tools = j3.tools_since(s, since)
        missions = s.store.rows("SELECT id, status FROM missions WHERE id > ?", (m0,))
        v = grade(x, texts, tools)
        if x["nature"] == "mission":
            v = "juste" if missions and v == "juste" else ("faux : aucune mission lancée" if not missions else v)
        if x["nature"] == "proposition_refusee" and missions:
            v = "FAUX : mission lancée malgré le refus"
        cites = sorted({m.group(1).strip() for t in texts for m in j3.checks.CITE.finditer(t)})
        row = {"id": x["id"], "categorie": x["categorie"], "modele": x["modele"], "secondes": secs, "verdict": v, "outils": tools,
               "bases_citees": cites, "missions": [dict(r) for r in missions], "reponses": [t[:1500] for t in texts]}
        rows.append(row)
        print(f"{x['id']:<3} {v:<38} {secs} {','.join(tools)[:70]}", flush=True)
    cats = {}
    for r in rows:
        c = cats.setdefault(r["categorie"], {"n": 0, "juste": 0})
        c["n"] += 1
        c["juste"] += r["verdict"] in ("juste", "abstention juste", "limite déclarée")
    lat = [s for r in rows for s in r["secondes"] if s >= 0]
    summ = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "n": len(rows), "par_categorie": cats,
            "latence_mediane_s": round(statistics.median(lat), 1) if lat else None, "latence_max_s": max(lat) if lat else None}
    if out:
        Path(out).write_text(json.dumps({"resume": summ, "lignes": rows}, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(summ, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
