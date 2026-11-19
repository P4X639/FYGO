#!/usr/bin/env python3
"""Signal P2 (choix de base) mesuré hors modèle, sur la base réelle (lecture seule) — chantier fiabilité 2.

Pour chaque question d'un jeu (evals/base_choice_dev.json : développement ; validation_set_3.json : contrôle final, bases
attendues = bases des extraits « oracle »), la question elle-même sert de requête et l'on simule une recherche dans chacune
des bases autorisées (veille-ia exclue : hors choix automatique). On compte :
  - base erronée interrogée → le signal désigne-t-il en PREMIER une base attendue (redirection juste) ? une autre (fausse piste) ?
  - base attendue interrogée → le signal pousse-t-il vers une autre base (fausse alerte) ?
  - question sans réponse → le signal se déclenche-t-il ?
Comparaison : signal d'origine (termes distinctifs) / élargi (FYGO_CHAT_P2_WIDE) / élargi sans garde de langue.
Aucun appel de modèle. Usage : FYGO_CONFIG=… python3 evals/p2_signal_eval.py [dev|jeu3] > rapport.json
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.store import Store  # noqa: E402
from fygo.config import Config  # noqa: E402
from chat import experimental as X  # noqa: E402

BASES = ["fygo-docs", "python-docs", "ia-recherche", "inference-locale", "defi-inference"]
FIRST = re.compile(r"présent dans ([\w-]+) \((\d+) extraits\)")


def load(which: str, store) -> list[dict]:
    if which == "dev":
        return json.load(open(ROOT / "evals" / "base_choice_dev.json"))["questions"]
    out = []
    for q in json.load(open(ROOT / "evals" / "validation_set_3.json"))["questions"]:
        kbs = sorted({r["kb"] for i in q.get("oracle") or [] for r in store.rows("SELECT kb FROM kb_chunks WHERE id=?", (i,))})
        out.append({"id": q["id"], "q": q["q"], "bases": kbs, "cat": "sans_reponse" if q.get("attendu") == "abstenir" else q.get("cat"),
                    "lang": "fr"})
    return out


def pointed(sig: str) -> str | None:
    """Base désignée par le signal : celle qui cumule le plus d'extraits sur l'ensemble des termes signalés."""
    tot = {}
    for kb, n in FIRST.findall(sig):
        tot[kb] = tot.get(kb, 0) + int(n)
    return max(tot, key=tot.get) if tot else None


def run(which: str) -> dict:
    cfg = Config()
    store = Store(cfg.db_path)
    allowed = [r["kb"] for r in store.rows("SELECT DISTINCT kb FROM kb_chunks")]
    qs = load(which, store)
    excl = tuple(cfg.get("knowledge.auto_exclude", []) or [])
    variants = {"origine": dict(wide=False), "elargi": dict(wide=True), "elargi_sans_garde": dict(wide=True, nolang=True)}
    res = {}
    for name, opt in variants.items():
        if opt.get("nolang"):
            saved = X.text_lang
            X.text_lang = lambda t: "xx"                 # aucune langue commune : garde de langue neutralisée
            X._LANGS.clear()
        c = {"redir_juste": 0, "redir_fausse": 0, "silence_sur_mauvaise": 0, "cas_mauvaise": 0, "fausse_alerte": 0, "cas_bonne": 0,
             "sans_reponse_declenche": 0, "cas_sans_reponse": 0}
        detail = []
        for q in qs:
            for kb in BASES:
                sig = X.signal(store, q["q"], [kb], allowed, True, wide=opt["wide"], question=q["q"], exclude=excl)
                p = pointed(sig)
                if not q["bases"]:
                    c["cas_sans_reponse"] += 1
                    c["sans_reponse_declenche"] += bool(p)
                elif kb in q["bases"]:
                    c["cas_bonne"] += 1
                    c["fausse_alerte"] += bool(p and p not in q["bases"])
                else:
                    c["cas_mauvaise"] += 1
                    if p in q["bases"]:
                        c["redir_juste"] += 1
                    elif p:
                        c["redir_fausse"] += 1
                    else:
                        c["silence_sur_mauvaise"] += 1
                detail.append({"id": q["id"], "base": kb, "designe": p, "attendu": q["bases"], "signal": sig.strip()[:300]})
        if opt.get("nolang"):
            X.text_lang = saved
            X._LANGS.clear()
        res[name] = {"compte": c, "detail": detail}
        print(name, c, file=sys.stderr)
    return {"jeu": which, "questions": len(qs), "resultats": res}


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else "dev"), ensure_ascii=False, indent=1))
