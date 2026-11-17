#!/usr/bin/env python3
"""Validation réelle de l'interface de chat : Open WebUI → adaptateur → RAG FYGO.

Usage (hors bac à sable, services lancés) :
    OWUI_TOKEN=<jeton d'une session Open WebUI, voir docs/CHAT.md section 4> python3 -m chat.validate > var/chat-validation.json
Le tableau lisible part sur la sortie d'erreur. Mesures :
- A. chaque question du jeu `evals/rag_demo.json` posée à travers l'interface, sur la base de son document ;
- B. la même question posée directement au RAG du noyau (`Knowledge.answer`) : comparaison ;
- C. fidélité des renvois : chaque lien de source est ouvert, son texte comparé à l'extrait en base ;
- D. cloisonnement : questions posées sur une autre base, aucune source ne doit venir d'ailleurs ;
- E. sélection de plusieurs bases (`@a @b`) ;
- ressources : mémoire et processeur du conteneur et de l'adaptateur, mémoire GPU vue par le dashboard.
"""
import html
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from fygo.system import System

UI = os.environ.get("OWUI_URL", "http://127.0.0.1:8092")
from chat.owui_session import token as _session
TOKEN = _session()                                     # OWUI_TOKEN, sinon compte de test (chat/owui_session.py)
LIMIT = int(os.environ.get("LIMIT", "0"))
s = System()
Q = json.loads((Path(__file__).resolve().parent.parent / "evals" / "rag_demo.json").read_text())
if LIMIT:
    Q = Q[:LIMIT]
KBS = s.knowledge.names()
ABSTAIN = re.compile(r"ne permettent pas de répondre", re.I)
LINK = re.compile(r"\((http://127\.0\.0\.1:\d+/extrait/(\d+)\?s=[0-9a-f]+)\)")
flat = lambda x: x.lower().replace(" ", " ").replace(" ", " ").replace("‑", "-")
has = lambda text, keys: all(any(alt.lower() in flat(text) for alt in k.split("|")) for k in keys)
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def kb_of(doc: str) -> str:
    return s.store.rows("SELECT kb FROM kb_docs WHERE name=? LIMIT 1", (doc,))[0]["kb"]


