"""FYGO Adaptation : registre des adaptateurs LoRA (spécialisation des modèles locaux).

Un adaptateur est entraîné hors du noyau (`adapt/train_lora.py`, environnement isolé), converti au format GGUF,
puis inscrit ici avec son modèle de base, son jeu de données, sa licence, ses mesures et sa compatibilité.
Activé, il peut être chargé par llama-server (`--lora`) ; désactivé, il reste au registre sans être servi.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS adapters(
  name TEXT PRIMARY KEY, version TEXT NOT NULL, base_model TEXT NOT NULL, specialty TEXT NOT NULL, dataset TEXT NOT NULL,
  license TEXT NOT NULL, method TEXT NOT NULL, path TEXT NOT NULL, gguf TEXT NOT NULL DEFAULT '', sha256 TEXT NOT NULL DEFAULT '',
  metrics TEXT NOT NULL DEFAULT '{}', compatibility TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
"""


class AdapterError(Exception):
    pass


class Adapters:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        with store.lock:
            store.db.executescript(SCHEMA)

    def register(self, name: str, path: str, *, base_model: str, specialty: str, dataset: str, license: str, version: str = "1",
                 method: str = "LoRA (PEFT)", gguf: str = "", compatibility: str = "") -> dict:
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,60}", name):
            raise AdapterError("nom d'adaptateur : minuscules, chiffres, tirets, points")
        p = Path(os.path.expanduser(path)).resolve()
        if not p.exists():
            raise AdapterError(f"adaptateur introuvable : {p}")
        mfile = (p if p.is_dir() else p.parent) / "metrics.json"
        metrics = json.loads(mfile.read_text()) if mfile.is_file() else {}
        g = Path(os.path.expanduser(gguf)).resolve() if gguf else None
        if g and not g.is_file():
            raise AdapterError(f"fichier GGUF introuvable : {g}")
        sha = hashlib.sha256(g.read_bytes()).hexdigest() if g else ""
        self.store.execute(
            "INSERT INTO adapters(name, version, base_model, specialty, dataset, license, method, path, gguf, sha256, metrics, compatibility, enabled, created) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0,?) ON CONFLICT(name) DO UPDATE SET version=excluded.version, base_model=excluded.base_model, "
            "specialty=excluded.specialty, dataset=excluded.dataset, license=excluded.license, method=excluded.method, path=excluded.path, gguf=excluded.gguf, "
            "sha256=excluded.sha256, metrics=excluded.metrics, compatibility=excluded.compatibility",
            (name, version, base_model, specialty, dataset, license, method, str(p), str(g or ""), sha,
             json.dumps({k: v for k, v in metrics.items() if not k.startswith("samples")}, ensure_ascii=False), compatibility, time.time()))
        self.store.event("adapter_registered", {"name": name, "version": version, "base_model": base_model}, actor="adaptation")
        return self.get(name)

    def get(self, name: str) -> dict:
        r = self.store.rows("SELECT * FROM adapters WHERE name=?", (name,))
        if not r:
            raise AdapterError(f"adaptateur inconnu : {name}")
        return dict(r[0], metrics=json.loads(r[0]["metrics"]), enabled=bool(r[0]["enabled"]))

    def list(self) -> list[dict]:
        return [self.get(r["name"]) for r in self.store.rows("SELECT name FROM adapters ORDER BY name")]

    def set_enabled(self, name: str, on: bool) -> dict:
        a = self.get(name)
        if on and not a["gguf"]:
            raise AdapterError("un adaptateur sans fichier GGUF ne peut pas être servi par llama-server")
        self.store.execute("UPDATE adapters SET enabled=? WHERE name=?", (int(on), name))
        self.store.event("adapter_state", {"name": name, "enabled": on}, actor="propriétaire")
        return self.get(name)

    def enabled_for(self, base_model: str) -> list[dict]:
        return [a for a in self.list() if a["enabled"] and a["base_model"] == base_model]
