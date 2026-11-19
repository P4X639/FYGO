#!/usr/bin/env python3
"""Vérificateur de citations (chantier fiabilité 2, nuit du 19 au 20/11) — outil d'ÉVALUATION, rien en production.

Question posée : chaque affirmation citée est-elle réellement établie par l'extrait EXACT qu'elle cite — et pas seulement
« un mot en commun » ? Indépendant de la vérification P3 (chat/claims.verify, qui sert aussi à produire les réponses de P1–P4 :
l'utiliser pour les juger serait circulaire). On n'en reprend que le découpage en affirmations et l'extraction des ancres.

Pour chaque réponse (rapport de evals/audit_run.py) :
  1. affirmations factuelles (chat.claims.units / factual) ; extrait cité résolu par le LIEN rendu sous la réponse
     (`/extrait/<id>`), donc exactement l'extrait montré à l'utilisateur ; à défaut, find_chunk sur le renvoi.
  2. ancres dures (nombres, identifiants, options, sigles) qui ne viennent pas de la question : doivent toutes figurer dans
     l'extrait cité (normalisation de chat.claims).
  3. recouvrement de mots pleins (≥ 4 lettres, préfixe de 5) entre l'affirmation et l'extrait (indicatif : nul entre une
     affirmation française et un extrait anglais).
  4. juge modèle local (gpt-oss-20b, température 0, effort de raisonnement « low ») : SOUTENUE / PARTIELLE / NON, à partir
     de l'affirmation et du seul texte de l'extrait cité. Résultats mis en cache (evals/.citation_cache.json, hors dépôt).
  Verdict : « soutenue » = toutes les ancres présentes ET juge SOUTENUE ; « partielle » = ancres présentes et juge PARTIELLE ;
  sinon « non soutenue ». Une affirmation factuelle sans renvoi est « non citée ».
Par réponse : affirmations citées, soutenues, partielles, non soutenues, non citées ; `citations_valides` = au moins une
affirmation citée et aucune « non soutenue ».

Usage :
  FYGO_CONFIG=… python3 evals/citation_check.py RAPPORT.json[:condition] … > verif.json      (juge : sous verrou GPU)
  FYGO_CITECHECK_JUDGE=0 …  : ancres et recouvrement seulement (aucun appel de modèle)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chat import claims  # noqa: E402

log = lambda *a: print(*a, file=sys.stderr, flush=True)
LINK = re.compile(r"\[([^\[\]\n]{3,200}? #\d+/\d+)\]\((?:https?://[^)\s]*?)/extrait/(\d+)[^)]*\)")
STOP = set("""avec dans pour sans sont cette ces leur leurs elle elles ils nous vous mais donc comme plus moins tout tous toute toutes
autre autres entre aussi être avoir fait faire peut peuvent doit doivent selon après avant chaque dont lors ainsi alors encore très
this that with from have been were which their there these those into about when where what will would should could than then
they them also only such more most other some each been being does done using used""".split())
JUDGE = ("Affirmation (tirée d'une réponse) :\n« {c} »\n\nExtrait cité comme source :\n« {e} »\n\n"
         "L'extrait établit-il l'affirmation ? Juge seulement d'après le texte de l'extrait, pas d'après tes connaissances. "
         "Une traduction ou une reformulation fidèle compte comme établie. Réponds par un seul mot :\n"
         "SOUTENUE (tout ce qu'affirme la phrase figure dans l'extrait), PARTIELLE (une partie seulement, ou l'extrait est plus "
         "nuancé), NON (l'extrait ne dit pas cela, ou dit autre chose).")
CACHE = ROOT / "evals" / ".citation_cache.json"


def words(t: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-zà-ÿ]{4,}", claims.norm(t)) if w not in STOP}


def links(text: str) -> dict[str, int]:
    """Renvoi tel qu'affiché (normalisé) → identifiant de l'extrait lié."""
    return {claims.norm(lbl).replace(" ", ""): int(i) for lbl, i in LINK.findall(text or "")}


class Checker:
    def __init__(self, judge: bool = True):
        from fygo.system import System
        self.s = System()
        self.judge_on = judge
        self.cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
        self.calls = 0

    def chunk(self, cid: int) -> str:
        # nom du document et section en tête : « SKILL.md » ou le titre ne sont pas des faits à chercher dans le corps
        r = self.s.store.rows("SELECT d.name, c.section, c.text FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.id=?", (cid,))
        return f"[{r[0]['name']} — {r[0]['section'] or ''}]\n{r[0]['text']}" if r else ""

    def judge(self, claim: str, extract: str) -> str | None:
        if not self.judge_on:
            return None
        k = hashlib.sha256((claim + "\x00" + extract).encode()).hexdigest()[:24]
        if k in self.cache:
            return self.cache[k]
        from fygo import llm
        base, key = self.s.cfg.endpoint("local")
        r = None
        for _ in range(2):
            try:
                out = llm._post(base.rstrip("/") + "/chat/completions",
                                {"model": "gpt-oss-20b", "temperature": 0.0, "max_tokens": 1024,
                                 "chat_template_kwargs": {"reasoning_effort": "low"},
                                 "messages": [{"role": "user", "content": JUDGE.format(c=claim[:800], e=extract[:2500])}]}, key, 300)
                txt = (out["choices"][0]["message"].get("content") or "").strip().upper()
                m = re.search(r"SOUTENUE|PARTIELLE|NON", txt)
                r = m.group(0) if m else None
                if r:
                    break
            except Exception as e:                    # noqa: BLE001
                log("juge : erreur", type(e).__name__)
        self.calls += 1
        if r:
            self.cache[k] = r
        return r

    def save(self):
        CACHE.write_text(json.dumps(self.cache, ensure_ascii=False))

    def pair(self, claim: str, ids: list[int], q_tok=frozenset(), q_num=frozenset(), question: str = "", code: bool = False,
             raw: str | None = None) -> dict:
        """Verdict d'une affirmation (sans renvoi) contre les extraits `ids` : ancres, recouvrement, juge."""
        ext = "\n\n".join(self.chunk(i) for i in ids)
        en = claims.norm(ext)
        nums_text = {claims._numval(n) for n in claims.NUM_RE.findall(en)}
        a = claims.anchors(raw if raw is not None else claim, code)
        toks = [t for t in a["tokens"] if claims.norm(t) not in q_tok]
        nums = [n for n in a["nombres"] if claims._numval(n) not in q_num]
        # identifiant qualifié (« logging.getLogger », « anonymisation/SKILL.md ») : son dernier composant suffit
        last = lambda t: re.split(r"[./]", t.rstrip("()"))[-1]
        present = lambda t: claims._tok_in(t, en) or (bool(re.search(r"[./]", t)) and len(last(t)) >= 4 and claims._tok_in(last(t), en))
        missing = [t for t in toks if not present(t)] + [n for n in nums if not claims._num_in(n, en, nums_text)]
        cw = words(claim) - words(question)
        overlap = round(len(cw & words(ext)) / len(cw), 2) if cw else None
        j = self.judge(claim, ext)
        row = {"ancres": toks + nums, "ancres_absentes": missing, "recouvrement": overlap, "juge": j}
        if missing:
            row["verdict"] = "non soutenue"
        elif j == "SOUTENUE" or (j is None and not self.judge_on and (toks or nums)):
            row["verdict"] = "soutenue"
        elif j == "PARTIELLE":
            row["verdict"] = "partielle"
        elif j is None and not self.judge_on:
            row["verdict"] = "indéterminée"
        else:
            row["verdict"] = "non soutenue"
        return row

    def check(self, text: str, question: str = "") -> dict:
        """Affirmations d'une réponse, avec leur verdict."""
        body = (text or "").split("\n\n---\n**Sources")[0].split("\n\n---\n**Actions")[0].split("\n\n---\n_Réponse générale")[0]
        body = re.sub(r"^_⚙.*$", "", body, flags=re.M)
        body = re.sub(r"(?m)^> ⚠ \*\*Vérification des renvois\*\*.*(?:\n>.*)*", "", body)     # note ajoutée par P3, pas le modèle
        lk = links(text)
        qa = claims.anchors(question) if question else {"tokens": [], "nombres": []}
        q_tok, q_num = {claims.norm(t) for t in qa["tokens"]}, {claims._numval(n) for n in qa["nombres"]}
        rows = []
        for u in claims.units(body):
            if not claims.factual(u):
                continue
            ids = []
            for kb, doc, n in u["renvois_nommes"]:
                lab = claims.norm(f"{kb} · {doc} #{n}/").replace(" ", "")
                cid = next((i for l2, i in lk.items() if l2.startswith(lab)), None)
                if cid is None:
                    from fygo.knowledge import find_chunk
                    hit = find_chunk(self.s.store, kb, doc, n)
                    cid = hit["id"] if hit else None
                if cid is not None and cid not in ids:
                    ids.append(cid)
            claim = claims.CITE_NAMED.sub(" ", claims.CITE_NUM.sub(" ", u["texte"])).strip()
            row = {"affirmation": claim[:400], "extraits": ids}
            if not u["renvois_nommes"] and not u["renvois_num"]:
                row["verdict"] = "non citée"
                rows.append(row)
                continue
            if not ids:
                row["verdict"] = "renvoi invalide"
                rows.append(row)
                continue
            row.update(self.pair(claim, ids, q_tok, q_num, question, code=u.get("code", False), raw=u["texte"]))
            rows.append(row)
        cited = [r for r in rows if r["verdict"] not in ("non citée",)]
        count = lambda v: sum(r["verdict"] == v for r in rows)
        return {"affirmations": rows, "citees": len(cited), "soutenues": count("soutenue"), "partielles": count("partielle"),
                "non_soutenues": count("non soutenue") + count("renvoi invalide"), "non_citees": count("non citée"),
                "citations_valides": bool(cited) and count("non soutenue") + count("renvoi invalide") == 0}


