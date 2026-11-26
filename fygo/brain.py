"""FYGO Brain : routage de modèles fondé sur des mesures, escalade et validation croisée."""
from __future__ import annotations

import time
from typing import Callable

from . import llm
from .compute import load_plan, local_models
from .config import Config, Model
from .store import Store


MODES = ("offline", "local-only", "local-first", "hybrid", "cloud-first")


def fold_system(messages: list) -> list:
    """Messages système placés APRÈS le premier → ajoutés au premier (dans l'ordre), retirés de la liste.
    Le gabarit de dialogue de gpt-oss ne lit que messages[0] comme consigne et ignore sans erreur tout autre message
    système (vérifié sur le gabarit embarqué et sur le vrai modèle, 21/11) : le bloc « Documentation FYGO pertinente »
    de l'Assistant n'était donc jamais vu. Sans message système en tête : liste inchangée."""
    if not messages or not isinstance(messages, list) or messages[0].get("role") != "system":
        return messages
    extra = [m for m in messages[1:] if m.get("role") == "system"]
    if not extra:
        return messages
    head = dict(messages[0])
    head["content"] = "\n\n".join([str(head.get("content") or "")] + [str(m.get("content") or "") for m in extra])
    return [head] + [m for m in messages[1:] if m.get("role") != "system"]


