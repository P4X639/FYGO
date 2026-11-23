"""Critères de sortie d'une mission (V0.19) : « terminée » n'est accordé que si chaque critère vérifiable est satisfait.

Fonction pure, lue dans le journal (`events`) et l'espace de travail : appelée par l'orchestrateur avant de déclarer une
mission « done » (porte déterministe, indépendante du relecteur), et en lecture seule par la réévaluation historique
(`scripts/missions-audit.py`). Ne modifie rien.

Critères (None = non vérifiable, jamais compté comme une réussite ni comme un échec) :
- plan : un plan journalisé, et un point de reprise (`step`) pour chacune de ses étapes ;
- etapes : aucune étape conclue en échec (préfixe FAILED_STEP : modèle en panne, délai dépassé, boucle) ;
- controles : contrôles automatiques exécutés (événement `checks`) et sans échec bloquant ;
- relecture : dernier avis du relecteur favorable ;
- livrables : chaque fichier que la consigne demande d'écrire existe, est un fichier ordinaire et n'est pas vide ;
- tests : pour une mission sur dépôt, dernière exécution de la suite de tests réussie ;
- annulation : aucune annulation demandée (sinon la mission finit « annulée », jamais « terminée »).
"""
from __future__ import annotations

import json
from pathlib import Path

FAILED_STEP = "ÉTAPE EN ÉCHEC"
TEXT = (".md", ".txt", ".py", ".json", ".csv", ".html", ".toml")


def _last(store, mid: int, kind: str):
    r = store.rows("SELECT data FROM events WHERE mission_id=? AND kind=? ORDER BY id DESC LIMIT 1", (mid, kind))
    return json.loads(r[0]["data"]) if r else None


def livrable(ws: Path, f: str) -> str | None:
    """None si le livrable est valable, sinon la raison."""
    p = Path(ws) / f
    if p.is_symlink():
        return f"{f} : lien symbolique"
    if not p.is_file():
        return f"{f} : absent"
    if p.stat().st_size == 0:
        return f"{f} : vide (0 octet)"
    if p.suffix in TEXT and not p.read_text(errors="replace").strip():
        return f"{f} : vide (blancs seulement)"
    return None


def criteres(store, mid: int, goal: str, ws: Path | None) -> dict:
    from .checks import requirements
    out: dict[str, dict] = {}

    def put(name: str, ok, detail: str):
        out[name] = {"ok": ok, "detail": detail}

    plan = _last(store, mid, "plan")
    steps = [json.loads(r["data"]) for r in store.rows("SELECT data FROM events WHERE mission_id=? AND kind='step' ORDER BY id", (mid,))]
    done = {s.get("n") for s in steps}
    if plan is None:
        put("plan", False, "aucun plan journalisé")
    else:
        missing = [i for i in range(1, len(plan.get("steps") or []) + 1) if i not in done]
        put("plan", not missing and bool(plan.get("steps")),
            f"{len(plan.get('steps') or [])} étape(s) prévue(s), " + (f"sans point de reprise : {missing}" if missing else "toutes validées"))
    failed = sorted({s.get("n") for s in steps if str(s.get("result", "")).startswith(FAILED_STEP)}, key=lambda x: (x is None, x))
    put("etapes", not failed, f"étape(s) en échec : {failed}" if failed else f"{len(done)} étape(s), aucune en échec")
    ck = _last(store, mid, "checks")
    # sans contrôle journalisé, rien n'est prouvé : « terminée » refusé
    put("controles", False if ck is None else bool(ck.get("ok")),
        "aucun contrôle automatique journalisé" if ck is None else
        ("aucun échec bloquant" if ck.get("ok") else "échec(s) bloquant(s) : " + "; ".join(
            c.get("detail", "")[:80] for c in ck.get("checks", []) if c.get("blocking"))[:400]))
    rv = _last(store, mid, "review")
    put("relecture", False if rv is None else bool(rv.get("ok")), "aucune relecture" if rv is None else
        ("favorable" if rv.get("ok") else "défavorable"))
    files = requirements(goal)["files"]
    if not files:
        put("livrables", None, "aucun livrable nommé dans la consigne")
    elif ws is None or not Path(ws).is_dir():
        put("livrables", None, f"espace de travail introuvable : {', '.join(files)} non vérifiables")
    else:
        bad = [x for x in (livrable(Path(ws), f) for f in files) if x]
        put("livrables", not bad, "; ".join(bad) if bad else f"{len(files)} livrable(s) présent(s) et non vide(s)")
    cancel = _last(store, mid, "cancel_requested")
    if cancel is not None:                               # mission 32 (19/11) : « terminée » malgré une annulation demandée
        put("annulation", False, f"annulation demandée ({str(cancel.get('reason', ''))[:80]}) : la mission ne peut finir « terminée »")
    start = _last(store, mid, "mission_start") or {}
    if start.get("repo"):
        t = _last(store, mid, "tests")
        put("tests", False if t is None else bool(t.get("ok")), "tests jamais lancés" if t is None else
            ("réussis" if t.get("ok") else f"en échec (code {t.get('rc')})"))
    manques = [f"{k} : {v['detail']}" for k, v in out.items() if v["ok"] is False]
    return {"ok": not manques, "criteres": out, "manques": manques,
            "non_verifiables": [k for k, v in out.items() if v["ok"] is None]}
