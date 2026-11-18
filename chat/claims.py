"""Vérification affirmation ↔ citation (correction P3 de l'audit du 18/11, EXPÉRIMENTALE).

Une référence présente dans les résultats ne suffit pas : chaque affirmation de la réponse est rapprochée du texte des
extraits qu'elle cite.

1. Découpage en affirmations : phrases, éléments de liste, lignes de tableau, blocs de code. Un renvoi isolé se rattache
   à l'affirmation qui précède. Un renvoi en fin de paragraphe couvre les phrases non citées qui le précèdent dans le
   même paragraphe.
2. Ancres dures : nombres, commandes et identifiants (code, options --x, noms avec _ . / ou chiffres), sigles. Chacune
   doit figurer dans un extrait cité, après normalisation (casse, espaces, traits d'union, virgule décimale,
   nombres écrits en toutes lettres de 0 à 20).
3. Sens : score du modèle de reclassement local (Qwen3-Reranker, multilingue) entre l'affirmation et chaque extrait cité ;
   seuil `SEUIL` étalonné sur v1 (evals/claims_calibrate.py), jamais sur les jeux d'audit ou de validation.

Une affirmation est « soutenue » si toutes ses ancres figurent dans les extraits cités ET (elle a au moins une ancre ou son
score de sens atteint le seuil). Une affirmation factuelle sans renvoi est « non citée ». Phrases sans contenu factuel
(transitions, abstention, mention « réponse générale ») : ignorées.
"""
from __future__ import annotations

import os
import re
import unicodedata

SEUIL = float(os.environ.get("FYGO_CLAIMS_SEUIL", "0.50"))
NUM_RE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])")
CITE_NUM = re.compile(r"[\[【][\^#]?(\d{1,2}(?:\s*[,;]\s*[\^#]?\d{1,2})*)[^\]】\d]*[\]】]")
CITE_NAMED = re.compile(r"[\[【]([\w.\-‑–]+) · ([^\]】#\n]+?) #(\d+)/(\d+)[\]】]")
WORDS = {"zéro": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
         "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16, "vingt": 20, "zero": 0, "one": 1, "two": 2,
         "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
         "sixteen": 16, "twenty": 20}
SKIP = re.compile(r"ne permettent pas de répondre|n'ai pas trouvé|réponse générale du modèle|aucune information|^(voici|en résumé|en bref|ainsi)\b", re.I)
STOP_CAPS = {"OK", "NB", "I", "A", "UN", "LE", "LA", "LES", "ET", "OU", "SI", "EN", "DE", "DU", "DES"}


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "")
    t = t.replace("‑", "-").replace("‐", "-").replace("–", "-").replace("−", "-").replace("­", "")
    t = t.replace(" ", " ").replace(" ", " ").replace("’", "'").replace("**", "").replace("*", "")
    return re.sub(r"\s+", " ", t).casefold()


def _tok_in(tok: str, text_norm: str) -> bool:
    """Ancre présente dans le texte normalisé. Une ancre courte (≤ 4 caractères : sigle, « TS », « SS ») doit être un mot
    entier : sinon « ts » serait trouvé dans « results » (défaut constaté le 18/11, exp-08)."""
    t = norm(tok)
    if len(t) <= 4:
        return re.search(rf"(?<![\w]){re.escape(t)}(?![\w])", text_norm) is not None
    return t in text_norm


def _numval(s: str) -> str:
    s = s.replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        return s
    return str(int(f)) if f == int(f) else str(f)


def _num_in(num: str, text_norm: str, nums_text: set[str]) -> bool:
    v = _numval(num)
    if v in nums_text:
        return True
    try:
        iv = int(float(v))
    except ValueError:
        return False
    return any(w for w, n in WORDS.items() if n == iv and re.search(rf"(?<![\w]){w}(?![\w])", text_norm))


