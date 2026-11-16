"""FYGO Budget Manager : contrôle strict des dépenses et quotas des modèles distants.

Règles : aucun appel distant sans réservation préalable ; une réservation est atomique (verrou + transaction)
et n'est accordée que si le coût estimé tient dans **tous** les plafonds concernés (global, fournisseur, modèle,
agent, mission ; jour, semaine, mois ; euros, jetons, requêtes) ; le coût réel remplace l'estimation à la fin de
l'appel. Les plafonds ne se lisent que dans `[budget]` de fygo.toml : aucun outil, aucun agent, aucune API ne peut
les modifier (le fichier est hors de tout espace de travail d'agent). Budget initial : zéro euro — tout appel
payant est donc refusé et l'orchestrateur bascule sur un modèle local.
"""
from __future__ import annotations

import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS budget_ledger(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, agent TEXT NOT NULL DEFAULT '',
  mission_id INTEGER, status TEXT NOT NULL, est_eur REAL NOT NULL, real_eur REAL, est_tokens INTEGER NOT NULL,
  tokens_in INTEGER, tokens_out INTEGER, simulated INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS budget_ledger_ts ON budget_ledger(ts);
"""
WINDOWS = {"daily": 86400, "weekly": 7 * 86400, "monthly": 30 * 86400}


def tokens_of(messages: list) -> int:
    """Estimation prudente (majorante) du nombre de jetons d'une conversation : un jeton pour trois caractères."""
    return sum(len(str(m.get("content") or "")) + len(str(m.get("tool_calls") or "")) for m in messages) // 3 + 8 * len(messages)


class Budget:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        with store.lock:
            store.db.executescript(SCHEMA)

    # --- lecture des plafonds (configuration seulement) --------------------------------------
    def limits(self, scope: str = "", name: str = "") -> dict:
        node = self.cfg.get("budget", {}) or {}
        if scope:
            node = ((node.get("limits", {}) or {}).get(scope, {}) or {}).get(name, {}) or {}
        return {k: node[k] for k in node if k.split("_")[0] in WINDOWS and isinstance(node[k], (int, float))}

    def estimate(self, model, messages: list, max_tokens: int) -> tuple[float, int]:
        tin = tokens_of(messages)
        return (tin * model.price_in + max_tokens * model.price_out) / 1e6, tin + max_tokens

    def _used(self, window: float, where: str = "", args: tuple = ()) -> dict:
        r = self.store.db.execute(
            "SELECT COALESCE(SUM(CASE WHEN status='settled' THEN real_eur WHEN status='reserved' THEN est_eur ELSE 0 END),0) AS eur, "
            "COALESCE(SUM(CASE WHEN status='settled' THEN tokens_in+tokens_out WHEN status='reserved' THEN est_tokens ELSE 0 END),0) AS tokens, "
            "COALESCE(SUM(status IN ('settled','reserved')),0) AS requests FROM budget_ledger WHERE ts > ?" + where, (time.time() - window, *args)).fetchone()
        return {"eur": r[0], "tokens": r[1], "requests": r[2]}

    def _check(self, est_eur: float, est_tokens: int, provider: str, model: str, agent: str, mission_id) -> str | None:
        scopes = [("", "", "", ()), ("provider", provider, " AND provider=?", (provider,)), ("model", model, " AND model=?", (model,)),
                  ("agent", agent, " AND agent=?", (agent,)), ("mission", str(mission_id), " AND mission_id=?", (mission_id,))]
        for scope, name, where, args in scopes:
            lim = self.limits(scope, name) if scope else self.limits()
            if scope == "mission":
                lim = {**self.limits("mission", "*"), **lim}
            for key, cap in lim.items():
                window, unit = key.split("_", 1)
                used = self._used(WINDOWS[window], where, args)[{"eur": "eur", "tokens": "tokens", "requests": "requests"}[unit]]
                need = {"eur": est_eur, "tokens": est_tokens, "requests": 1}[unit]
                if used + need > cap + 1e-12:
                    label = f"{scope} {name}".strip() or "global"
                    return f"plafond {label} {key} dépassé : {used:.6g} déjà engagés + {need:.6g} demandés > {cap:.6g}"
        return None

    # --- réservation atomique -------------------------------------------------------------
    def reserve(self, model, provider: str, messages: list, max_tokens: int, agent: str = "", mission_id: int | None = None,
                simulated: bool = False) -> dict:
        """Réserve le coût estimé d'un appel. Retourne {"ok": True, "id": …} ou {"ok": False, "reason": …} (ligne « refused » au grand livre)."""
        est, est_tokens = self.estimate(model, messages, max_tokens)
        with self.store.lock:                       # un seul fil vérifie et inscrit à la fois : pas de double dépense
            db = self.store.db
            db.execute("BEGIN IMMEDIATE")
            try:
                reason = self._check(est, est_tokens, provider, model.name, agent, mission_id)
                status = "refused" if reason else "reserved"
                rid = db.execute("INSERT INTO budget_ledger(ts, provider, model, agent, mission_id, status, est_eur, est_tokens, simulated, reason) "
                                 "VALUES(?,?,?,?,?,?,?,?,?,?)", (time.time(), provider, model.name, agent, mission_id, status, est, est_tokens,
                                                              int(simulated), reason or "")).lastrowid
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                raise
        if reason:
            self.store.event("budget_refused", {"provider": provider, "model": model.name, "agent": agent, "est_eur": round(est, 6), "reason": reason}, mission_id, agent)
            return {"ok": False, "reason": reason, "est_eur": est, "id": rid}
        self._alert(provider)
        return {"ok": True, "id": rid, "est_eur": est}

    def settle(self, rid: int, model, usage: dict) -> float:
        tin, tout = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        real = (tin * model.price_in + tout * model.price_out) / 1e6
        self.store.execute("UPDATE budget_ledger SET status='settled', real_eur=?, tokens_in=?, tokens_out=? WHERE id=? AND status='reserved'", (real, tin, tout, rid))
        return real

    def release(self, rid: int, reason: str = "") -> None:
        self.store.execute("UPDATE budget_ledger SET status='released', reason=? WHERE id=? AND status='reserved'", (reason[:200], rid))

    def _alert(self, provider: str) -> None:
        threshold = float(self.cfg.get("budget.alert", 0.8))
        for key, cap in self.limits().items():
            window, unit = key.split("_", 1)
            if not cap:
                continue
            with self.store.lock:
                used = self._used(WINDOWS[window])[unit]
            if used >= threshold * cap:
                self.store.event("budget_alert", {"limit": key, "used": round(used, 6), "cap": cap, "ratio": round(used / cap, 3), "provider": provider}, actor="budget")

    # --- état -------------------------------------------------------------------------
    def status(self) -> dict:
        with self.store.lock:
            used = {w: self._used(s) for w, s in WINDOWS.items()}
        with self.store.lock:               # dépense réelle seule : les appels au fournisseur simulé n'ont rien coûté
            real = {w: self._used(s, " AND simulated=0") for w, s in WINDOWS.items()}
        lim = self.limits()
        rows = self.store.rows("SELECT provider, model, status, COUNT(*) AS n, ROUND(COALESCE(SUM(real_eur),0),6) AS real_eur, ROUND(SUM(est_eur),6) AS est_eur, "
                               "COALESCE(SUM(tokens_in+tokens_out),0) AS tokens, MAX(simulated) AS simulated FROM budget_ledger GROUP BY 1,2,3 ORDER BY 1,2,3")
        return {"limits": lim, "used_real": {w: {k: round(v, 6) for k, v in u.items()} for w, u in real.items()}, "used": {w: {k: round(v, 6) for k, v in u.items()} for w, u in used.items()}, "ledger": rows,
                "scoped_limits": (self.cfg.get("budget.limits", {}) or {}), "alert": float(self.cfg.get("budget.alert", 0.8)),
                "last": self.store.rows("SELECT ts, provider, model, agent, status, ROUND(est_eur,6) AS est_eur, ROUND(real_eur,6) AS real_eur, simulated, reason "
                                        "FROM budget_ledger ORDER BY id DESC LIMIT 15")}
