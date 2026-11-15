"""Persistance SQLite unique : journal d'événements, missions, mémoire, mesures, expériences."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL,
  mission_id INTEGER, actor TEXT, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_mission ON events(mission_id);
CREATE TABLE IF NOT EXISTS missions(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, goal TEXT NOT NULL,
  status TEXT NOT NULL, result TEXT);
CREATE TABLE IF NOT EXISTS memories(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL,
  text TEXT NOT NULL, meta TEXT NOT NULL DEFAULT '{}', embedding BLOB);
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(text, content='memories', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
  INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, text) VALUES('delete', old.id, old.text); END;
CREATE TABLE IF NOT EXISTS model_scores(
  model TEXT NOT NULL, category TEXT NOT NULL, score REAL NOT NULL, n INTEGER NOT NULL,
  tps REAL, ts REAL NOT NULL, suite TEXT NOT NULL, PRIMARY KEY(model, category, suite));
CREATE TABLE IF NOT EXISTS bench(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, model TEXT, backend TEXT,
  test TEXT, value REAL, unit TEXT, meta TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS experiments(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, ts REAL NOT NULL, status TEXT NOT NULL,
  hypothesis TEXT, baseline TEXT, candidate TEXT, verdict TEXT);
"""


class Store:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.executescript(SCHEMA)

    def execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self.lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur

    def rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    # --- journal -------------------------------------------------------------------
    def event(self, kind: str, data: dict, mission_id: int | None = None, actor: str = "") -> int:
        return self.execute(
            "INSERT INTO events(ts,kind,mission_id,actor,data) VALUES(?,?,?,?,?)",
            (time.time(), kind, mission_id, actor, json.dumps(data, ensure_ascii=False, default=str)),
        ).lastrowid

    def events(self, mission_id: int | None = None, limit: int = 200) -> list[dict]:
        if mission_id is None:
            rows = self.rows("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
        else:
            rows = self.rows("SELECT * FROM events WHERE mission_id=? ORDER BY id DESC LIMIT ?", (mission_id, limit))
        for r in rows:
            r["data"] = json.loads(r["data"])
        return rows

    # --- missions ------------------------------------------------------------------
    def mission_create(self, goal: str) -> int:
        return self.execute("INSERT INTO missions(ts,goal,status) VALUES(?,?,?)", (time.time(), goal, "running")).lastrowid

    def mission_finish(self, mid: int, status: str, result: str) -> None:
        self.execute("UPDATE missions SET status=?, result=? WHERE id=?", (status, result, mid))

    # --- mesures -------------------------------------------------------------------
    def score_set(self, model: str, category: str, score: float, n: int, tps: float | None, suite: str) -> None:
        self.execute(
            "INSERT OR REPLACE INTO model_scores(model,category,score,n,tps,ts,suite) VALUES(?,?,?,?,?,?,?)",
            (model, category, score, n, tps, time.time(), suite),
        )

    def scores(self) -> dict[str, dict[str, dict]]:
        out: dict = {}
        for r in self.rows("SELECT * FROM model_scores ORDER BY ts"):
            out.setdefault(r["model"], {})[r["category"]] = r
        return out

    def bench_add(self, model: str, backend: str, test: str, value: float, unit: str, meta: dict | None = None) -> None:
        self.execute(
            "INSERT INTO bench(ts,model,backend,test,value,unit,meta) VALUES(?,?,?,?,?,?,?)",
            (time.time(), model, backend, test, value, unit, json.dumps(meta or {})),
        )
