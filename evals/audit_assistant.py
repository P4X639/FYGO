#!/usr/bin/env python3
"""Audit de bout en bout : interroge FYGO Assistant comme Open WebUI (service fygo-chat-adapter réel, 127.0.0.1:8091,
modèle « fygo-assistant », réponse en flux) et reconstitue ce qui s'est passé à partir du journal `events` :
appels de modèle (durée, jetons générés, jetons d'invite, jetons en cache, appels d'outils), recherches kb_search
(requête, base), délai jusqu'au premier fragment, durée totale, texte final, renvois cités, « n'a pas conclu ».

La clé de l'adaptateur est lue en mémoire (chat.adapter.load_key) et n'est jamais affichée ni écrite.
Usage : python3 evals/audit_assistant.py "question" [répétitions] > var/reports/audit-….json
        (module : run(question) pour les autres bancs)
"""
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chat.identity import local_headers  # noqa: E402  (identité signée si [chat] identity = "jwt", 19/11)
from fygo.system import System  # noqa: E402

URL = "http://127.0.0.1:8091/v1/chat/completions"
_S = None


def system():
    global _S
    if _S is None:
        _S = System()
    return _S


def _key():
    from chat.adapter import load_key
    return load_key(system())


def run(question: str, model: str = "fygo-assistant", timeout: float = 600, url: str = URL) -> dict:
    s = system()
    last = s.store.rows("SELECT COALESCE(MAX(id),0) AS n FROM events")[0]["n"]
    body = {"model": model, "stream": True, "messages": [{"role": "user", "content": question}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {_key()}", **local_headers()})
    t0 = time.time()
    first, parts = None, []
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for line in r:
            line = line.decode("utf-8", "replace").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            try:
                delta = (json.loads(line[5:]).get("choices") or [{}])[0].get("delta") or {}
            except ValueError:
                continue
            if delta.get("content"):
                first = first or time.time()
                parts.append(delta["content"])
    total = time.time() - t0
    text = "".join(parts)
    time.sleep(0.5)
    ev = s.store.rows("SELECT id, ts, kind, actor, data FROM events WHERE id > ? ORDER BY id", (last,))
    llm, tools, other = [], [], []
    for e in ev:
        d = json.loads(e["data"])
        if e["kind"] == "llm" and e["actor"] == "chat-assistant":
            u = d.get("usage") or {}
            llm.append({"s": d.get("seconds"), "genere": u.get("completion_tokens"), "invite": u.get("prompt_tokens"),
                        "en_cache": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "outils": d.get("tool_calls"),
                        "tps": round(d.get("tps") or 0, 1)})
        elif e["kind"] == "tool" and e["actor"] == "chat":
            tools.append({"outil": d.get("tool"), "args": d.get("args"), "verdict": d.get("verdict"),
                          # liste complète journalisée depuis le 19/11 ; avant, seulement les renvois des 500 premiers caractères
                          "renvois": d.get("renvois") or re.findall(r"\[[\w.-]+ · [^\]#\n]+? #\d+/\d+\]", d.get("output") or "")})
        elif e["kind"] in ("llm", "chat_error", "chat_assistant") or e["actor"] not in ("chat", "chat-assistant", "knowledge"):
            other.append({"kind": e["kind"], "actor": e["actor"]})
    answer = text.split("\n\n---\n")[0].strip()
    lines = [l for l in answer.splitlines() if not l.startswith("_⚙")]
    final = "\n".join(lines).strip()
    return {"question": question, "total_s": round(total, 2), "premier_fragment_s": round(first - t0, 2) if first else None,
            "appels_modele": len(llm), "modele_s": round(sum(x["s"] or 0 for x in llm), 2),
            "jetons_generes": sum(x["genere"] or 0 for x in llm), "recherches": len([t for t in tools if t["outil"] == "kb_search"]),
            "outils": tools, "detail_modele": llm, "autres_evenements": other,
            "pas_conclu": "n'a pas conclu" in text, "echec_modele": "a échoué" in text,
            "renvois": re.findall(r"\[[\w.-]+ · [^\]]+\]", final), "reponse": final[:3000], "texte_complet": text[:6000]}


def main():
    q = sys.argv[1]
    rep = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    out = [run(q) for _ in range(rep)]
    for r in out:
        print(json.dumps({k: v for k, v in r.items() if k not in ("texte_complet", "detail_modele", "outils")}, ensure_ascii=False)[:600], file=sys.stderr)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
