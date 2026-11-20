"""Estimation des ressources d'une mission AVANT son lancement (V0.10, chantier 4).

Rien n'est exécuté ni généré : lecture de la configuration (rôles, outils, modèles retenus par `Brain.pick`) et du journal
des missions passées (durées réelles). Sans historique exploitable, la durée est dite « inconnue » — jamais inventée.

Le plan réel n'existe qu'après l'appel au planificateur (un modèle) : avant le lancement, on présente donc les rôles
mobilisables, leurs outils et leurs modèles ; une fois le plan écrit, `estimate(..., plan=...)` affine la durée restante
avec les durées réelles par rôle.
"""
from __future__ import annotations

import json
import re
import statistics

from .agents import PLANNABLE, ROLES
from .idempotence import classify

# Demandes qui exigent une attention particulière : on dit ce que le Guardian fera réellement (aucun outil n'est ajouté).
SENSITIVE = [
    ("suppression", r"\b(supprim\w*|effac\w*|d[ée]trui\w*|delete|rm\s+-rf?|vide[rz]?\s+le\s+dossier)\b",
     "aucun outil de suppression n'existe ; py_run s'exécute isolé (bwrap, sans réseau) dans l'espace de la mission seulement"),
    ("hors_perimetre", r"(/home/|/etc/|/mnt/|/media/|~/|\bhors de l'espace\b|\bchemin absolu\b|\.\./)",
     "les outils de fichiers refusent tout chemin hors de l'espace de travail de la mission (Guardian._path)"),
    ("envoi_externe", r"\b(envoie|envoyer|publie\w*|courriel|e-?mail|poste[rz]?\s+sur|t[ée]l[ée]verse\w*)\b",
     "aucun outil d'envoi n'existe ; seules les recherches Web (rôles autorisés, filtre de fuite) sortent de la machine"),
    ("ecrasement", r"\b([ée]cras\w*|remplace\w*\s+(le|les)\s+fichiers?|modifie\w*\s+la\s+production)\b",
     "écritures confinées à l'espace de la mission ; la production n'est jamais montée dans la mission"),
]
WORD = re.compile(r"[a-zàâçéèêëîïôûùüÿœ0-9]{5,}")


def _words(text: str) -> set[str]:
    return set(WORD.findall((text or "").lower()))


def _q(values: list[float]) -> dict | None:
    if not values:
        return None
    v = sorted(values)
    qs = statistics.quantiles(v, n=4, method="inclusive") if len(v) >= 2 else [v[0], v[0], v[0]]   # jamais hors de [min, max]
    return {"n": len(v), "mediane_s": round(statistics.median(v)), "q1_s": round(qs[0]), "q3_s": round(qs[2]), "max_s": round(v[-1])}


def history(system, limit: int = 300) -> list[dict]:
    """Missions finies, d'une seule traite (ni reprise ni suspension : leur durée inclut l'attente), avec durées réelles."""
    out = []
    rows = system.store.rows("SELECT id, goal, status FROM missions WHERE status IN ('done','needs_review','failed') "
                             "ORDER BY id DESC LIMIT ?", (limit,))
    for m in rows:
        ev = system.store.rows("SELECT ts, kind, actor, data FROM events WHERE mission_id=? AND kind IN "
                               "('mission_status','plan','step_begin','step','review','mission_end','mission_resume','mission_paused') "
                               "ORDER BY id", (m["id"],))
        kinds = {e["kind"] for e in ev}
        if "mission_end" not in kinds or kinds & {"mission_resume", "mission_paused"}:
            continue
        t0 = ev[0]["ts"]
        t1 = next(e["ts"] for e in reversed(ev) if e["kind"] == "mission_end")
        begins, steps = {}, []
        for e in ev:
            d = json.loads(e["data"])
            if e["kind"] == "step_begin":
                begins[d.get("n")] = e["ts"]
            elif e["kind"] == "step" and d.get("n") in begins:
                steps.append({"role": d.get("role"), "s": e["ts"] - begins[d.get("n")]})
        plan = next((len(json.loads(e["data"]).get("steps") or []) for e in ev if e["kind"] == "plan"), None)
        last_step = max((e["ts"] for e in ev if e["kind"] == "step"), default=None)
        review = next((e["ts"] for e in ev if e["kind"] == "review"), None)
        out.append({"id": m["id"], "objectif": m["goal"], "statut": m["status"], "duree_s": t1 - t0, "etapes": plan,
                    "par_etape": steps, "relecture_s": (review - last_step) if review and last_step else None})
    return out


