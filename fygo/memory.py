"""FYGO Memory : mémoire persistante hybride (plein texte FTS5 + vecteurs), fusion RRF.

Les vecteurs sont comparés par balayage complet : suffisant jusqu'à quelques dizaines de
milliers d'entrées ; au-delà, brancher sqlite-vec ou Qdrant derrière la même interface.
"""
from __future__ import annotations

import json
import math
import re
import time
from array import array

from .store import Store


def _pack(v: list[float]) -> bytes:
    return array("f", v).tobytes()


def _unpack(b: bytes) -> array:
    a = array("f")
    a.frombytes(b)
    return a


def _cos(a, b) -> float:
    if len(a) != len(b):
        return 0.0
    # math.sumprod sur des listes : mesuré 3 fois plus rapide que la boucle Python (18 µs contre 55 µs
    # par vecteur de 1 024 dimensions). Au-delà d'environ 5 000 vecteurs (≈ 100 ms), passer à un index (sqlite-vec).
    a, b = (a.tolist() if hasattr(a, "tolist") else a), (b.tolist() if hasattr(b, "tolist") else b)
    na, nb = math.sqrt(math.sumprod(a, a)), math.sqrt(math.sumprod(b, b))
    return math.sumprod(a, b) / (na * nb) if na and nb else 0.0


class Memory:
    def __init__(self, store: Store, embedder=None):
        """embedder : fonction list[str] -> list[list[float]] | None (facultative)."""
        self.store, self.embedder = store, embedder

    def add(self, kind: str, text: str, meta: dict | None = None) -> int:
        vec = None
        if self.embedder:
            got = self.embedder([text[:6000]])
            vec = _pack(got[0]) if got else None
        return self.store.execute(
            "INSERT INTO memories(ts,kind,text,meta,embedding) VALUES(?,?,?,?,?)",
            (time.time(), kind, text, json.dumps(meta or {}, ensure_ascii=False), vec),
        ).lastrowid

    def search(self, query: str, k: int = 5, kind: str | None = None) -> list[dict]:
        ranks: dict[int, float] = {}
        words = re.findall(r"\w{2,}", query.lower())[:24]
        if words:
            fts = " OR ".join(f'"{w}"' for w in words)
            rows = self.store.rows(
                "SELECT rowid AS id FROM memories_fts WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT 30", (fts,))
            for i, r in enumerate(rows):
                ranks[r["id"]] = ranks.get(r["id"], 0) + 1 / (60 + i)
        if self.embedder:
            got = self.embedder([query])
            if got:
                q = got[0]
                scored = [(_cos(q, _unpack(r["embedding"])), r["id"]) for r in
                          self.store.rows("SELECT id, embedding FROM memories WHERE embedding IS NOT NULL")]
                for i, (_, mid) in enumerate(sorted(scored, reverse=True)[:30]):
                    ranks[mid] = ranks.get(mid, 0) + 1 / (60 + i)
        out = []
        for mid, score in sorted(ranks.items(), key=lambda kv: -kv[1]):
            r = self.store.rows("SELECT id, ts, kind, text, meta FROM memories WHERE id=?", (mid,))
            if r and (kind is None or r[0]["kind"] == kind):
                r[0]["meta"] = json.loads(r[0]["meta"])
                r[0]["score"] = round(score, 5)
                out.append(r[0])
            if len(out) >= k:
                break
        return out

    def count(self) -> int:
        return self.store.rows("SELECT COUNT(*) AS n FROM memories")[0]["n"]
