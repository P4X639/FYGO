"""Requête bilingue pour le RAG — option EXPÉRIMENTALE, désactivée par défaut (ADR-066, ADR-067).

Activée (`[knowledge.bilingual] enabled = true`, ou `knowledge.search(..., bilingual=True)`), une question en français est
traduite en anglais par le modèle local ; la recherche de production est faite sur les deux formulations, les deux
classements sont fusionnés par rangs réciproques (RRF) et les premiers sont reclassés avec la question d'origine.
Mesuré (docs/BENCHMARKS.md, 18/11) : recall@6 v2 95 → 104/120, v1 inchangé ; citations porteuses en hausse.

Garanties :
- désactivée : `knowledge.search` suit exactement le chemin d'avant (aucun appel ici) ;
- traduction seulement si la question est détectée en français (sans dépendance ; le doute vaut français) ;
- une seule traduction à la fois par processus (un emplacement par modèle dans le routeur) : une demande concurrente
  revient tout de suite au mode classique au lieu d'attendre le délai ;
- délai maximal sur l'opération complète (2 s par défaut : vérification d'état + traduction) ; modèle déchargé, en
  veille, absent ou occupé → retour immédiat à la recherche classique, sans charger de modèle ;
- génération en flux : à l'abandon (délai dépassé) la connexion est fermée et le serveur arrête la génération ;
- cache SQLite persistant (fichier 0600) : clé = empreinte de (version du cache, version du prompt, modèle, effort,
  question normalisée) ; la question elle-même n'est pas stockée ; invalidation : `fygo kb bilingual clear|purge` ;
- journal (`events`, type `kb_bilingual`) : activation, résultat (cache, traduite, inutile, repli + motif), durées,
  empreinte courte et longueur de la question — jamais son texte ni sa traduction.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import sqlite3
import threading
import time
import unicodedata
import urllib.error
import urllib.request

PROMPT_VERSION = 1
PROMPT = ("Translate the user's question into English for a documentation search. Keep technical terms, names, commands "
          "and identifiers unchanged. If it is already in English, return it unchanged. Reply with the translated question only.")

FR = set("le la les des du de un une est sont quel quelle quels quelles comment pourquoi combien où que qui quoi dans pour sur "
         "avec par il elle ils elles on au aux ce cette ces se ne pas plus peut faut fait être avoir entre selon lors depuis "
         "chaque leur leurs son sa ses mon ma mes notre nos votre vos et ou donc mais si quand lequel laquelle lesquels "
         "utilisé utilisée utilise permet obtient".split())
EN = set("the is are was were what which how why does do did of in to for with by on and can a an it this that these those "
         "when where who whom whose from into than be been has have had use used using between per each their its "
         "should would could much many".split())
ACCENTS = re.compile(r"[éèêëàâùûüçôîïœæ]")
ELISION = re.compile(r"\b(?:l|d|qu|s|c|n|j|m|t|jusqu|lorsqu|puisqu)['’]\w", re.I)


def detect(q: str) -> str:
    """"fr" ou "en". Le doute vaut "fr" : traduire pour rien coûte du temps, ne pas traduire coûte du rappel."""
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", q.lower())
    fr = sum(w in FR for w in words) + 2 * len(ELISION.findall(q)) + (2 if ACCENTS.search(q.lower()) else 0)
    en = sum(w in EN for w in words)
    return "en" if en > fr else "fr"


def normalize(q: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", q)).strip()


def fingerprint(q: str) -> str:
    """Empreinte courte pour le journal (corrélation sans contenu)."""
    return hashlib.sha256(normalize(q).encode()).hexdigest()[:12]


class Bilingual:
    def __init__(self, cfg, store=None, cache_path=None):
        g = lambda k, d: cfg.get(f"knowledge.bilingual.{k}", d)
        self.cfg, self.store = cfg, store
        self.model, self.effort = g("model", "gpt-oss-20b"), g("effort", "low")
        self.timeout = float(g("timeout_s", 2.0))
        self.version = int(g("cache_version", 1))
        self.max_tokens = int(g("max_tokens", 512))
        self.endpoint = g("endpoint", "local")
        self.path = cache_path or cfg.data_dir / "bilingual-cache.sqlite"
        self._lock = threading.Lock()
        self._inflight = threading.Lock()
        self._db = None
        self._announced = False

    # --- cache ---------------------------------------------------------------------------
    def _conn(self):
        if self._db is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.path.exists()
            self._db = sqlite3.connect(self.path, timeout=1, check_same_thread=False)
            if new:
                os.chmod(self.path, 0o600)
            self._db.execute("CREATE TABLE IF NOT EXISTS t (cle TEXT PRIMARY KEY, en TEXT NOT NULL, version INT NOT NULL, "
                             "prompt INT NOT NULL, modele TEXT NOT NULL, effort TEXT NOT NULL, ms REAL, cree REAL NOT NULL, "
                             "lectures INT NOT NULL DEFAULT 0)")
        return self._db

    def key(self, q: str) -> str:
        return hashlib.sha256(f"{self.version}|{PROMPT_VERSION}|{self.model}|{self.effort}|{normalize(q)}".encode()).hexdigest()

    def cached(self, q: str) -> str | None:
        with self._lock:
            db = self._conn()
            row = db.execute("SELECT en FROM t WHERE cle=?", (self.key(q),)).fetchone()
            if row:
                db.execute("UPDATE t SET lectures=lectures+1 WHERE cle=?", (self.key(q),))
                db.commit()
            return row[0] if row else None

    def remember(self, q: str, en: str, ms: float) -> None:
        with self._lock:
            db = self._conn()
            db.execute("INSERT OR REPLACE INTO t (cle,en,version,prompt,modele,effort,ms,cree) VALUES (?,?,?,?,?,?,?,?)",
                       (self.key(q), en, self.version, PROMPT_VERSION, self.model, self.effort, ms, time.time()))
            db.commit()

    def stats(self) -> dict:
        if self._db is None and not self.path.exists():      # V0.22 : une consultation ne crée pas le fichier de cache
            return {"fichier": str(self.path), "entrees": 0, "entrees_courantes": 0, "obsoletes": 0, "lectures_cache": 0,
                    "version": self.version, "prompt": PROMPT_VERSION, "modele": self.model, "effort": self.effort, "absent": True}
        with self._lock:
            db = self._conn()
            cur = db.execute("SELECT COUNT(*), COALESCE(SUM(lectures),0) FROM t WHERE version=? AND prompt=? AND modele=? AND effort=?",
                             (self.version, PROMPT_VERSION, self.model, self.effort)).fetchone()
            total = db.execute("SELECT COUNT(*) FROM t").fetchone()[0]
        return {"fichier": str(self.path), "entrees": total, "entrees_courantes": cur[0], "obsoletes": total - cur[0],
                "lectures_cache": cur[1], "version": self.version, "prompt": PROMPT_VERSION, "modele": self.model, "effort": self.effort}

    def close(self) -> None:
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    def clear(self) -> int:
        with self._lock:
            n = self._conn().execute("DELETE FROM t").rowcount
            self._db.commit()
        return n

    def purge(self) -> int:
        """Supprime les entrées d'une autre version (cache, prompt), d'un autre modèle ou d'un autre effort."""
        with self._lock:
            n = self._conn().execute("DELETE FROM t WHERE NOT (version=? AND prompt=? AND modele=? AND effort=?)",
                                     (self.version, PROMPT_VERSION, self.model, self.effort)).rowcount
            self._db.commit()
        return n

    # --- traduction ----------------------------------------------------------------------
    def _request(self, path, payload, timeout, stream=False):
        base, key = self.cfg.endpoint(self.endpoint)          # clé gardée en mémoire, jamais journalisée
        root = base.rstrip("/").removesuffix("/v1")
        headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
        req = urllib.request.Request(root + path, data=json.dumps(payload).encode() if payload is not None else None,
                                     headers=headers, method="POST" if payload is not None else "GET")
        return urllib.request.urlopen(req, timeout=max(0.05, timeout))

    def availability(self, deadline: float) -> str | None:
        """None si le modèle est chargé et libre ; sinon le motif du repli. Ne déclenche aucun chargement."""
        with self._request("/models", None, deadline - time.time()) as r:
            models = {m["id"]: m.get("status", {}).get("value") for m in json.load(r).get("data", [])}
        state = models.get(self.model, "absent")
        if state != "loaded":
            return f"modèle {state}"
        with self._request(f"/slots?model={self.model}", None, deadline - time.time()) as r:
            slots = json.load(r)
        if slots and all(s.get("is_processing") for s in slots):
            return "modèle occupé"
        return None

    def _generate(self, q: str, deadline: float) -> str:
        payload = {"model": self.model, "temperature": 0, "max_tokens": self.max_tokens, "stream": True,
                   "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": q}]}
        if self.effort:
            payload["chat_template_kwargs"] = {"reasoning_effort": self.effort}
        out = []
        r = self._request("/v1/chat/completions", payload, deadline - time.time(), stream=True)
        try:
            while True:
                left = deadline - time.time()
                if left <= 0:
                    raise TimeoutError
                sock = getattr(getattr(getattr(r, "fp", None), "raw", None), "_sock", None)
                if sock is not None:
                    sock.settimeout(left)
                line = r.readline()
                if not line:
                    break
                line = line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                delta = (json.loads(data).get("choices") or [{}])[0].get("delta") or {}
                out.append(delta.get("content") or "")
        finally:
            r.close()                                     # abandon : la connexion fermée arrête la génération côté serveur
        return "".join(out).strip().strip('"').strip()

    def translate(self, q: str) -> dict:
        """{"en": str | None, "source": cache | traduite | repli, "motif"?, "ms"} — ms = opération complète."""
        t0 = time.time()
        deadline = t0 + self.timeout
        ms = lambda: round((time.time() - t0) * 1000, 1)
        try:
            hit = self.cached(q)
        except sqlite3.Error:
            hit = None                                    # cache illisible : on continue sans lui
        if hit is not None:
            return {"en": hit, "source": "cache", "ms": ms()}
        # une traduction à la fois par processus : le routeur n'a qu'un emplacement par modèle, une seconde demande
        # attendrait derrière la première jusqu'au délai (mesuré : 7 replis sur 8 après 2 s) ; elle repart tout de suite
        if not self._inflight.acquire(blocking=False):
            return {"en": None, "source": "repli", "motif": "traduction en cours", "ms": ms()}
        try:
            why = self.availability(deadline)
            if why:
                return {"en": None, "source": "repli", "motif": why, "ms": ms()}
            en = self._generate(q, deadline)
        except (TimeoutError, socket.timeout):
            return {"en": None, "source": "repli", "motif": "délai dépassé", "ms": ms()}
        except urllib.error.HTTPError as e:
            return {"en": None, "source": "repli", "motif": f"HTTP {e.code}", "ms": ms()}
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
            motif = "délai dépassé" if "timed out" in str(e) else f"indisponible ({type(e).__name__})"
            return {"en": None, "source": "repli", "motif": motif, "ms": ms()}
        finally:
            self._inflight.release()
        if not en or len(en) > 4 * len(q) + 40:
            return {"en": None, "source": "repli", "motif": "traduction invalide", "ms": ms()}
        total = ms()
        try:
            self.remember(q, en, total)
        except sqlite3.Error:
            pass
        return {"en": en, "source": "traduite", "ms": total}

    # --- journal -------------------------------------------------------------------------
    def journal(self, since_s: float = 7 * 86400) -> dict:
        """Synthèse des événements kb_bilingual récents : résultats, motifs de repli, durées de traduction."""
        if self.store is None:
            return {}
        rows = [json.loads(r["data"]) for r in self.store.rows(
            "SELECT data FROM events WHERE kind='kb_bilingual' AND ts>=? ORDER BY id", (time.time() - since_s,))]
        res = [r for r in rows if "resultat" in r]
        count = lambda key: {v: sum(r.get(key) == v for r in res) for v in sorted({r.get(key) for r in res if r.get(key)})}
        ms = sorted(r["trad_ms"] for r in res if r.get("resultat") == "traduite")
        return {"jours": round(since_s / 86400, 1), "activations": sum(r.get("etape") == "activation" for r in rows),
                "recherches": len(res), "resultats": count("resultat"), "motifs_de_repli": count("motif"),
                "part_repli": round(sum(r["resultat"] == "repli" for r in res) / len(res), 3) if res else None,
                "traduction_ms_mediane": ms[len(ms) // 2] if ms else None, "traduction_ms_max": ms[-1] if ms else None}

    def log(self, q: str, info: dict, origin: str) -> None:
        if self.store is None:
            return
        try:
            if not self._announced:
                self.store.event("kb_bilingual", {"etape": "activation", "origine": origin, "modele": self.model,
                                                  "effort": self.effort, "delai_s": self.timeout, "version": self.version}, actor="knowledge")
                self._announced = True
            self.store.event("kb_bilingual", {"q": fingerprint(q), "longueur": len(q), **info}, actor="knowledge")
        except Exception:                                 # le journal ne doit jamais casser une recherche
            pass