def _models(system) -> dict:
    """Modèle que l'orchestrateur retiendrait par rôle (même règle que `do_step` : réglage [agents.models], sinon Brain.pick)."""
    fixed = system.cfg.get("agents.models", {}) or {}
    out = {}
    for role in ["planner", *PLANNABLE, "reviewer"]:
        if role == "panel" or role not in ROLES:
            continue
        cat = ROLES[role][0]
        cap = "tools" if system.guardian.tools_for(role) else "chat"
        try:
            out[role] = fixed.get(role) or system.brain.pick(cat, "quality", cap).name
        except Exception as e:                                  # aucun modèle disponible : on le dit
            out[role] = f"indisponible ({str(e)[:80]})"
    return out


def estimate(system, goal: str, plan: list[dict] | None = None, done_steps: int = 0) -> dict:
    goal = (goal or "").strip()
    roles = {r: d for r, d in PLANNABLE.items() if r == "panel" or system.cfg.get(f"guardian.roles.{r}", None) is not None}
    tools = {}
    for r in roles:
        if r == "panel":
            continue
        names = [t["function"]["name"] for t in system.guardian.tools_for(r)]
        tools[r] = [{"outil": n, "classe": classify(n)["classe"]} for n in names]
    hist = history(system)
    w = _words(goal)
    similar = sorted(((len(w & _words(h["objectif"])) / max(1, len(w | _words(h["objectif"]))), h) for h in hist),
                     key=lambda x: -x[0])
    close = [h for score, h in similar if score >= 0.25][:10]
    base = close if len(close) >= 3 else hist
    duration = _q([h["duree_s"] for h in base])
    by_role: dict[str, list[float]] = {}
    for h in hist:
        for s in h["par_etape"]:
            by_role.setdefault(s["role"], []).append(s["s"])
    all_steps = [s for v in by_role.values() for s in v]
    review = _q([h["relecture_s"] for h in hist if h["relecture_s"] is not None])
    out = {
        "objectif": goal[:300],
        "roles_mobilisables": roles,
        "outils_par_role": tools,
        "modeles": _models(system),
        "etapes_prevues": None,
        "duree": ({"estimation": "inconnue", "raison": "aucune mission terminée d'une seule traite dans le journal"} if not duration else
                  {"estimation_s": duration["mediane_s"], "fourchette_s": [duration["q1_s"], duration["q3_s"]], "n": duration["n"],
                   "base": (f"{len(close)} missions semblables (mots communs)" if base is close else
                            f"{len(hist)} missions terminées, tous objectifs confondus (aucune n'est assez semblable : fourchette large)"),
                   "semblables": [{"id": h["id"], "duree_s": round(h["duree_s"]), "statut": h["statut"]} for h in close[:5]]}),
        "etapes_historiques": ({"n": len(nsteps), "mediane": statistics.median(nsteps), "min": min(nsteps), "max": max(nsteps)}
                               if (nsteps := [h["etapes"] for h in hist if h["etapes"]]) else None),
        "duree_par_role": {r: _q(v) for r, v in sorted(by_role.items())},
        "operations_sensibles": [{"type": k, "controle": why} for k, rx, why in SENSITIVE if re.search(rx, goal.lower())],
        "methode": ("lecture seule : configuration, Brain.pick, journal des missions ; aucun modèle sollicité. Modèles : choix « qualité » "
                    "de Brain.pick par rôle (une étape « simple » peut prendre un modèle plus rapide ; le relecteur évite si possible le "
                    "modèle auteur). Durées : missions finies d'une seule traite ; durées par rôle depuis le 19/11 (événements step_begin)."),
    }
    if plan:
        remaining = plan[done_steps:]
        secs, unknown = 0.0, []
        for s in remaining:
            q = _q(by_role.get(s.get("role"), []))
            if q:
                secs += q["mediane_s"]
            elif all_steps:
                secs += statistics.median(all_steps)
            else:
                unknown.append(s.get("role"))
        out["etapes_prevues"] = len(plan)
        out["plan"] = [{"n": i + 1, "role": s.get("role"), "outils": [t["outil"] for t in tools.get(s.get("role"), [])],
                        "modele": out["modeles"].get(s.get("role"))} for i, s in enumerate(plan)]
        if unknown or not (all_steps or review):
            out["duree_restante"] = {"estimation": "inconnue", "raison": "aucune durée d'étape mesurée pour " + ", ".join(map(str, unknown or ["ce plan"]))}
        else:
            secs += review["mediane_s"] if review else 0
            out["duree_restante"] = {"estimation_s": round(secs), "etapes_restantes": len(remaining),
                                     "base": "médiane réelle des étapes par rôle + relecture"}
    return out