def ask(model: str, question: str, history: list | None = None) -> dict:
    """Question posée à l'API d'Open WebUI, en flux : texte, délai du premier fragment, durée totale."""
    req = urllib.request.Request(UI + "/api/chat/completions", method="POST",
                                 data=json.dumps({"model": model, "stream": True, "messages": (history or []) + [{"role": "user", "content": question}]}).encode(),
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    t0, first, parts, notes = time.time(), None, [], 0
    with urllib.request.urlopen(req, timeout=600) as r:
        for line in r:
            if not line.startswith(b"data: {"):
                continue
            for c in json.loads(line[6:]).get("choices") or []:
                d = c.get("delta") or {}
                if d.get("content"):
                    first = first or time.time() - t0
                    parts.append(d["content"])
                notes += len(d.get("annotations") or [])
    text = "".join(parts)
    return {"text": text, "answer": text.split("\n\n---\n**Sources**")[0], "first_s": round(first or 0, 2), "total_s": round(time.time() - t0, 2),
            "links": LINK.findall(text), "annotations": notes}


def check_links(links, allowed: set[str]) -> dict:
    """Ouvre chaque lien de source : le texte servi doit être exactement l'extrait en base, et sa base doit être permise."""
    exact = foreign = 0
    for url, cid in links:
        row = s.store.rows("SELECT kb, text FROM kb_chunks WHERE id=?", (int(cid),))[0]
        page = urllib.request.urlopen(url, timeout=30).read().decode()
        m = re.search(r"<pre>(.*?)</pre>", page, re.S)
        exact += bool(m and html.unescape(m.group(1)) == row["text"])
        foreign += row["kb"] not in allowed
    return {"links": len(links), "exact": exact, "foreign": foreign}


samples, stop = [], threading.Event()


def sampler():
    pid = subprocess.run(["systemctl", "--user", "show", "-p", "MainPID", "--value", "fygo-chat-adapter"], capture_output=True, text=True).stdout.strip()
    while not stop.wait(8):
        try:
            c = subprocess.run(["podman", "stats", "--no-stream", "--format", "{{.MemUsage}}|{{.CPUPerc}}", "fygo-openwebui"],
                               capture_output=True, text=True, timeout=20).stdout.strip().split("|")
            mem = c[0].split("/")[0].strip()
            mem_mb = float(re.sub(r"[^\d.]", "", mem)) * (1024 if "GB" in mem else 1)
            a = subprocess.run(["ps", "-o", "rss=,pcpu=", "-p", pid], capture_output=True, text=True).stdout.split()
            sysd = json.load(urllib.request.urlopen("http://127.0.0.1:8090/api/status", timeout=20))["system"]
            samples.append({"ui_mem_mb": round(mem_mb), "ui_cpu_pct": float(c[1].strip("%")), "adapter_rss_mb": round(int(a[0]) / 1024),
                            "adapter_cpu_pct": float(a[1]), "vram_used_gb": sysd.get("vram_used_gb"), "ram_available_gb": sysd.get("ram_available_gb")})
        except Exception as e:      # une mesure manquée n'arrête pas la validation
            log("mesure manquée :", type(e).__name__, e)


before = json.load(urllib.request.urlopen("http://127.0.0.1:8090/api/status", timeout=20))["system"]
threading.Thread(target=sampler, daemon=True).start()

rows = []
for i, q in enumerate(Q, 1):
    kb = kb_of(q["doc"]) if q["doc"] else None
    model = f"fygo-rag:{kb}" if kb else "fygo-rag"
    ui = ask(model, q["q"])
    allowed = {kb} if kb else set(KBS)
    fid = check_links(ui["links"], allowed)
    t = time.time()
    core = s.knowledge.answer(q["q"], [kb] if kb else None, model=None)
    core_s = round(time.time() - t, 2)
    cited_docs_ui = {s.store.rows("SELECT d.name FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.id=?", (int(c),))[0]["name"] for _, c in ui["links"]}
    cited_docs_core = {x["cite"].split(" · ", 1)[1].rsplit(" #", 1)[0] for x in core["sources"]}
    row = {"q": q["q"], "kb": kb, "doc": q["doc"],
           "ui_ok": has(ui["answer"], q["keys"]) if q["doc"] else bool(ABSTAIN.search(ui["answer"])),
           "core_ok": has(core["answer"], q["keys"]) if q["doc"] else bool(ABSTAIN.search(core["answer"])),
           "ui_cites_doc": (q["doc"] in cited_docs_ui and "sans renvoi vérifiable" not in ui["text"]) if q["doc"] else None, "core_cites_doc": (q["doc"] in cited_docs_core) if q["doc"] else None,
           "ui_invalid": "sans extrait correspondant" in ui["text"], "ui_no_ref": "sans renvoi vérifiable" in ui["text"], "core_invalid": len(core["invalid_citations"]),
           "first_s": ui["first_s"], "total_s": ui["total_s"], "core_s": core_s, "annotations": ui["annotations"], **fid,
           "ui_answer": ui["answer"][:400], "core_answer": core["answer"][:400]}
    rows.append(row)
    log(f"A/B {i:2}/{len(Q)} {kb or 'toutes':17} interface={'OK' if row['ui_ok'] else 'KO'} noyau={'OK' if row['core_ok'] else 'KO'} "
        f"liens={fid['exact']}/{fid['links']} étrangers={fid['foreign']} {ui['first_s']}s/{ui['total_s']}s")

# D. cloisonnement : deux questions par base, posées sur la base suivante
iso = []
by_kb = {}
for q in Q:
    if q["doc"]:
        by_kb.setdefault(kb_of(q["doc"]), []).append(q)
for kb, qs in by_kb.items():
    other = KBS[(KBS.index(kb) + 1) % len(KBS)]
    for q in qs[:2]:
        ui = ask(f"fygo-rag:{other}", q["q"])
        fid = check_links(ui["links"], {other})
        iso.append({"q": q["q"], "home": kb, "asked_in": other, "abstained": bool(ABSTAIN.search(ui["answer"])),
                    "answered_with_keys": has(ui["answer"], q["keys"]), **fid})
        log(f"D   {kb} → {other}: abstention={iso[-1]['abstained']} liens={fid['links']} étrangers={fid['foreign']}")

# E. plusieurs bases dans la même question
multi = []
for kb, qs in list(by_kb.items()):
    other = KBS[(KBS.index(kb) + 2) % len(KBS)]
    ui = ask("fygo-rag", f"@{kb} @{other} {qs[-1]['q']}")
    fid = check_links(ui["links"], {kb, other})
    multi.append({"q": qs[-1]["q"], "kbs": [kb, other], "ok": has(ui["answer"], qs[-1]["keys"]), **fid})
    log(f"E   @{kb} @{other}: réponse={'OK' if multi[-1]['ok'] else 'KO'} liens={fid['exact']}/{fid['links']} étrangers={fid['foreign']}")

# F. modèle local choisi en mode RAG : le modèle réellement servi est relu dans le journal d'événements de FYGO
chosen = []
local = [m.name for m in s.brain.available("chat") if m.endpoint == "local"]
for name in local:
    q = next(q for q in Q if q["doc"])
    ui = ask(f"fygo-rag/{name}", f"@{kb_of(q['doc'])} {q['q']}")    # Open WebUI n'accepte que les identifiants qu'il a listés
    ev = s.store.rows("SELECT data FROM events WHERE kind='chat_rag' ORDER BY id DESC LIMIT 1")[0]
    served = json.loads(ev["data"]).get("model")
    chosen.append({"asked": name, "served": served, "ok": has(ui["answer"], q["keys"]), "total_s": ui["total_s"]})
    log(f"F   modèle demandé {name} → servi {served} : réponse={'OK' if chosen[-1]['ok'] else 'KO'} {ui['total_s']}s")

# G. relance : la seconde question, sans @, doit rester sur la base choisie au premier tour
first = "@python-docs Que fait functools.lru_cache ?"
ui1 = ask("fygo-rag", first)
ui2 = ask("fygo-rag", "Et comment vider ce cache ?", [{"role": "user", "content": first}, {"role": "assistant", "content": ui1["text"]}])
kbs2 = {s.store.rows("SELECT kb FROM kb_chunks WHERE id=?", (int(c),))[0]["kb"] for _, c in ui2["links"]}
follow = {"answer": ui2["answer"][:300], "kbs": sorted(kbs2), "mentions_cache_clear": "cache_clear" in ui2["answer"]}
log(f"G   relance : bases des sources {sorted(kbs2)} ; cache_clear cité : {follow['mentions_cache_clear']}")

stop.set()
answerable = [r for r in rows if r["doc"]]
med = lambda k, src=rows: round(statistics.median([r[k] for r in src]), 2) if src else None
peak = lambda k: max((x[k] for x in samples if x.get(k) is not None), default=None)
summary = {
    "date": time.strftime("%Y-%m-%d %H:%M"), "questions": len(rows), "with_answer": len(answerable),
    "ui_exact": sum(r["ui_ok"] for r in answerable), "core_exact": sum(r["core_ok"] for r in answerable),
    "same_verdict": sum(r["ui_ok"] == r["core_ok"] for r in rows),
    "ui_abstentions": sum(r["ui_ok"] for r in rows if not r["doc"]), "core_abstentions": sum(r["core_ok"] for r in rows if not r["doc"]),
    "ui_cites_expected_doc": sum(bool(r["ui_cites_doc"]) for r in answerable), "core_cites_expected_doc": sum(bool(r["core_cites_doc"]) for r in answerable),
    "links_checked": sum(r["links"] for r in rows), "links_exact": sum(r["exact"] for r in rows),
    "answers_with_invalid_ref": sum(r["ui_invalid"] for r in rows), "answers_without_ref": sum(r["ui_no_ref"] for r in rows),
    "isolation": {"asked": len(iso), "foreign_sources": sum(x["foreign"] for x in iso), "abstained": sum(x["abstained"] for x in iso),
                  "answered_with_keys": sum(x["answered_with_keys"] for x in iso)},
    "model_choice": {"asked": len(chosen), "served_as_asked": sum(c["asked"] == c["served"] for c in chosen), "ok": sum(c["ok"] for c in chosen)},
    "follow_up": follow,
    "multi_kb": {"asked": len(multi), "ok": sum(x["ok"] for x in multi), "foreign_sources": sum(x["foreign"] for x in multi)},
    "latency": {"first_fragment_s_median": med("first_s"), "total_s_median": med("total_s"), "total_s_max": max(r["total_s"] for r in rows),
                "core_total_s_median": med("core_s")},
    "resources": {"samples": len(samples), "ui_mem_mb_median": statistics.median([x["ui_mem_mb"] for x in samples]) if samples else None,
                  "ui_mem_mb_max": peak("ui_mem_mb"), "ui_cpu_pct_max": peak("ui_cpu_pct"), "adapter_rss_mb_max": peak("adapter_rss_mb"),
                  "adapter_cpu_pct_max": peak("adapter_cpu_pct"), "vram_used_gb_before": before.get("vram_used_gb"), "vram_used_gb_max": peak("vram_used_gb"),
                  "ram_available_gb_before": before.get("ram_available_gb"),
                  "ram_available_gb_min": min((x["ram_available_gb"] for x in samples if x.get("ram_available_gb") is not None), default=None)},
}
log(json.dumps(summary, ensure_ascii=False, indent=1))
print(json.dumps({"summary": summary, "rows": rows, "isolation": iso, "multi": multi, "chosen": chosen, "samples": samples}, ensure_ascii=False, indent=1))
