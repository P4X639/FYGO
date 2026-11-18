#!/usr/bin/env python3
"""Requête doublée en anglais — composant EXPÉRIMENTAL (non branché sur la production, rien n'est modifié dans fygo/).

  detect(q)            langue de la question : "fr" | "en" (heuristique sans dépendance : mots outils, élisions, accents ;
                       en cas de doute → "fr", car traduire inutilement coûte du temps, ne pas traduire coûte du rappel)
  Translator           traduction anglaise par le modèle local, cache SQLite persistant, délai maximal, repli :
                       toute erreur (modèle occupé au-delà du délai, absent, en chargement si skip_cold) → None + motif
  search(kb, q, …)     recherche bilingue : question anglaise → recherche de production telle quelle ;
                       question française → classements de production (sans reclassement) de la question et de sa
                       traduction fusionnés par RRF, 24 premiers reclassés avec la question d'origine (« double-fr ») ;
                       traduction indisponible → recherche de production inchangée (repli automatique).
                       mode="en" : recherche de production sur la seule traduction (comparaison « anglais seul »).
"""
import hashlib
import json
import os
import re
import sqlite3
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPT_VERSION = 1
PROMPT = ("Translate the user's question into English for a documentation search. Keep technical terms, names, commands "
          "and identifiers unchanged. If it is already in English, return it unchanged. Reply with the translated question only.")

FR = set("le la les des du de un une est sont quel quelle quels quelles comment pourquoi combien où que qui quoi dans pour sur "
         "avec par il elle ils elles on au aux ce cette ces se ne pas plus peut faut fait être avoir entre selon lors depuis "
         "chaque leur leurs son sa ses mon ma mes notre nos votre vos et ou donc mais si quand lequel laquelle lesquels "
         "utilisé utilisée utilise permet obtient quelle".split())
EN = set("the is are was were what which how why does do did of in to for with by on and can a an it this that these those "
         "when where who whom whose from into than be been has have had use used using between per each their its "
         "should would could much many".split())
ACCENTS = re.compile(r"[éèêëàâùûüçôîïœæ]")
ELISION = re.compile(r"\b(?:l|d|qu|s|c|n|j|m|t|jusqu|lorsqu|puisqu)['’]\w", re.I)


def detect(q: str) -> str:
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", q.lower())
    fr = sum(w in FR for w in words) + 2 * len(ELISION.findall(q)) + (2 if ACCENTS.search(q.lower()) else 0)
    en = sum(w in EN for w in words)
    return "en" if en > fr else "fr"


