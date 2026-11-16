"""Auto-diagnostic : ce que le journal dit des limites actuelles du système.

Calcul déterministe, sans modèle. Sert de point de départ aux propositions d'Evolution :
chaque constat désigne quelque chose de mesurable à améliorer.
"""
from __future__ import annotations

import json
import time
from collections import Counter, defaultdict

from .store import Store


def report(store: Store) -> dict:
    missions = Counter(r["status"] for r in store.rows("SELECT status FROM missions"))
    tools, denied, errors = Counter(), Counter(), Counter()
    per_model: dict = defaultdict(lambda: {"calls": 0, "seconds": 0.0, "tps": []})
    llm_errors, truncated = Counter(), Counter()
    for r in store.rows("SELECT kind, actor, data FROM events WHERE kind IN ('tool','llm','llm_error')"):
        d = json.loads(r["data"])
        if r["kind"] == "tool":
            tools[d["tool"]] += 1
            if d["verdict"] == "denied":
                denied[f"{r['actor']}:{d['tool']}"] += 1
            elif d["verdict"] == "error":
                errors[d["tool"]] += 1
        elif r["kind"] == "llm":
            m = per_model[d["model"]]
            m["calls"] += 1
            m["seconds"] += d.get("seconds") or 0
            if d.get("tps"):
                m["tps"].append(d["tps"])
            if d.get("truncated"):
                truncated[d["model"]] += 1
        else:
            llm_errors[d["model"]] += 1
    models = {k: {"calls": v["calls"], "seconds": round(v["seconds"], 1),
                  "mean_tps": round(sum(v["tps"]) / len(v["tps"]), 1) if v["tps"] else None,
                  "errors": llm_errors.get(k, 0)} for k, v in per_model.items()}
    findings = []
    total = sum(missions.values())
    bad = missions.get("failed", 0) + missions.get("needs_review", 0)
    if total and bad / total > 0.2:
        findings.append(f"{bad}/{total} missions n'ont pas abouti : examiner leurs journaux (événements « review » et « llm_error »).")
    for r in store.rows("SELECT m.id, MAX(e.ts) AS last FROM missions m LEFT JOIN events e ON e.mission_id = m.id "
                        "WHERE m.status = 'running' GROUP BY m.id"):
        if (r["last"] or 0) < time.time() - 1800:       # aucune activité depuis 30 min : processus interrompu
            findings.append(f"Mission n°{r['id']} interrompue (statut « running » sans activité) : « fygo mission --resume {r['id']} ».")
    for key, n in denied.most_common(3):
        findings.append(f"{n} refus Guardian pour {key} : le rôle demande un outil qu'il n'a pas — invite à préciser ou plan à corriger.")
    for tool, n in errors.most_common(3):
        findings.append(f"{n} erreurs de l'outil {tool} : arguments mal formés ou environnement manquant.")
    for model, n in llm_errors.items():
        findings.append(f"{n} appels en échec vers {model} : serveur arrêté, délai ou contexte dépassé.")
    for model, n in truncated.items():
        findings.append(f"{n} réponses vides de {model} (raisonnement tronqué) : augmenter max_tokens ou borner le raisonnement.")
    scored = {r["model"] for r in store.rows("SELECT DISTINCT model FROM model_scores")}
    for model in models:
        if model not in scored:
            findings.append(f"{model} est utilisé sans avoir été évalué : lancer « fygo eval {model} ».")
    saturated = [r["model"] for r in store.rows(
        "SELECT model, MIN(score) AS s FROM model_scores GROUP BY model, suite HAVING s >= 1.0")]
    if saturated:
        findings.append(f"Suite d'évaluation saturée pour {', '.join(sorted(set(saturated)))} : elle ne peut plus mesurer de progrès.")
    return {"missions": dict(missions), "tool_calls": dict(tools), "denied": dict(denied),
            "tool_errors": dict(errors), "models": models, "findings": findings}
