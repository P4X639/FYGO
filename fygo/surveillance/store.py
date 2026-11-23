"""Stockage de la surveillance (V0.18) : var/surveillance.db, distinct de fygo.db et d'intel.db.

On ne recopie pas journald : seuls les métadonnées, les mesures et les événements regroupés (empreinte, nombre
d'occurrences, première et dernière apparition, référence vers le journal source) sont conservés.

Rétention (réglable dans [surveillance] de fygo.toml) :
- mesures brutes : 8 jours ; agrégats horaires (min / moyenne / max) : 35 jours ;
- événements regroupés : 30 jours après leur dernière apparition ; incidents résolus : 90 jours ;
- exécutions du collecteur : 35 jours ; redémarrages et déploiements : 90 jours ;
- plafond de taille (64 Mio par défaut) : au-delà, les mesures brutes les plus anciennes sont supprimées d'abord.
Une absence de mesure n'est jamais écrite comme 0 : il n'y a simplement pas de ligne.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, ts REAL NOT NULL, duree_s REAL, cpu_s REAL, rss_kio INTEGER,
  ecritures INTEGER, controles INTEGER, anomalies INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS mesures(metrique TEXT NOT NULL, ts REAL NOT NULL, valeur REAL NOT NULL, PRIMARY KEY(metrique, ts))
  WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mesures_h(metrique TEXT NOT NULL, heure INTEGER NOT NULL, n INTEGER NOT NULL, mini REAL, moy REAL,
  maxi REAL, PRIMARY KEY(metrique, heure)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS controles(controle TEXT PRIMARY KEY, categorie TEXT, cible TEXT, etat TEXT, valeur TEXT,
  seuil TEXT, detail TEXT, source TEXT, impact TEXT, diagnostic TEXT, ts REAL, depuis REAL, consecutifs INTEGER,
  ok_consecutifs INTEGER);
CREATE TABLE IF NOT EXISTS incidents(id INTEGER PRIMARY KEY, controle TEXT NOT NULL, categorie TEXT, niveau TEXT NOT NULL,
  titre TEXT, ouvert REAL NOT NULL, derniere REAL NOT NULL, occurrences INTEGER NOT NULL, etat TEXT NOT NULL, resolu REAL,
  mesure TEXT, seuil TEXT, source TEXT, impact TEXT, diagnostic TEXT, contexte TEXT, notifie INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS incidents_etat ON incidents(etat, controle);
CREATE TABLE IF NOT EXISTS evenements(id INTEGER PRIMARY KEY, empreinte TEXT UNIQUE NOT NULL, source TEXT, service TEXT,
  gravite TEXT, message TEXT, premiere REAL, derniere REAL, occurrences INTEGER, ref TEXT);
CREATE INDEX IF NOT EXISTS evenements_derniere ON evenements(derniere);
CREATE TABLE IF NOT EXISTS deploiements(id INTEGER PRIMARY KEY, ts REAL NOT NULL, type TEXT, service TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS etat(cle TEXT PRIMARY KEY, valeur TEXT);
"""

RETENTION = {"mesures_j": 8, "agregats_j": 35, "evenements_j": 30, "incidents_j": 90, "runs_j": 35, "deploiements_j": 90,
             "taille_max_mio": 64}
DAY = 86400.0


class SurvDB:
    def __init__(self, path: str | Path, readonly: bool = False):
        self.path = Path(path)
        self.lock = threading.RLock()
        if readonly:
            if not self.path.exists():
                raise FileNotFoundError(str(self.path))
            self.db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.path.exists()
            self.db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
            if new:
                self.db.execute("PRAGMA auto_vacuum=INCREMENTAL")
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.executescript(SCHEMA)
        self.db.row_factory = sqlite3.Row

    def rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        r = self.rows(sql, args)
        return r[0] if r else None

    def execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self.lock:
            return self.db.execute(sql, args)

    def commit(self) -> None:
        with self.lock:
            self.db.commit()

    @property
    def changes(self) -> int:
        return self.db.total_changes

    # --- état persistant du collecteur (curseurs, compteurs précédents)
    def get_state(self, key: str, default=None):
        r = self.one("SELECT valeur FROM etat WHERE cle=?", (key,))
        return json.loads(r["valeur"]) if r else default

    def set_state(self, key: str, value) -> None:
        self.execute("INSERT INTO etat(cle, valeur) VALUES(?,?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur",
                     (key, json.dumps(value, ensure_ascii=False, default=str)))

    # --- mesures
    def add_measures(self, ts: float, values: dict[str, float | None]) -> int:
        n = 0
        for k, v in values.items():
            if v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:      # absente ou NaN : rien
                continue
            self.execute("INSERT OR REPLACE INTO mesures(metrique, ts, valeur) VALUES(?,?,?)", (k, ts, float(v)))
            n += 1
        return n

    def aggregate_hours(self, now: float) -> None:
        """Agrège en heures complètes les mesures brutes des 2 dernières heures closes (recalcul idempotent)."""
        cur = int(now // 3600)
        for h in (cur - 2, cur - 1):
            self.execute("INSERT OR REPLACE INTO mesures_h(metrique, heure, n, mini, moy, maxi) "
                         "SELECT metrique, ?, COUNT(*), MIN(valeur), AVG(valeur), MAX(valeur) FROM mesures "
                         "WHERE ts >= ? AND ts < ? GROUP BY metrique", (h, h * 3600, (h + 1) * 3600))

    def purge(self, now: float, ret: dict | None = None) -> dict:
        r = {**RETENTION, **(ret or {})}
        out = {}
        for table, col, key in (("mesures", "ts", "mesures_j"), ("evenements", "derniere", "evenements_j"),
                                ("runs", "ts", "runs_j"), ("deploiements", "ts", "deploiements_j")):
            out[table] = self.execute(f"DELETE FROM {table} WHERE {col} < ?", (now - r[key] * DAY,)).rowcount
        out["mesures_h"] = self.execute("DELETE FROM mesures_h WHERE heure < ?", (int((now - r["agregats_j"] * DAY) // 3600),)).rowcount
        out["incidents"] = self.execute("DELETE FROM incidents WHERE etat='résolu' AND resolu < ?",
                                        (now - r["incidents_j"] * DAY,)).rowcount
        self.commit()
        limit = r["taille_max_mio"] * 2**20
        cut = 0
        while self.size() > limit and cut < 50:                 # plafond : les mesures brutes les plus anciennes d'abord
            oldest = self.one("SELECT MIN(ts) AS t FROM mesures")
            if not oldest or oldest["t"] is None:
                break
            cut += self.execute("DELETE FROM mesures WHERE ts < ?", (oldest["t"] + DAY / 4,)).rowcount
            self.commit()
            self.execute("PRAGMA incremental_vacuum")
        if cut:
            out["plafond_mesures_supprimees"] = cut
        if sum(v for v in out.values() if isinstance(v, int)):
            self.execute("PRAGMA incremental_vacuum")
        self.commit()
        return out

    def size(self) -> int:
        p = self.db.execute("PRAGMA page_count").fetchone()[0]
        f = self.db.execute("PRAGMA freelist_count").fetchone()[0]
        return (p - f) * self.db.execute("PRAGMA page_size").fetchone()[0]

    def file_size(self) -> int:
        return sum(p.stat().st_size for p in (self.path, Path(str(self.path) + "-wal")) if p.exists())


def now() -> float:
    return time.time()