def _norm(q: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", q)).strip()


class Translator:
    def __init__(self, cfg, model="gpt-oss-20b", effort="low", timeout=4.0, cache=None, skip_cold=False):
        self.base, self._key = cfg.endpoint("local")             # clé gardée en mémoire, jamais journalisée
        self.model, self.effort, self.timeout, self.skip_cold = model, effort, timeout, skip_cold
        path = Path(cache or os.environ.get("FYGO_TRAD_CACHE") or ROOT / "var" / "cache" / "rag-traductions.sqlite")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS t (cle TEXT PRIMARY KEY, question TEXT, en TEXT, modele TEXT, effort TEXT, "
                        "version INT, secondes REAL, cree TEXT)")

    def _cle(self, q):
        return hashlib.sha256(f"{PROMPT_VERSION}|{self.model}|{self.effort}|{_norm(q)}".encode()).hexdigest()

    def _post(self, path, payload, timeout):
        req = urllib.request.Request(self.base.rstrip("/").removesuffix("/v1") + path, data=json.dumps(payload).encode() if payload else None,
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
                                     method="POST" if payload else "GET")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def state(self) -> str:
        """État du modèle de traduction dans le routeur : loaded | unloaded | loading | sleeping | absent | injoignable."""
        try:
            for m in self._post("/models", None, 2)["data"]:
                if m["id"] == self.model:
                    return m["status"]["value"]
            return "absent"
        except (OSError, ValueError, KeyError):
            return "injoignable"

    def translate(self, q: str) -> dict:
        """{"en": texte | None, "source": cache | modele | repli, "motif": …, "ms": …}"""
        t0 = time.time()
        cle = self._cle(q)
        row = self.db.execute("SELECT en FROM t WHERE cle=?", (cle,)).fetchone()
        if row:
            return {"en": row[0], "source": "cache", "ms": round((time.time() - t0) * 1000, 1)}
        if self.skip_cold and (st := self.state()) != "loaded":
            return {"en": None, "source": "repli", "motif": f"modèle {st}", "ms": round((time.time() - t0) * 1000, 1)}
        payload = {"model": self.model, "temperature": 0, "max_tokens": 1024,
                   "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": q}]}
        if self.effort:
            payload["chat_template_kwargs"] = {"reasoning_effort": self.effort}
        try:
            d = self._post("/v1/chat/completions", payload, self.timeout)
            en = (d["choices"][0]["message"].get("content") or "").strip().strip('"').strip()
        except TimeoutError:
            return {"en": None, "source": "repli", "motif": "délai dépassé", "ms": round((time.time() - t0) * 1000, 1)}
        except urllib.error.HTTPError as e:
            return {"en": None, "source": "repli", "motif": f"HTTP {e.code}", "ms": round((time.time() - t0) * 1000, 1)}
        except (OSError, ValueError, KeyError, IndexError) as e:
            motif = "délai dépassé" if "timed out" in str(e) else f"indisponible ({type(e).__name__})"
            return {"en": None, "source": "repli", "motif": motif, "ms": round((time.time() - t0) * 1000, 1)}
        if not en or len(en) > 4 * len(q) + 40:                 # réponse vide ou délirante : on ne la garde pas
            return {"en": None, "source": "repli", "motif": "traduction invalide", "ms": round((time.time() - t0) * 1000, 1)}
        s = time.time() - t0
        self.db.execute("INSERT OR REPLACE INTO t VALUES (?,?,?,?,?,?,?,?)",
                        (cle, _norm(q), en, self.model, self.effort, PROMPT_VERSION, round(s, 3), time.strftime("%F %T")))
        self.db.commit()
        return {"en": en, "source": "modele", "ms": round(s * 1000, 1)}


def _rerank(kb, q, hits, k):
    scores = kb.brain.rerank(q, [h["text"][:2000] for h in hits]) if hits else None
    if scores:
        for h, s in zip(hits, scores):
            h["rerank"] = s
        hits = sorted(hits, key=lambda h: -h["rerank"])
    return hits[:k]


def search(kb, tr: Translator, q: str, kbs=None, k=6, mode="double", **_):
    """Retourne le même format que knowledge.search, plus "bilingue" : langue, source de la traduction, temps."""
    t0 = time.time()
    lang = detect(q)
    info = {"langue": lang}
    if lang == "en":
        info["traduction"] = "inutile"
        r = kb.search(q, kbs, k=k)
    else:
        t = tr.translate(q)
        info.update(traduction=t["source"], trad_ms=t["ms"], **({"motif": t["motif"]} if "motif" in t else {}))
        if t["en"] is None:
            r = kb.search(q, kbs, k=k)                        # repli : recherche de production inchangée
        elif mode == "en":
            r = kb.search(t["en"], kbs, k=k)
        else:
            score, keep = {}, {}
            for query in dict.fromkeys([q, t["en"]]):
                for rank, h in enumerate(kb.search(query, kbs, k=80, rerank=False)["hits"]):
                    score[h["id"]] = score.get(h["id"], 0) + 1 / (60 + rank)
                    keep[h["id"]] = h
            head = [keep[i] for i in sorted(score, key=lambda i: -score[i])[:24]]
            hits = _rerank(kb, q, head, k)
            for h in hits:
                h["cite"] = f"[{h['kb']} · {h['name']} #{h['n']}/{h['of']}]"
            r = {"hits": hits, "timings": {}, "mode": "hybrid", "kbs": kbs}
    r["timings"] = dict(r.get("timings") or {}, total_ms=round((time.time() - t0) * 1000, 1))
    r["bilingue"] = info
    return r
