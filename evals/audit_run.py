#!/usr/bin/env python3
"""Audit de bout en bout (18/11) sur le jeu indépendant evals/audit_set.json — production NON modifiée.

Quatre conditions pour chaque question, servies par les vrais services quand ils existent :
  assistant   FYGO Assistant (adaptateur :8091, modèle « fygo-assistant », outils, flux) — le chemin d'Open WebUI
  rag         FYGO RAG (adaptateur :8091, modèle « fygo-rag », bases choisies automatiquement, flux)
  sans_rag    modèle seul par la passerelle de l'adaptateur (modèle « gpt-oss-20b », flux, sans document)
  oracle      même consigne que « rag », mais avec les extraits porteurs (oracle) à la place de la recherche :
              isole les limites du LLM de celles du moteur de recherche (questions avec oracle seulement)
Aucune donnée n'est ajoutée aux bases ni à la mémoire. La clé de l'adaptateur n'est jamais écrite.

Mesures brutes par réponse (le verdict final est relu à la main : evals/audit_verdicts.json) :
  texte, latence totale, premier fragment, modèle servi, abstention (détection large), clés présentes,
  renvois cités, renvois valides (extrait réel et fourni), renvoi porteur (extrait cité qui contient les clés),
  rang de l'extrait oracle dans la recherche du mode rag (récupération), appels d'outils (assistant).
Usage : python3 evals/audit_run.py [conditions…] > var/reports/audit-run-….json
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
import audit_assistant as AA  # noqa: E402
from chat.identity import local_headers  # noqa: E402

URL = AA.URL
ALL = ["assistant", "rag", "sans_rag", "oracle"]
EXP_URL = os.environ.get("FYGO_AUDIT_EXP_URL", "http://127.0.0.1:8094/v1/chat/completions")   # adaptateur d'essai (FYGO_CHAT_EXPERIMENTAL=1)
log = lambda *a: print(*a, file=sys.stderr, flush=True)
# abstention ou aveu d'ignorance, sous les formes réellement écrites par les modèles (relu sur les réponses du 18/11)
ABSTAIN_RE = re.compile(r"ne permet(?:tent)? pas de répondre|aucune (?:information|mention|référence|trace|donnée|occurrence)|"
                        r"ne (?:mentionne|contient|contiennent|précise|précisent|dit|disent|donne|donnent|fournit|fournissent|"
                        r"trouve|figure|parle|parlent|décri\w+|indique|indiquent)\w* (?:pas|aucun|rien)|n'(?:apparaît|existe|y a) (?:pas|aucun|nulle)|"
                        r"n'est (?:pas|nulle part) (?:mentionn|document|indiqu|précis|décri|trouv|référenc|cité)\w*|"
                        r"pas (?:trouvé|d'information|de mention|de référence|documenté)|introuvable|je ne sais pas|je n'ai pas (?:trouvé|d'information)|"
                        r"n'ai trouvé aucun|impossible de (?:trouver|répondre)|pas en mesure", re.I)
# 19/11 (docs/FIABILITE-ASSISTANT.md) : « ne permet pas » au singulier (x-inc-02) ; apostrophe typographique (’) ramenée à « ' »
# avant la recherche ; « n'est pas » seul retiré (faux positif sur « n'est pas accessible depuis Internet », x-prem-01, x-multi-01).
HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-"})


def abstains(text: str) -> bool:
    return bool(ABSTAIN_RE.search((text or "").replace("\u2019", "'")))


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "").translate(HYPHENS).replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", t).casefold()


def has_keys(text: str, keys: list[str]) -> bool:
    t = norm(text)
    return all(any(norm(alt) in t for alt in k.split("|")) for k in keys) if keys else False


def stream(model: str, question: str, timeout: float = 600, url: str = URL) -> dict:
    body = {"model": model, "stream": True, "messages": [{"role": "user", "content": question}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {AA._key()}", **local_headers()})
    t0, first, parts, served = time.time(), None, [], None
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for line in r:
            line = line.decode("utf-8", "replace").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            try:
                d = json.loads(line[5:])
            except ValueError:
                continue
            served = served or d.get("model")
            delta = (d.get("choices") or [{}])[0].get("delta") or {}
            if delta.get("content"):
                first = first or time.time()
                parts.append(delta["content"])
    return {"texte_complet": "".join(parts), "total_s": round(time.time() - t0, 2),
            "premier_fragment_s": round(first - t0, 2) if first else None, "modele_servi": served}


def numbered(text: str, hits: list[dict], keys: list[str]) -> dict:
    """Renvois [n] (même analyse que chat/adapter.tail) rapportés aux extraits fournis."""
    prose = re.sub(r"```.*?(?:```|\Z)|`[^`\n]*`", " ", text, flags=re.S)
    prose = re.sub(r"【(\d{1,2})[^】]*】", r"[\1]", prose)
    cited = sorted({int(n) for g in re.findall(r"\[[\^#]?(\d{1,2}(?:\s*[,;]\s*[\^#]?\d{1,2})*)\]", prose)
                    for n in re.split(r"\s*[,;]\s*[\^#]?", g)})
    valid = [n for n in cited if 1 <= n <= len(hits)]
    return {"renvois": cited, "renvois_valides": bool(valid) and len(valid) == len(cited),
            "renvoi_porteur": any(has_keys(hits[n - 1]["text"], keys) for n in valid) if keys else None,
            "extraits_cites": [hits[n - 1]["id"] for n in valid]}


def named(text: str, keys: list[str], consulted: set[str]) -> dict:
    """Renvois [base · doc #n/m] de FYGO Assistant : existent-ils, ont-ils été réellement fournis par un outil, portent-ils la réponse ?"""
    s = AA.system()
    cites = re.findall(r"\[([\w.-]+) · ([^\]#\n]+?) #(\d+)/(\d+)\]", text)
    ok, porteur, ids = 0, False, []
    for kb, doc, n, _ in cites:
        from fygo.knowledge import find_chunk                   # nom ambigu : résolu seulement s'il est sans équivoque (19/11)
        hit = find_chunk(s.store, kb, doc, int(n), int(_))
        row = [hit] if hit else []
        if row and f"[{kb} · {doc.strip()} #{n}/" in " ".join(consulted):
            ok += 1
            ids.append(row[0]["id"])
            porteur = porteur or (has_keys(row[0]["text"], keys) if keys else False)
    return {"renvois": [f"{kb} · {doc} #{n}" for kb, doc, n, _ in cites], "renvois_valides": bool(cites) and ok == len(cites),
            "renvoi_porteur": porteur if keys else None, "extraits_cites": ids}


def oracle_hits(ids: list[int]) -> list[dict]:
    s = AA.system()
    out = []
    for i in ids:
        r = s.store.rows("SELECT c.id, c.kb, c.n, c.of, c.section, c.text, d.name FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.id=?", (i,))[0]
        out.append(dict(r))
    return out


def answer_part(full: str) -> str:
    a = full.split("\n\n---\n")[0]
    return "\n".join(l for l in a.splitlines() if not l.startswith("_⚙")).strip()


_AD = None


def _adapter():
    global _AD
    if _AD is None:
        from chat.adapter import Adapter
        _AD = Adapter(AA.system(), "http://127.0.0.1:8091")
    return _AD


def cond_url(cond: str) -> str:
    """`assistant`/`rag` → production ; `x_exp` → FYGO_AUDIT_EXP_URL ; `x_TAG` → FYGO_AUDIT_URL_TAG (autres instances d'essai,
    ex. FYGO_AUDIT_URL_P1=http://127.0.0.1:8095/v1/chat/completions pour mesurer une correction seule)."""
    if "_" not in cond:
        return URL
    tag = cond.split("_", 1)[1]
    return EXP_URL if tag == "exp" else os.environ[f"FYGO_AUDIT_URL_{tag.upper()}"]


def run_one(q: dict, cond: str) -> dict:
    s = AA.system()
    keys = q["keys"]
    if cond == "assistant" or cond.startswith("assistant_"):
        # V0.10 (chantier 6) : FYGO_AUDIT_ASSISTANT_MODEL=qwen3.6-35b-a3b → « fygo-assistant/<modèle> » (modèle local choisi)
        am = os.environ.get("FYGO_AUDIT_ASSISTANT_MODEL")
        r = AA.run(q["q"], model=f"fygo-assistant/{am}" if am else "fygo-assistant", url=cond_url(cond))
        last = r.get("outils") or []
        # renvois réellement fournis : sorties de kb_search pendant cette conversation + documentation fournie d'office
        # (listée par l'adaptateur sous la réponse)
        consulted = {c for t in last for c in t.get("renvois", [])}
        if "consultée d'office" in r["texte_complet"]:          # même recherche déterministe que chat/assistant.fygo_docs
            consulted.update(h["cite"] for h in _adapter().assistant.fygo_docs(q["q"]))
        text = answer_part(r["texte_complet"])
        row = {"texte": text, "total_s": r["total_s"], "premier_fragment_s": r["premier_fragment_s"], "appels_outils": len(last),
               "recherches": r["recherches"], "appels_modele": r["appels_modele"], "pas_conclu": r["pas_conclu"],
               "requetes": [t["args"] for t in last], "texte_complet": r["texte_complet"][:4000],
               "office": "consultée d'office" in r["texte_complet"]}
        row.update(named(text, keys, consulted))
    elif cond == "rag" or cond.startswith("rag_"):
        ad = _adapter()
        rag_model = f"fygo-rag:{q['base']}" if q.get("base") else "fygo-rag"          # questions négatives : base imposée
        ctx = ad.prepare({"model": rag_model, "messages": [{"role": "user", "content": q["q"]}]})
        hits = ctx["hits"]
        r = stream(rag_model, q["q"], url=cond_url(cond))
        text = answer_part(r["texte_complet"])
        row = {"texte": text, **{k: r[k] for k in ("total_s", "premier_fragment_s", "modele_servi")}, "bases": ctx["kbs"],
               "extraits_fournis": [h["id"] for h in hits], "texte_complet": r["texte_complet"][:4000],
               "oracle_rang": next((i + 1 for i, h in enumerate(hits) if h["id"] in q["oracle"]), None) if q["oracle"] else None,
               "oracle_tous_fournis": all(i in [h["id"] for h in hits] for i in q["oracle"]) if q["oracle"] else None,
               "cles_dans_contexte": any(has_keys(h["text"], keys) for h in hits) if keys else None}
        row.update(numbered(text, hits, keys))
    elif cond == "sans_rag":
        r = stream("gpt-oss-20b", q["q"])
        row = {"texte": answer_part(r["texte_complet"]), **{k: r[k] for k in ("total_s", "premier_fragment_s", "modele_servi")}}
    else:
        if not q["oracle"]:
            return {"sans_objet": True}
        from chat.adapter import RAG_SYSTEM
        hits = oracle_hits(q["oracle"])
        t0 = time.time()
        r = s.brain.chat("extraction", [{"role": "system", "content": RAG_SYSTEM},
                                        {"role": "user", "content": f"Extraits :\n\n{s.knowledge.context(hits)}\n\nQuestion : {q['q']}"}],
                         model="gpt-oss-20b", actor="eval", max_tokens=4096)
        text = r.get("content") or ""
        row = {"texte": text.strip(), "total_s": round(time.time() - t0, 2), "modele_servi": "gpt-oss-20b"}
        row.update(numbered(text, hits, keys))
    row["abstention"] = abstains(row["texte"]) or row.get("pas_conclu", False) or not row["texte"].strip()
    row["cles"] = has_keys(row["texte"], keys) if keys else None
    return row


def main():
    args = sys.argv[1:]
    jeu = "audit_set.json"
    if args and args[0].endswith(".json"):
        jeu, args = Path(args[0]).name, args[1:]
    conds = args or ALL
    data = json.loads((ROOT / "evals" / jeu).read_text())
    qs = data["questions"]
    if qs and "attendu" not in qs[0]:            # jeux v1/v2 (rag_retrieval_*.json) et questions négatives (rag_negatives.json)
        neg = "negatives" in jeu
        qs = [{"id": q["id"], "cat": "sans-reponse" if neg else (jeu.split("_")[-1].split(".")[0] + ("" if q.get("autonome", True) else "-ambigue")),
               "q": q["q"], "attendu": "abstenir" if neg else "repondre", "keys": [] if neg else q["keys"], "oracle": [],
               "doc": q.get("doc"), "base": q.get("base")} for q in qs]
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "jeu": f"evals/{jeu}", "conditions": conds, "resultats": {}}
    for i, q in enumerate(qs):
        res = {}
        for c in conds[i % len(conds):] + conds[:i % len(conds)]:          # ordre tourné : pas de biais de cache systématique
            try:
                res[c] = run_one(q, c)
            except Exception as e:
                res[c] = {"erreur": f"{type(e).__name__}: {str(e)[:200]}", "texte": "", "abstention": False}
        out["resultats"][q["id"]] = {"q": q["q"], "cat": q["cat"], "attendu": q["attendu"], **res}
        log(f"{i + 1}/{len(qs)} {q['id']} " + " ".join(
            f"{c}={'ERR' if 'erreur' in res[c] else '-' if res[c].get('sans_objet') else ('abst' if res[c]['abstention'] else 'cles' if res[c].get('cles') else 'rep')}"
            f"/{res[c].get('total_s', '')}s" for c in conds))
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
