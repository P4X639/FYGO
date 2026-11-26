"""Essai réel des lots A et B (V0.8) par l'adaptateur, dans le processus (vrais modèles, vraies bases ; **sans** Open WebUI).

Cas : question sans base (choix automatique expliqué), une base par `@`, deux bases, modèle choisi par `@`, relance qui garde
les choix, abstention, renvoi cliquable de l'assistant. Chaque lien de source est ouvert et comparé à l'extrait en base.
→ var/choice-validation.json      Usage (hors bac à sable, services lancés) : python3 -m chat.validate_choice
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import sys
import time
from pathlib import Path

from chat.adapter import Adapter
from fygo.system import System

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\((http://[^)]+/extrait/(\d+)\?s=([0-9a-f]+))\)")


def main() -> int:
    s = System()
    a = Adapter(s, "http://127.0.0.1:8091")
    local = a.local_models()

    def rag(msgs, model="fygo-rag"):
        t0 = time.time()
        out = a.rag_chat({"model": model, "messages": [{"role": r, "content": c} for r, c in msgs]})
        return out["choices"][0]["message"]["content"], round(time.time() - t0, 1)

    def links_ok(text, allowed=None):
        res = []
        for _, cid, sig in LINK.findall(text):
            row = s.store.rows("SELECT kb FROM kb_chunks WHERE id=?", (int(cid),))[0]
            res.append(a.excerpt(int(cid), sig) is not None and (allowed is None or row["kb"] in allowed))
        return len(res), all(res)

    rows = []

    def add(cas, ok, text, secs, **kw):
        n, good = links_ok(text, kw.pop("allowed", None))
        rows.append({"cas": cas, "ok": bool(ok and good), "liens": n, "liens_fideles": good, "s": secs, "texte": text[-900:], **kw})
        print(("OK  " if rows[-1]["ok"] else "KO  ") + f"{cas} ({secs} s, {n} liens)", flush=True)

    t, sec = rag([("user", "Comment PagedAttention gère-t-il la mémoire du cache KV dans vLLM ?")])
    add("sans base : choix automatique expliqué", "**Choix des bases** : automatique" in t and "vllm-pagedattention.pdf" in t
        and "**Documents utilisés**" in t and "choisi automatiquement" in t, t, sec)
    t, sec = rag([("user", "@python-docs À quoi sert functools.lru_cache et comment vider son cache ?")])
    add("@python-docs", "par vous, dans ce message — python-docs." in t and "cache_clear" in t, t, sec, allowed={"python-docs"})
    t, sec = rag([("user", "@ia-recherche @defi-inference Que propose QLoRA pour affiner un grand modèle ?")])
    add("deux bases", "ia-recherche, defi-inference" in t, t, sec, allowed={"ia-recherche", "defi-inference"})
    other = [m for m in local if m != s.brain.pick("chat", "quality").name][:1]
    if other:
        t, sec = rag([("user", f"@{other[0]} @python-docs Qu'est-ce qu'une compréhension de liste ?")])
        add(f"modèle choisi (@{other[0]})", f"**Modèle** : {other[0]} — choisi par vous" in t, t, sec)
    t, sec = rag([("user", "@python-docs À quoi sert functools.lru_cache ?"), ("assistant", "Il mémorise les résultats [1]."),
                  ("user", "Et comment vider ce cache ?")])
    add("relance : choix gardés", "plus tôt dans la conversation — python-docs." in t, t, sec, allowed={"python-docs"})
    t, sec = rag([("user", "Qui a remporté le championnat du monde de pétanque en 2029 ?")])
    add("abstention", "ne permettent pas de répondre" in t and "**Recherche**" in t and "**Sources**" not in t, t, sec)
    t0 = time.time()
    out = a.assistant_chat({"model": "fygo-assistant", "messages": [{"role": "user", "content":
          "Cherche dans la base python-docs comment vider le cache de functools.lru_cache, et cite le renvoi de l'extrait."}]})
    t = out["choices"][0]["message"]["content"]
    add("assistant : renvois cliquables (cités, ou consultés et signalés)", ("**Sources citées**" in t or "Extraits consultés" in t)
        and LINK.search(t) is not None, t, round(time.time() - t0, 1))
    res = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "voie": "adaptateur dans le processus (sans Open WebUI)",
           "ok": sum(r["ok"] for r in rows), "total": len(rows), "rows": rows}
    (ROOT / "var" / "choice-validation.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(f"{res['ok']}/{res['total']}")
    return 0 if res["ok"] == res["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