def anchors(unit: str, code: bool = False) -> dict:
    """Ancres dures d'une affirmation (renvois retirés). Un bloc de code est entièrement une ancre (sauf la langue)."""
    u = CITE_NAMED.sub(" ", CITE_NUM.sub(" ", unit))
    if code:
        body = u.split("\n", 1)[1] if "\n" in u and re.fullmatch(r"\s*[a-z]*\s*", u.split("\n", 1)[0]) else u
        u = "`" + body.replace("`", " ").replace("\n", " ") + "`"
    u = re.sub(r"\(https?://[^)]*\)", " ", u)
    u = re.sub(r"^\s*(?:[-•*]|\d+[.)])\s+", "", u)                  # puce ou numéro de liste
    code = re.findall(r"`([^`]+)`", u)
    toks = set()
    for c in code:
        toks.update(t for t in re.split(r"[\s=,;:'\"]+", c) if len(t.strip("()[]{}<>.")) >= 3)
    rest = re.sub(r"`[^`]+`", " ", u)
    toks.update(m for m in re.findall(r"(?<![\w-])(--?[a-zA-Z][\w-]+)", rest))
    toks.update(m for m in re.findall(r"\b[\w]+(?:[_./][\w]+)+(?:\(\))?", rest) if not NUM_RE.fullmatch(m))
    toks.update(m for m in re.findall(r"\b(?=[\w-]*[A-Za-z])(?=[\w-]*\d)[\w-]{3,}\b", rest))          # Qwen3, HS256, gpt-oss-20b
    toks.update(m for m in re.findall(r"\b[A-Z]{2,}[A-Za-z]*\b", rest) if m not in STOP_CAPS)        # sigles
    nums = [n for n in NUM_RE.findall(rest) if not any(n in t for t in toks)]
    return {"tokens": sorted(t.strip("()[]{}<>.,;:") for t in toks if t.strip("()[]{}<>.,;:")), "nombres": nums}


