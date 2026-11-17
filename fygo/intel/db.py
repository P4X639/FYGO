"""Base de la veille : var/intel.db (SQLite), séparée de la base du noyau."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, sha TEXT NOT NULL, data TEXT NOT NULL, changes TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, fp TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL,
  title TEXT NOT NULL, url TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '', summary_fr TEXT NOT NULL DEFAULT '',
  published TEXT NOT NULL DEFAULT '', first_seen REAL NOT NULL, last_seen REAL NOT NULL, seen INTEGER NOT NULL DEFAULT 1,
  domains TEXT NOT NULL DEFAULT '[]', data TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'nouveau',
  status_ts REAL, interest REAL NOT NULL DEFAULT 0, interest_parts TEXT NOT NULL DEFAULT '[]');
CREATE INDEX IF NOT EXISTS items_fp ON items(fp);
CREATE INDEX IF NOT EXISTS items_kind ON items(kind, first_seen);
CREATE TABLE IF NOT EXISTS recos(
  id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, item_uid TEXT, ts REAL NOT NULL, updated REAL NOT NULL,
  title TEXT NOT NULL, component TEXT NOT NULL, action TEXT NOT NULL, criteria TEXT NOT NULL, score REAL NOT NULL,
  coverage REAL NOT NULL, status TEXT NOT NULL DEFAULT 'proposée', status_ts REAL, risks TEXT NOT NULL DEFAULT '[]',
  rollback TEXT NOT NULL DEFAULT '', needs TEXT NOT NULL DEFAULT '[]', measured TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY, day TEXT NOT NULL, started REAL NOT NULL, ended REAL, status TEXT NOT NULL,
  trigger TEXT NOT NULL DEFAULT 'minuterie', phases TEXT NOT NULL DEFAULT '{}', errors TEXT NOT NULL DEFAULT '[]',
  synthesis TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS sources(
  name TEXT PRIMARY KEY, last_ok REAL, last_error TEXT, last_error_ts REAL, fetched INTEGER NOT NULL DEFAULT 0,
  new INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS benches(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, ended REAL, status TEXT NOT NULL, label TEXT NOT NULL, model TEXT,
  reco_id INTEGER, conditions TEXT NOT NULL DEFAULT '{}', results TEXT NOT NULL DEFAULT '{}', raw TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS journal(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL);
"""
JSON_COLS = {"data", "changes", "domains", "interest_parts", "criteria", "risks", "needs", "measured", "phases", "errors",
             "conditions", "results", "raw", "value"}


class IntelDB:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    @classmethod
    def for_config(cls, cfg) -> "IntelDB":
        return cls(cfg.data_dir / "intel.db")

    def execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur

    def rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            out = [dict(r) for r in self.db.execute(sql, args).fetchall()]
        for r in out:
            for k in JSON_COLS & r.keys():
                try:
                    r[k] = json.loads(r[k])
                except (TypeError, ValueError):
                    pass
        return out

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        r = self.rows(sql, args)
        return r[0] if r else None

    def get(self, key: str, default=None):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def set(self, key: str, value) -> None:
        self.execute("INSERT INTO settings(key, value, ts) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, ts=excluded.ts",
                     (key, json.dumps(value, ensure_ascii=False), time.time()))

    def log(self, kind: str, data: dict) -> None:
        self.execute("INSERT INTO journal(ts, kind, data) VALUES(?,?,?)", (time.time(), kind, json.dumps(data, ensure_ascii=False, default=str)))
