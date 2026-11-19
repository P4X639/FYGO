"""Routage en MODE CONSEIL (V0.9, EXPÉRIMENTAL, désactivé par défaut : `[routing] advisory = true`).

À côté du choix réel de `Brain.chat` (inchangé), calcule ce que `fygo route` aurait choisi et le journalise (évènement
`route_advice`) avec une explication lisible. Ne modifie JAMAIS le modèle utilisé : le conseil est calculé après le choix,
toute erreur est absorbée, et rien ici n'appelle de génération ni ne charge de modèle (lectures `GET /models`, `GET /slots`,
sysfs, journal). Aucun texte de la demande n'est journalisé : seulement le profil et le mot-clé reconnu (liste fermée).

docs/ROUTAGE-CONSEIL.md.
"""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

from .route import route, router_state

# Catégorie explicite de l'appel → profil de `fygo route` (sinon : règles lexicales sur le dernier message utilisateur).
CATEGORY_PROFILE = {"code": "programmation", "extraction": "extraction", "agent": "agent", "agent_long": "agent"}


def enabled(cfg) -> bool:
    return bool(cfg.get("routing.advisory", False))


def _text(messages: list) -> str:
    for msg in reversed(messages or []):
        if msg.get("role") == "user":
            c = msg.get("content")
            if isinstance(c, list):
                return " ".join(p.get("text", "") for p in c if isinstance(p, dict))
            return str(c or "")
    return ""