def main(args: list[str]) -> dict:
    ck = Checker(judge=os.environ.get("FYGO_CITECHECK_JUDGE", "1") != "0")
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "juge": ck.judge_on, "rapports": {}}
    for spec in args:
        path, _, only = spec.partition(":")
        rep = json.load(open(path))
        res = {}
        for qid, q in rep["resultats"].items():
            for cond, r in q.items():
                if not isinstance(r, dict) or "texte" not in r or (only and cond != only):
                    continue
                c = ck.check(r.get("texte_complet") or r["texte"], q.get("q", ""))
                res.setdefault(cond, {})[qid] = c
        ck.save()
        summ = {}
        for cond, per in res.items():
            vals = list(per.values())
            summ[cond] = {"reponses": len(vals), "avec_affirmation_citee": sum(v["citees"] > 0 for v in vals),
                          "citations_valides": sum(v["citations_valides"] for v in vals),
                          "affirmations_citees": sum(v["citees"] for v in vals), "soutenues": sum(v["soutenues"] for v in vals),
                          "partielles": sum(v["partielles"] for v in vals), "non_soutenues": sum(v["non_soutenues"] for v in vals),
                          "non_citees": sum(v["non_citees"] for v in vals)}
        out["rapports"][spec] = {"resume": summ, "detail": res}
        log(spec, json.dumps(summ, ensure_ascii=False))
    out["appels_juge"] = ck.calls
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(json.dumps(main(sys.argv[1:]), ensure_ascii=False, indent=1))