class Brain:
    def __init__(self, cfg: Config, store: Store):
        from .budget import Budget
        self.cfg, self.store = cfg, store
        self.budget = Budget(cfg, store)

    # --- local / distant -----------------------------------------------------------
    @property
    def mode(self) -> str:
        """Mode d'orchestration ([brain] mode) : offline, local-only (défaut), local-first, hybrid, cloud-first."""
        m = str(self.cfg.get("brain.mode", "local-only")).lower().replace("_", "-").replace(" ", "-")
        return m if m in MODES else "local-only"

    def remote(self, m: Model) -> bool:
        return bool((self.cfg.get(f"endpoints.{m.endpoint}", {}) or {}).get("remote", False))

    def provider(self, m: Model) -> str:
        return str((self.cfg.get(f"endpoints.{m.endpoint}", {}) or {}).get("provider", m.endpoint))

    def simulated(self, m: Model) -> bool:
        return self.provider(m) == "simulated"

    def remote_allowed(self, role: str = "", escalate: bool = False, confidential: bool = False) -> tuple[bool, str]:
        """Un modèle distant peut-il intervenir pour cet appel ? (décision de principe, avant le contrôle du budget)"""
        mode = self.mode
        if confidential:
            return False, "données confidentielles : local uniquement"
        if mode in ("offline", "local-only"):
            return False, f"mode {mode}"
        if mode == "local-first":
            return (True, "escalade") if escalate else (False, "mode local-first : distant sur escalade seulement")
        if mode == "hybrid":
            roles = self.cfg.get("brain.remote_roles", ["expert", "supervisor"]) or []
            return (True, "escalade" if escalate else f"rôle {role}") if escalate or role in roles else (False, f"mode hybrid : rôle {role or '?'} servi en local")
        return True, "mode cloud-first"

    def remote_models(self, capability: str = "chat") -> list[Model]:
        return [m for n, m in self.cfg.models().items() if capability in m.capabilities and self.remote(m)]

    # --- registre ------------------------------------------------------------------
    def available(self, capability: str = "chat") -> list[Model]:
        local = local_models(self.cfg)
        out = []
        for name, m in self.cfg.models().items():
            if capability not in m.capabilities:
                continue
            if m.file and name not in local:
                continue  # fichier absent ou profil incompatible
            if self.remote(m):
                continue  # un modèle distant n'est jamais choisi par le routage ordinaire : il passe par `chat(..., role=…)` et le budget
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
        messages = fold_system(messages)                 # V0.12 : un 2ᵉ message système est IGNORÉ par le gabarit de gpt-oss
        role, escalate, confidential = kw.pop("role", actor), kw.pop("escalate", False), kw.pop("confidential", False)
        advised = kw.pop("_advised", False)             # second essai interne : déjà conseillé
        attempt, failed = kw.pop("_attempt", 0), tuple(kw.pop("_failed", ()))   # V0.23 : essais passagers sur CE modèle, modèles en échec
        m = self.cfg.models()[model] if model else None
        if m is not None and self.remote(m) and not self.remote_allowed(role, True, confidential)[0]:
            m = None                                    # modèle distant demandé mais interdit par le mode : repli local
        if m is None:
            ok, why = self.remote_allowed(role, escalate, confidential)
            cands = sorted(self.remote_models("tools" if tools else "chat"), key=lambda x: -self.quality(x, category)[0]) if ok else []
            if cands and (self.mode == "cloud-first" or escalate or role in (self.cfg.get("brain.remote_roles", ["expert", "supervisor"]) or [])):
                m = cands[0]
            if (escalate or self.mode in ("hybrid", "cloud-first")) and m is None:
                self.store.event("remote_skipped", {"role": role, "mode": self.mode, "reason": why if not ok else "aucun modèle distant déclaré"}, mission_id, actor)
        if m is not None and self.remote(m):
            r = self._remote_chat(m, category, messages, tools, mission_id, actor, kw)
            if r is not None:
                return r
            m = None                                    # budget refusé ou fournisseur en échec : basculement vers le local
        imposed = m is not None
        m = m or self.pick(category, prefer, "tools" if tools else "chat")
        if not self.remote(m) and self._is_down(m.name):
            # V0.23 : modèle en panne il y a moins de brain.down_s secondes → autre modèle local compatible, sans attendre
            alt = self._alternate(m, tools, messages, kw, failed + (m.name,), category)
            if alt is not None:
                self.store.event("model_reassigned", {"from": m.name, "to": alt.name, "reason": "panne récente (disjoncteur)",
                                                      "category": category}, mission_id, actor)
                m = alt
        base, key = self.cfg.endpoint(m.endpoint)
        advisory = bool(self.cfg.get("routing.advisory", False))
        if advisory and not advised:
            # MODE CONSEIL (V0.9) : calculé APRÈS le choix réel, qui reste celui utilisé ; ne lève jamais d'exception.
            from .advisory import advise
            advise(self, category, messages, tools, m.name,
                   "imposé par l'appelant" if imposed else f"Brain.pick(« {category} », {prefer})",
                   mission_id, actor, int(kw.get("max_tokens", 2048) or 2048))
        if advisory:
            from .route import inflight
            inflight(m.name, +1)
        try:
            r = llm.chat(base, m.name, messages, tools=tools, key=key, **kw)
        except llm.LLMError as e:
            self.store.event("llm_error", {"model": m.name, "category": category, "error": str(e)}, mission_id, actor)
            from .resilience import backoff, quota, transient
            if transient(e) and not self.remote(m):
                # V0.23 (chantier D) : erreur passagère (429, 502-504, coupure) — même conversation, rien n'est rejoué
                same = int(self.cfg.get("brain.transient_retries", 2))
                if attempt < same:
                    wait = backoff(attempt + 1, float(self.cfg.get("brain.backoff_s", 2.0)), float(self.cfg.get("brain.backoff_cap_s", 30.0)), e)
                    self.store.event("llm_retry", {"model": m.name, "n": attempt + 1, "wait_s": wait, "quota": quota(e),
                                                   "error": str(e)[:200]}, mission_id, actor)
                    getattr(self, "_sleep", time.sleep)(wait)
                    return self.chat(category, messages, tools=tools, model=m.name, mission_id=mission_id, actor=actor, retry=retry,
                                     _advised=True, _attempt=attempt + 1, _failed=failed, role=role, **kw)
                self._mark_down(m.name)
                if len(failed) < int(self.cfg.get("brain.reassign_max", 2)):
                    alt = self._alternate(m, tools, messages, kw, failed + (m.name,), category)
                    if alt is not None:
                        self.store.event("model_reassigned", {"from": m.name, "to": alt.name, "reason": "quota épuisé (HTTP 429)" if quota(e)
                                                              else "erreur passagère répétée", "error": str(e)[:200], "category": category},
                                         mission_id, actor)
                        return self.chat(category, messages, tools=tools, model=alt.name, mission_id=mission_id, actor=actor, retry=retry,
                                         _advised=True, _attempt=0, _failed=failed + (m.name,), role=role, **kw)
                raise
            if not (retry and tools and "HTTP 500" in str(e)):
                raise
            # mesuré (mission n°5) : presque toujours un appel d'outil coupé par max_tokens au milieu d'un long
            # fichier (erreur au même caractère à chaque essai), que le serveur rejette en 500 faute de JSON
            # complet. Second essai avec une limite doublée ; la température ne change que pour sortir d'une boucle.
            more = min(2 * int(kw.get("max_tokens", 2048)), max(4096, (m.ctx or 8192) // 2))
            return self.chat(category, messages, tools=tools, model=m.name, mission_id=mission_id, actor=actor,
                             retry=False, _advised=True, **{**kw, "temperature": 0.7, "max_tokens": more})
        finally:
            if advisory:
                from .route import inflight
                inflight(m.name, -1)
        self.store.event("llm", {"model": m.name, "category": category, "seconds": round(r["seconds"], 2),
                                 "tps": r["tps"], "usage": r["usage"], "tool_calls": len(r["tool_calls"]),
                                 "truncated": r["truncated"],
                                 # 19/11 : diagnostic des réponses vides (tour final sans outil) — longueurs seulement, aucun texte
                                 "finish": r.get("finish_reason"), "content_chars": len(r.get("content") or ""),
                                 "reasoning_chars": len(r.get("reasoning") or "")}, mission_id, actor)
        if r["truncated"] and retry:
            # boucle de raisonnement observée à température 0 : un second essai plus chaud en sort le plus souvent
            return self.chat(category, messages, tools=tools, model=m.name, mission_id=mission_id, actor=actor,
                             retry=False, _advised=True, **{**kw, "temperature": 0.7})
        return r

    # --- V0.23 : disjoncteur et réaffectation locale -----------------------------------------------------------------
    def _mark_down(self, name: str) -> None:
        if not hasattr(self, "_down"):
            self._down = {}
        self._down[name] = time.time() + float(self.cfg.get("brain.down_s", 120))

    def _is_down(self, name: str) -> bool:
        return getattr(self, "_down", {}).get(name, 0) > time.time()

    def _alternate(self, m: Model, tools, messages, kw: dict, exclude, category: str = "general") -> Model | None:
        """Autre modèle LOCAL de même capacité, au contexte suffisant, ni en échec ni en panne : le meilleur d'abord.
        Jamais un modèle distant (Brain.available les exclut ; revérifié ici)."""
        from .resilience import tokens
        need = tokens(messages) + int(kw.get("max_tokens", 2048) or 2048)
        cands = [x for x in self.available("tools" if tools else "chat")
                 if x.name not in exclude and x.name != m.name and not self.remote(x) and not self._is_down(x.name)
                 and (x.ctx or 8192) >= min(need, m.ctx or 8192)]
        return max(cands, key=lambda x: (self.quality(x, category)[0], -self.cost(x)), default=None)

    def _remote_chat(self, m: Model, category: str, messages: list, tools, mission_id, actor: str, kw: dict) -> dict | None:
        """Appel d'un modèle distant sous budget : réservation, appel, règlement du coût réel. None = à servir en local."""
        res = self.budget.reserve(m, self.provider(m), messages, int(kw.get("max_tokens", 2048)), actor, mission_id, self.simulated(m))
        if not res["ok"]:
            self.store.event("remote_fallback", {"model": m.name, "reason": res["reason"]}, mission_id, actor)
            return None
        base, key = self.cfg.endpoint(m.endpoint)
        try:
            r = llm.chat(base, m.name, messages, tools=tools, key=key, **{k: v for k, v in kw.items() if k in ("temperature", "max_tokens", "timeout")})
        except llm.LLMError as e:
            self.budget.release(res["id"], str(e))
            self.store.event("llm_error", {"model": m.name, "category": category, "error": str(e)[:300], "remote": True}, mission_id, actor)
            self.store.event("remote_fallback", {"model": m.name, "reason": "fournisseur en échec"}, mission_id, actor)
            return None
        cost = self.budget.settle(res["id"], m, r["usage"])
        r.update(remote=True, simulated=self.simulated(m), cost_eur=cost)
        self.store.event("llm", {"model": m.name, "category": category, "seconds": round(r["seconds"], 2), "tps": r["tps"], "usage": r["usage"],
                                 "tool_calls": len(r["tool_calls"]), "truncated": r["truncated"], "remote": True, "simulated": self.simulated(m),
                                 "provider": self.provider(m), "cost_eur": round(cost, 6)}, mission_id, actor)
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