def units(text: str) -> list[dict]:
    """Affirmations : texte, renvois portés (bruts), indice de paragraphe."""
    text = re.sub(r"\(https?://[^)]*\)", "", text or "")
    out, para = [], 0
    blocks = re.split(r"(```.*?```)", text, flags=re.S)
    for b in blocks:
        if b.startswith("```"):
            out.append({"texte": b.strip("`"), "para": para, "code": True})
            continue
        for line in b.split("\n"):
            if not line.strip():
                para += 1
                continue
            if re.fullmatch(r"\s*[|:\- ]+\s*", line) or line.strip().startswith("#") or line.strip() == "---":
                continue
            pieces = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý*`\[【(«\"])", line.strip())
            for p in pieces:
                p = p.strip()
                if not p:
                    continue
                only_cites = not CITE_NAMED.sub("", CITE_NUM.sub("", p)).strip(" .;,:")
                if only_cites and out:
                    out[-1]["texte"] += " " + p
                else:
                    out.append({"texte": p, "para": para, "code": False})
    for u in out:
        u["renvois_num"] = sorted({int(n) for g in CITE_NUM.findall(u["texte"]) for n in re.split(r"\s*[,;]\s*[\^#]?", g) if n.isdigit()})
        u["renvois_nommes"] = [(kb.replace("‑", "-").replace("–", "-"), doc.strip(), int(n)) for kb, doc, n, _ in CITE_NAMED.findall(u["texte"])]
    # un renvoi en fin de paragraphe couvre les phrases non citées qui le précèdent dans ce paragraphe
    for i in range(len(out) - 1, -1, -1):
        u = out[i]
        if u["renvois_num"] or u["renvois_nommes"]:
            j = i - 1
            while j >= 0 and out[j]["para"] == u["para"] and not (out[j]["renvois_num"] or out[j]["renvois_nommes"]) and not out[j].get("herite"):
                out[j]["herite"] = True
                out[j]["renvois_num"], out[j]["renvois_nommes"] = u["renvois_num"], u["renvois_nommes"]
                j -= 1
    return out


def factual(u: dict) -> bool:
    t = CITE_NAMED.sub(" ", CITE_NUM.sub(" ", u["texte"]))
    if SKIP.search(t.strip()):
        return False
    a = anchors(u["texte"], u.get("code", False))
    return bool(a["tokens"] or a["nombres"]) or len(re.findall(r"[A-Za-zÀ-ÿ]{3,}", t)) >= 6


def verify(text: str, resolve, rerank=None, seuil: float = SEUIL, question: str = "") -> dict:
    """`resolve(unit)` → liste des textes d'extraits cités par l'affirmation (vide : aucun renvoi valide).
    `rerank(query, docs)` → scores (facultatif ; sans lui, seules les ancres comptent).
    `question` : les ancres reprises de la question (son sujet : « l'ADR-048 », « GPTQ ») ne sont pas exigées dans l'extrait ;
    seule l'information nouvelle l'est. Une affirmation dont toutes les ancres viennent de la question est jugée sur le sens."""
    qa = anchors(question) if question else {"tokens": [], "nombres": []}
    q_tokens, q_nums = {norm(t) for t in qa["tokens"]}, {_numval(n) for n in qa["nombres"]}
    rows = []
    for u in units(text):
        if not factual(u):
            continue
        cited = resolve(u)
        a = anchors(u["texte"], u.get("code", False))
        a = {"tokens": [x for x in a["tokens"] if norm(x) not in q_tokens], "nombres": [n for n in a["nombres"] if _numval(n) not in q_nums]}
        row = {"affirmation": u["texte"][:400], "ancres": a, "renvois": u["renvois_num"] or [f"{k} · {d} #{n}" for k, d, n in u["renvois_nommes"]]}
        if not cited:
            row["statut"] = "non citée" if not row["renvois"] else "renvoi invalide"
            rows.append(row)
            continue
        joined = norm("\n".join(cited))
        nums_text = {_numval(n) for n in NUM_RE.findall(joined)}
        missing = [t for t in a["tokens"] if not _tok_in(t, joined)] + [n for n in a["nombres"] if not _num_in(n, joined, nums_text)]
        score = None
        if rerank is not None:
            q = CITE_NAMED.sub(" ", CITE_NUM.sub(" ", u["texte"])).strip()[:600]
            try:
                sc = rerank(q, [c[:2000] for c in cited]) or []
                score = round(max(sc), 4) if sc else None
            except Exception:                       # le reclassement indisponible ne doit pas bloquer : ancres seules
                score = None
        has_anchor = bool(a["tokens"] or a["nombres"])
        ok = not missing and (has_anchor or score is None or score >= seuil)
        row.update(statut="soutenue" if ok else "non soutenue", ancres_absentes=missing, score=score)
        rows.append(row)
    n = len(rows)
    ok = sum(r["statut"] == "soutenue" for r in rows)
    return {"affirmations": rows, "n": n, "soutenues": ok, "non_soutenues": sum(r["statut"] == "non soutenue" for r in rows),
            "non_citees": sum(r["statut"] == "non citée" for r in rows), "renvois_invalides": sum(r["statut"] == "renvoi invalide" for r in rows),
            "tout_soutenu": n > 0 and ok == n}


def problems(report: dict) -> list[str]:
    """Lignes à renvoyer au modèle pour une révision."""
    out = []
    for r in report["affirmations"]:
        if r["statut"] == "soutenue":
            continue
        why = {"non citée": "aucun renvoi", "renvoi invalide": "renvoi qui ne désigne aucun extrait fourni"}.get(r["statut"])
        if not why:
            why = ("éléments absents de l'extrait cité : " + ", ".join(r["ancres_absentes"][:6])) if r.get("ancres_absentes") else \
                  "l'extrait cité ne dit pas cela"
        out.append(f"- « {r['affirmation'][:240]} » → {why}")
    return out
