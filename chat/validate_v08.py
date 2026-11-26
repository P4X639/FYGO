"""Validation réelle par Open WebUI des lots A et B de la V0.8 et de « FYGO s'explique lui-même ».

Se connecte avec le compte technique de test (chat/owui_session.py ; jamais le mot de passe du propriétaire) et passe par
l'API d'Open WebUI comme le navigateur : Open WebUI → adaptateur → RAG / assistant FYGO. → var/v08-ui-validation.json
  1. point d'entrée : modèle par défaut annoncé par Open WebUI, entrées visibles par le compte, ordre du sélecteur ;
  2. la question exacte du propriétaire, par FYGO Assistant et par FYGO RAG : commandes attendues, aucune commande de
     suppression dans la procédure, renvois vers fygo-docs, **chaque lien ouvert et comparé à l'extrait en base** ;
  3. les 12 questions d'administration (evals/fygo_docs.json), assistant et RAG ;
  4. choix automatique des bases sur des questions d'autres bases, choix manuel (`@base`, entrée « une base ») ;
  5. assistant sur des tâches existantes (base documentaire, skill, catalogue) : non-régression.
Usage (hors bac à sable, services lancés, compte de test créé) : python3 -m chat.validate_v08
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

from chat.eval_fygo_docs import QS, score
from chat.owui_session import UI, signout, token
from fygo.system import System

ROOT = Path(__file__).resolve().parent.parent
EXACT = "Comment ajouter une nouvelle base documentaire pour le RAG ?"
LINK = re.compile(r"\[([a-z0-9_-]+) · ([^\]#]+?) #\d+/\d+\]\((http://127\.0\.0\.1:\d+/extrait/(\d+)\?s=[0-9a-f]+[^)]*)\)")
AUTO = [("Comment fonctionne une compréhension de liste en Python ?", "python-docs"),
        ("Quelle option de llama-server fixe le nombre de couches placées sur le GPU ?", "inference-locale"),
        ("Que propose la méthode LoRA et quel gain mesure-t-elle ?", "ia-recherche")]


def ask(model: str, question: str) -> tuple[str, float]:
    req = urllib.request.Request(UI + "/api/chat/completions", json.dumps({"model": model, "stream": False,
                                 "messages": [{"role": "user", "content": question}]}).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + token()})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)["choices"][0]["message"]["content"], round(time.time() - t0, 1)


def get(path: str):
    req = urllib.request.Request(UI + path, headers={"Authorization": "Bearer " + token()})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def body(text: str) -> str:
    """Réponse du modèle, sans le pied ajouté par FYGO (sources, choix, actions)."""
    return re.split(r"\n---\n", text)[0]


def links_faithful(s: System, text: str) -> dict:
    """Chaque lien d'extrait est ouvert ; son contenu doit être l'extrait en base, de la base et du document annoncés."""
    out = {"liens": 0, "fideles": 0, "ecarts": []}
    for kb, doc, url, cid in {m.groups() for m in LINK.finditer(text)}:
        out["liens"] += 1
        row = s.store.rows("SELECT c.kb, c.text, d.name FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.id=?", (int(cid),))
        try:
            page = html.unescape(urllib.request.urlopen(url, timeout=30).read().decode())
        except Exception as e:
            out["ecarts"].append(f"{cid} : {e}")
            continue
        ok = bool(row) and row[0]["kb"] == kb and row[0]["name"] == doc.strip() and row[0]["text"].strip()[:120] in page
        out["fideles"] += ok
        if not ok:
            out["ecarts"].append(cid)
    return out


def main() -> int:
    s, res, t0 = System(), {}, time.time()
    log = lambda *a: print(*a, file=sys.stderr, flush=True)
    me = get("/api/v1/auths/")
    conf = get("/api/config")
    models = get("/api/models")["data"]
    visible = [m["id"] for m in models if not ((m.get("info") or {}).get("meta") or {}).get("hidden")]
    res["compte"] = {"role": me["role"], "administrateur": me["role"] == "admin"}
    res["point_entree"] = {"modele_par_defaut": conf.get("default_models"), "visibles": visible,
                           "premier": visible[0] if visible else None,
                           "ok": conf.get("default_models") == "fygo-assistant" and bool(visible) and visible[0] == "fygo-assistant"}
    log("point d'entrée :", res["point_entree"])

    exact = {}
    for model in ("fygo-assistant", "fygo-rag"):
        text, sec = ask(model, EXACT)
        b = body(text)
        exact[model] = {"s": sec, "commandes": {c: c in b for c in ("kb create", "kb add", "kb docs")},
                        "suppression_dans_procedure": bool(re.search(r"kb (drop|remove)", b)) and not re.search(r"(?i)supprim|retir", b),
                        "renvoi_fygo_docs": "fygo-docs ·" in text, "administration_citee": "ADMINISTRATION.md" in text,
                        "liens": links_faithful(s, text), "reponse": text}
        e = exact[model]
        e["ok"] = all(e["commandes"].values()) and not e["suppression_dans_procedure"] and e["renvoi_fygo_docs"] \
            and e["administration_citee"] and e["liens"]["liens"] > 0 and e["liens"]["fideles"] == e["liens"]["liens"]
        log(f"question exacte · {model} : {'OK' if e['ok'] else 'KO'} ({sec} s, liens {e['liens']['fideles']}/{e['liens']['liens']})")
    res["question_exacte"] = exact

    rows = []
    for model in ("fygo-assistant", "fygo-rag"):
        for q in QS:
            text, sec = ask(model, q["q"])
            sc = score(text, q)
            rows.append({"modele": model, "q": q["q"], "s": sec, **sc, "reponse": text[-1500:]})
            log(f"{model:15} {'OK' if sc['ok'] else 'KO'} {sec:5}s {q['q'][:70]}")
    res["administration"] = {m: {"ok": sum(r["ok"] for r in rows if r["modele"] == m), "sur": len(QS),
                                 "s_median": sorted(r["s"] for r in rows if r["modele"] == m)[len(QS) // 2]} for m in ("fygo-assistant", "fygo-rag")}
    res["administration_detail"] = rows

    auto = []
    for q, kb in AUTO:
        text, sec = ask("fygo-rag", q)
        line = re.search(r"\*\*Choix des bases\*\* : ([^\n]+)", text)
        kept = (line.group(1).split(";")[0] if line else "")
        auto.append({"q": q, "attendue": kb, "s": sec, "retenue": kb in kept, "sources_de_la_base": f"{kb} ·" in text,
                     "fygo_docs_retenue": "fygo-docs" in kept, "choix": line.group(1) if line else None})
    for q, model, kb in (("@python-docs À quoi sert functools.lru_cache et comment vider son cache ?", "fygo-rag", "python-docs"),
                         ("À quoi sert functools.lru_cache et comment vider son cache ?", "fygo-rag:python-docs", "python-docs")):
        text, sec = ask(model, q)
        foreign = {m.group(1) for m in LINK.finditer(text)} - {kb}
        auto.append({"q": q, "modele": model, "attendue": kb, "s": sec, "manuel": True, "sources_de_la_base": f"{kb} ·" in text,
                     "autres_bases_citees": sorted(foreign), "retenue": not foreign and f"{kb} ·" in text})
    res["selection_bases"] = {"ok": sum(a["retenue"] and a["sources_de_la_base"] for a in auto), "sur": len(auto), "detail": auto}
    log("sélection des bases :", res["selection_bases"]["ok"], "/", len(auto))

    tasks = [("Cherche dans la base python-docs comment vider le cache de functools.lru_cache.", ["cache_clear", "python-docs ·"]),
             ("Anonymise ce texte : écrire à jeanne.martin@example.org ou au 06 12 34 56 78.", ["anonymisation"]),
             ("Quels skills sont disponibles ?", ["anonymisation", "fygo_catalogue"])]
    reg = []
    for q, keys in tasks:
        text, sec = ask("fygo-assistant", q)
        reg.append({"q": q, "s": sec, "ok": all(k in text for k in keys), "fuite_jeanne": "jeanne.martin@example.org" in body(text) and "Anonymise" in q,
                    "reponse": text[-1200:]})
    res["assistant_non_regression"] = {"ok": sum(r["ok"] and not r["fuite_jeanne"] for r in reg), "sur": len(reg), "detail": reg}
    log("assistant, non-régression :", res["assistant_non_regression"]["ok"], "/", len(reg))

    res["duree_s"] = round(time.time() - t0)
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "voie": "Open WebUI (API, compte de test rôle user) → adaptateur", **res}
    (ROOT / "var" / "v08-ui-validation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    signout()
    print(json.dumps({k: v for k, v in res.items() if k not in ("administration_detail",)} | {
        "question_exacte": {m: {k: v for k, v in e.items() if k != "reponse"} for m, e in exact.items()},
        "selection_bases": {k: v for k, v in res["selection_bases"].items() if k != "detail"},
        "assistant_non_regression": {k: v for k, v in res["assistant_non_regression"].items() if k != "detail"}}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
