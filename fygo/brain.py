"""FYGO Brain : routage de modèles fondé sur des mesures, escalade et validation croisée."""
from __future__ import annotations

from typing import Callable

from . import llm
from .compute import load_plan, local_models
from .config import Config, Model
from .store import Store


class Brain:
    def __init__(self, cfg: Config, store: Store):
        self.cfg, self.store = cfg, store

    # --- registre ------------------------------------------------------------------
    def available(self, capability: str = "chat") -> list[Model]:
        local = local_models(self.cfg)
        out = []
        for name, m in self.cfg.models().items():
            if capability not in m.capabilities:
                continue
            if m.file and name not in local:
                continue  # fichier absent ou profil incompatible
            out.append(m)
        return out

    def quality(self, m: Model, category: str) -> tuple[float, bool]:
        """(qualité, mesurée ?) — la mesure locale prime sur l'a priori du registre."""
        s = self.store.scores().get(m.name, {})
        if category in s:
            return s[category]["score"], True
        if s:  # moyenne des catégories mesurées, à défaut de la bonne
            return sum(v["score"] for v in s.values()) / len(s), True
        return m.prior, False

    def cost(self, m: Model) -> float:
        """Coût d'usage : latence mesurée d'un échange type si le plan de calcul la connaît, sinon valeur du registre."""
        tuned = ((load_plan(self.cfg) or {}).get("models", {}) if self.cfg.profile == "auto" else {}).get(m.name)
        return tuned["latency_s"] / 10 if tuned and tuned.get("latency_s") else m.cost

    def chain(self, category: str, capability: str = "chat") -> list[Model]:
        """Chaîne d'escalade : du moins coûteux au plus coûteux."""
        return sorted(self.available(capability), key=lambda m: (self.cost(m), -self.quality(m, category)[0]))

    def pick(self, category: str, prefer: str = "quality", capability: str = "chat") -> Model:
        models = self.available(capability)
        if not models:
            raise llm.LLMError(f"aucun modèle disponible pour la capacité « {capability} »")
        best = max(self.quality(m, category)[0] for m in models)
        if prefer == "speed":  # le moins coûteux parmi ceux proches du meilleur
            near = [m for m in models if self.quality(m, category)[0] >= best - 0.1]
            return min(near, key=self.cost)
        return max(models, key=lambda m: (self.quality(m, category)[0], -self.cost(m)))

    # --- appels --------------------------------------------------------------------
    def chat(self, category: str, messages: list, *, tools: list | None = None, model: str | None = None,
             prefer: str = "quality", mission_id: int | None = None, actor: str = "", retry: bool = True, **kw) -> dict:
        m = self.cfg.models()[model] if model else self.pick(category, prefer, "tools" if tools else "chat")
        base, key = self.cfg.endpoint(m.endpoint)
        try:
            r = llm.chat(base, m.name, messages, tools=tools, key=key, **kw)
        except llm.LLMError as e:
            self.store.event("llm_error", {"model": m.name, "category": category, "error": str(e)}, mission_id, actor)
            if not (retry and tools and "HTTP 500" in str(e)):
                raise
            # mesuré (mission n°5) : presque toujours un appel d'outil coupé par max_tokens au milieu d'un long
            # fichier (erreur au même caractère à chaque essai), que le serveur rejette en 500 faute de JSON
            # complet. Second essai avec une limite doublée ; la température ne change que pour sortir d'une boucle.
            more = min(2 * int(kw.get("max_tokens", 2048)), max(4096, (m.ctx or 8192) // 2))
            return self.chat(category, messages, tools=tools, model=m.name, mission_id=mission_id, actor=actor,
                             retry=False, **{**kw, "temperature": 0.7, "max_tokens": more})
        self.store.event("llm", {"model": m.name, "category": category, "seconds": round(r["seconds"], 2),
                                 "tps": r["tps"], "usage": r["usage"], "tool_calls": len(r["tool_calls"]),
                                 "truncated": r["truncated"]}, mission_id, actor)
        if r["truncated"] and retry:
            # boucle de raisonnement observée à température 0 : un second essai plus chaud en sort le plus souvent
            return self.chat(category, messages, tools=tools, model=m.name, mission_id=mission_id, actor=actor,
                             retry=False, **{**kw, "temperature": 0.7})
        return r

    def solve(self, category: str, messages: list, validate: Callable[[str], tuple[bool, str]], **kw) -> dict:
        """Escalade : essaie chaque modèle de la chaîne jusqu'à ce que `validate` accepte la réponse."""
        attempts, last = [], None
        for m in self.chain(category):
            try:
                last = self.chat(category, messages, model=m.name, **kw)
            except llm.LLMError as e:
                attempts.append({"model": m.name, "ok": False, "why": str(e)})
                continue
            ok, why = validate(last["content"])
            attempts.append({"model": m.name, "ok": ok, "why": why})
            if ok:
                break
        if last is None:
            raise llm.LLMError(f"tous les modèles ont échoué: {attempts}")
        last["attempts"] = attempts
        last["validated"] = bool(attempts and attempts[-1]["ok"])
        return last

    def cross_check(self, question: str, answer: str, category: str = "reasoning", author: str | None = None, **kw) -> dict:
        """Validation croisée par un modèle différent de l'auteur quand il en existe un."""
        models = self.available("chat")
        others = [m for m in models if m.name != author]
        judge = max(others or models, key=lambda m: self.quality(m, category)[0])
        r = self.chat(category, [
            {"role": "system", "content": "Tu es un relecteur rigoureux. Réponds d'abord par VERDICT: OK ou "
             "VERDICT: KO sur la première ligne, puis une justification brève."},
            {"role": "user", "content": f"Question :\n{question}\n\nRéponse proposée :\n{answer}"},
        ], model=judge.name, **kw)
        head = r["content"].strip().upper()[:40]
        return {"ok": "VERDICT: OK" in head, "judge": judge.name, "independent": bool(others), "text": r["content"]}

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        models = self.available("embedding")
        if not models:
            return None
        base, key = self.cfg.endpoint(models[0].endpoint)
        try:
            return llm.embed(base, models[0].name, texts, key=key)
        except llm.LLMError:
            return None

    def rerank(self, query: str, documents: list[str]) -> list[float] | None:
        """Scores de pertinence par le modèle de reranking local ; None s'il n'y en a pas ou s'il échoue."""
        models = self.available("rerank")
        if not models or not documents:
            return None
        base, key = self.cfg.endpoint(models[0].endpoint)
        try:
            return llm.rerank(base, models[0].name, query, documents, key=key)
        except (llm.LLMError, KeyError, ValueError, TypeError):
            return None