def _tokens(messages: list) -> int:
    n = 0
    for msg in messages or []:
        c = msg.get("content")
        n += len(json.dumps(c, ensure_ascii=False)) if isinstance(c, list) else len(str(c or ""))
    return max(1, n // 3)


def gpu_resources() -> dict:
    """Mémoire GPU seule (sysfs), sans le parcours disque de dashboard.resources : le conseil doit rester bon marché."""
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        try:
            g = lambda n: int((card / "device" / n).read_text())       # noqa: E731
            return {"gpu": {"vram_used_gib": round(g("mem_info_vram_used") / 2**30, 1),
                            "vram_total_gib": round(g("mem_info_vram_total") / 2**30, 1)}}
        except (OSError, ValueError):
            continue
    return {"gpu": {}}


def _compact(c: dict) -> dict:
    keys = ("modele", "etat", "qualite", "mesure", "latence_s", "file_en_cours", "duree_mediane_s", "duree_source",
            "attente_estimee_s", "penalites", "score", "exclu")
    return {k: c[k] for k in keys if k in c}


def advise(brain, category: str, messages: list, tools, real: str, real_reason: str, mission_id=None, actor: str = "",
           max_tokens: int = 2048, state: dict | None = None, resources: dict | None = None) -> dict:
    """Calcule et journalise le conseil ; renvoie l'évènement. Ne lève jamais d'exception."""
    t0 = time.perf_counter()
    data = {"reel": real, "reel_raison": real_reason, "categorie": category}
    try:
        sysns = SimpleNamespace(cfg=brain.cfg, brain=brain, store=brain.store)
        prof = CATEGORY_PROFILE.get(category)
        st = state if state is not None else router_state(brain.cfg, timeout=0.5)
        r = route(sysns, _text(messages), profile=prof, why=f"catégorie de l'appel « {category} »" if prof else None,
                  tokens=_tokens(messages), max_tokens=max_tokens, need_tools=bool(tools), state=st,
                  resources=resources if resources is not None else gpu_resources())
        data.update(conseil=r["modele"], accord=(r["modele"] == real) if r["modele"] else None,
                    profil=r["profil"], profil_raison=r["profil_raison"], capacite_outils=bool(tools),
                    memoire_gpu_libre_gio=r["memoire_gpu_libre_gio"], contexte_requis=r["contexte_requis"],
                    explication=r["raisons"][:6], candidats=[_compact(c) for c in r["candidats"]],
                    etat=("simulé" if state is not None else "réel"))
    except Exception as e:                       # noqa: BLE001 — le conseil ne doit jamais casser l'appel réel
        data.update(conseil=None, accord=None, erreur=f"{type(e).__name__}: {str(e)[:150]}")
    data["duree_conseil_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    try:
        brain.store.event("route_advice", data, mission_id, actor)
    except Exception:                            # noqa: BLE001
        pass
    return data


def explain(system, request: str, tools: bool = False) -> str:
    """`fygo route --explain` : la décision de `fygo route` en texte lisible (état réel de la machine)."""
    r = route(system, request, need_tools=tools)
    L = [f"Demande : profil « {r['libelle']} » ({r['profil_raison']}).",
         f"Contexte requis ≈ {r['contexte_requis']} jetons ; mémoire GPU libre : "
         f"{'inconnue' if r['memoire_gpu_libre_gio'] is None else str(r['memoire_gpu_libre_gio']) + ' Gio'} ; état : {r['etat']}.",
         f"Conseil : {r['modele'] or 'aucun modèle admissible'}.", "", "Candidats :"]
    for c in sorted(r["candidats"], key=lambda c: (c.get("exclu") is not None, -(c.get("score") or -9))):
        if c.get("exclu"):
            L.append(f"  - {c['modele']} : exclu — {c['exclu']}")
            continue
        pen = c.get("penalites") or {}
        L.append(f"  - {c['modele']} : {'chargé' if c.get('etat') == 'loaded' else 'non chargé (' + str(c.get('etat')) + ')'}"
                 + (f", qualité {c['qualite']} ({c['mesure']})" if "qualite" in c else "")
                 + f", latence mesurée {c['latence_s']} s"
                 + (f", file : {c['file_en_cours']} en cours × {c['duree_mediane_s']} s ({c['duree_source']}) = {c['attente_estimee_s']} s"
                    if "file_en_cours" in c else "")
                 + (f" ; pénalités latence {pen.get('latence')}, chargement {pen.get('chargement')}, file {pen.get('file')}"
                    f" → score {c.get('score')}" if pen else ""))
    L += ["", "Raisons :"] + [f"  - {x}" for x in r["raisons"]]
    return "\n".join(L)


def report(store, days: float = 7.0) -> dict:
    """`fygo route --advisory-report` : accord / désaccord entre le choix réel et le conseil, sur le journal."""
    since = time.time() - days * 86400
    rows = [json.loads(r["data"]) | {"ts": r["ts"]} for r in
            store.rows("SELECT ts, data FROM events WHERE kind='route_advice' AND ts > ? ORDER BY id", (since,))]
    n = len(rows)
    judged = [r for r in rows if r.get("accord") is not None]
    agree = sum(1 for r in judged if r["accord"])
    pairs, profiles, reasons = {}, {}, {}
    for r in judged:
        p = profiles.setdefault(r.get("profil", "?"), {"appels": 0, "accords": 0})
        p["appels"] += 1
        p["accords"] += 1 if r["accord"] else 0
        if not r["accord"]:
            k = f"{r['reel']} → {r['conseil']}"
            pairs[k] = pairs.get(k, 0) + 1
            why = next((x for x in r.get("explication") or [] if x.startswith(str(r["conseil"]) + " :")), "")
            reasons.setdefault(k, why)
    cost = [r["duree_conseil_ms"] for r in rows if isinstance(r.get("duree_conseil_ms"), (int, float))]
    return {"periode_jours": days, "evenements": n, "sans_conseil": n - len(judged),
            "erreurs": sum(1 for r in rows if r.get("erreur")),
            "accords": agree, "desaccords": len(judged) - agree,
            "taux_accord": round(agree / len(judged), 3) if judged else None,
            "par_profil": {k: {**v, "taux": round(v["accords"] / v["appels"], 3)} for k, v in sorted(profiles.items())},
            "desaccords_par_paire": dict(sorted(pairs.items(), key=lambda x: -x[1])),
            "exemple_de_raison": reasons,
            "cout_ms": {"median": round(statistics.median(cost), 1), "max": max(cost), "n": len(cost)} if cost else None,
            "note": "conseil seulement : le modèle effectivement utilisé n'a jamais été modifié"}
