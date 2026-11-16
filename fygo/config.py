"""Chargement de la configuration (fygo.toml)."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Model:
    name: str
    endpoint: str = "local"
    file: str = ""
    ctx: int = 8192
    capabilities: list = field(default_factory=lambda: ["chat"])
    prior: float = 0.5
    cost: float = 1.0
    license: str = ""
    source: str = ""
    profiles: list = field(default_factory=list)  # vide = tous les profils
    extra: dict = field(default_factory=dict)
    price_in: float = 0.0     # euros par million de jetons d'entrée (modèles distants)
    price_out: float = 0.0    # euros par million de jetons générés


class Config:
    def __init__(self, path: str | os.PathLike | None = None, overrides: dict | None = None):
        self.file = Path(path or os.environ.get("FYGO_CONFIG") or ROOT / "fygo.toml")
        self.raw = tomllib.loads(self.file.read_text()) if self.file.exists() else {}
        for dotted, value in (overrides or {}).items():
            node = self.raw
            *parents, leaf = dotted.split(".")
            for p in parents:
                node = node.setdefault(p, {})
            node[leaf] = value
        self.base = self.file.parent if self.file.exists() else ROOT

    def get(self, dotted: str, default=None):
        node = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def path(self, key: str, default: str) -> Path:
        env = os.environ.get(f"FYGO_{key.upper()}")  # ex. FYGO_LLAMA_BIN pour comparer deux builds
        p = Path(os.path.expanduser(env or str(self.get(f"paths.{key}", default))))
        return p if p.is_absolute() else (self.base / p)

    @property
    def data_dir(self) -> Path:
        d = self.path("data", "var")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def workspace(self) -> Path:
        d = self.data_dir / "workspace"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def db_path(self) -> Path:
        return self.data_dir / "fygo.db"

    @property
    def profile(self) -> str:
        return os.environ.get("FYGO_PROFILE") or self.get("llm_server.profile", "cpu")

    def models(self) -> dict[str, Model]:
        out = {}
        for name, spec in (self.get("models", {}) or {}).items():
            known = {k: v for k, v in spec.items() if k in Model.__dataclass_fields__}
            out[name] = Model(name=name, **known)
        return out

    def key_file(self, name: str) -> Path | None:
        # FYGO_KEY_FILE_<NOM> : permet à un clone d'expérience d'utiliser le service du dépôt principal
        f = os.environ.get(f"FYGO_KEY_FILE_{name.upper()}") or (self.get(f"endpoints.{name}", {}) or {}).get("api_key_file")
        if not f:
            return None
        p = Path(os.path.expanduser(f))
        return p if p.is_absolute() else self.base / p

    def endpoint(self, name: str) -> tuple[str, str | None]:
        ep = self.get(f"endpoints.{name}", {}) or {}
        key = os.environ.get(ep["api_key_env"]) if ep.get("api_key_env") else None
        if not key and ep.get("api_key_file"):
            f = self.key_file(name)
            key = f.read_text().strip() if f and f.exists() else None
        return ep.get("base_url", "http://127.0.0.1:8080/v1"), key
