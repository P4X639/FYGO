"""Assemblage des sous-systèmes de FYGO OS."""
from __future__ import annotations

from . import compute, llm
from .adaptation import Adapters
from .creative import Creative
from .agents import Orchestrator
from .brain import Brain
from .config import Config
from .evolution import Evolution
from .guardian import Guardian
from .knowledge import Knowledge
from .mcp_client import McpRegistry
from .pipeline import Pipelines
from .skills import Skills
from .memory import Memory
from .store import Store


class System:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or Config()
        self.store = Store(self.cfg.db_path)
        self.brain = Brain(self.cfg, self.store)
        self.memory = Memory(self.store, self.brain.embed)
        self.guardian = Guardian(self.cfg, self.store, self.memory)
        self.knowledge = Knowledge(self.cfg, self.store, self.brain, self.guardian)
        self.guardian.knowledge = self.knowledge
        self.mcp = self.guardian.mcp = McpRegistry(self.cfg, self.store, self.guardian)
        self.skills = Skills(self.cfg, self.store, self.brain, self.guardian)
        self.guardian.skills = self.skills
        self.creative = self.guardian.creative = Creative(self.cfg, self.store)
        self.pipelines = Pipelines(self)
        self.orchestrator = Orchestrator(self.brain, self.guardian, self.memory, self.store)
        self.evolution = Evolution(self.cfg, self.store)
        self.adapters = Adapters(self.cfg, self.store)

    def status(self) -> dict:
        models = []
        scores = self.store.scores()
        local = compute.local_models(self.cfg)
        for name, m in self.cfg.models().items():
            models.append({"name": name, "capabilities": m.capabilities, "license": m.license, "cost": m.cost,
                           "prior": m.prior, "available": (name in local) if m.file else True,
                           "scores": {c: round(v["score"], 2) for c, v in scores.get(name, {}).items()},
                           "tps": next((round(v["tps"], 1) for v in scores.get(name, {}).values() if v["tps"]), None)})
        endpoints = {n: llm.health(self.cfg.endpoint(n)[0], key=self.cfg.endpoint(n)[1]) for n in (self.cfg.get("endpoints", {}) or {})}
        plan = compute.load_plan(self.cfg) or {}
        for m in models:
            m["compute"] = {k: plan["models"][m["name"]].get(k) for k in ("backend", "ngl", "threads", "gen_tps", "long_prompt_tps", "latency_s")} \
                if m["name"] in plan.get("models", {}) else None
        from .version import info
        return {"version": info(), "profile": self.cfg.profile, "effective_profile": compute.effective_profile(self.cfg),
                "compute_plan": plan.get("measured_at"), "system": compute.system_status(), "endpoints": endpoints,
                "models": models, "memories": self.memory.count(),
                "missions": self.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"]}
