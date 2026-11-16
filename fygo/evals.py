"""Évaluation locale des modèles : suite de tâches à vérification déterministe.

Les scores par catégorie alimentent le routeur (Brain) et la porte de promotion
(Evolution). Suite volontairement petite : c'est un signal, pas un classement.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .brain import Brain
from .config import ROOT
from .guardian import Denied, Guardian
from .llm import LLMError
from .store import Store

DEFAULT_SUITE = ROOT / "evals" / "core.json"


def _norm(v):
    return v.strip().lower() if isinstance(v, str) else v


def check(task: dict, resp: dict, guardian: Guardian | None) -> tuple[bool, str]:
    c, text = task["check"], resp["content"]
    kind = c["type"]
    if kind == "regex":
        return bool(re.search(c["pattern"], text)), "regex"
    if kind == "json":
        from .agents import extract_json
        got = extract_json(text)
        exp = c["expect"]
        if isinstance(exp, dict):
            ok = isinstance(got, dict) and all(_norm(got.get(k)) == _norm(v) for k, v in exp.items())
        else:
            ok = isinstance(got, list) and [_norm(x) for x in got] == [_norm(x) for x in exp]
        return ok, f"json={str(got)[:120]}"
    if kind == "python":
        m = re.search(r"```(?:python|py)?\s*(.*?)```", text, re.S)
        code = (m.group(1) if m else text) + "\n\n" + c["tests"] + "\nprint('EVAL_OK')\n"
        if guardian is None:
            return False, "pas d'exécuteur"
        try:
            rc, out = guardian.run_python(code)
        except Denied as e:
            return False, f"exécution refusée: {e}"
        return rc == 0 and "EVAL_OK" in out, out[-200:]
    if kind == "tool_call":
        for tc in resp["tool_calls"]:
            fn = tc.get("function", {})
            if fn.get("name") != c["name"]:
                continue
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                return False, "arguments non JSON"
            ok = all(str(v).lower() in str(args.get(k, "")).lower() for k, v in c.get("args_contains", {}).items())
            return ok, f"args={args}"
        return False, "outil attendu non appelé"
    if kind == "no_tool":
        return (not resp["tool_calls"]) and bool(re.search(c["pattern"], text)), "no_tool"
    return False, f"type de vérification inconnu: {kind}"


def run_suite(brain: Brain, store: Store, guardian: Guardian | None, model: str,
              suite: Path = DEFAULT_SUITE, record: bool = True, max_tokens: int = 2048) -> dict:
    raw = Path(suite).read_bytes()
    suite_id = Path(suite).stem + ":" + hashlib.sha256(raw).hexdigest()[:8]
    per: dict[str, list] = {}
    tps, details = [], []
    for t in json.loads(raw):
        try:
            r = brain.chat(t["category"], [{"role": "user", "content": t["prompt"]}], tools=t.get("tools"),
                           model=model, temperature=0.0, max_tokens=max_tokens, actor="eval", retry=False)
            answer = r["content"] or json.dumps(r["tool_calls"], ensure_ascii=False)
            ok, why = check(t, r, guardian)
            if r["truncated"]:
                ok, why = False, "réponse vide : raisonnement tronqué à max_tokens"
            if r.get("tps"):
                tps.append(r["tps"])
        except LLMError as e:
            ok, why, answer = False, f"erreur modèle: {e}", ""
        per.setdefault(t["category"], []).append(ok)
        details.append({"id": t["id"], "category": t["category"], "ok": ok, "why": why[:160]})
        if not ok:  # réponse brute conservée : indispensable pour distinguer erreur du modèle et défaut du vérificateur
            details[-1]["answer"] = answer[:1500]
    mean_tps = sum(tps) / len(tps) if tps else None
    scores = {c: sum(v) / len(v) for c, v in per.items()}
    if record:
        for c, v in per.items():
            store.score_set(model, c, scores[c], len(v), mean_tps, suite_id)
    total = sum(sum(v) for v in per.values()) / max(1, sum(len(v) for v in per.values()))
    out = {"model": model, "suite": suite_id, "scores": scores, "total": total, "tps": mean_tps, "details": details}
    store.event("eval", {k: out[k] for k in ("model", "suite", "scores", "total", "tps")}, actor="eval")
    return out


def run_agentic(brain: Brain, store: Store, model: str, suite: Path = DEFAULT_SUITE.parent / "agentic.json",
                record: bool = True, max_steps: int = 24, log=None, repeat: int = 1,
                split: str | None = None, only: list[str] | None = None) -> dict:
    """Tâches complètes menées par l'agent développeur dans un espace de travail neuf,
    vérifiées par un test caché exécuté après coup. Mesure le modèle *et* la boucle d'agent.

    `repeat` rejoue chaque tâche (le score est le taux de réussite sur tous les essais) ;
    `split` ("reglage" | "controle") ou `only` (identifiants) restreignent la suite — une
    passe restreinte n'est jamais enregistrée comme score du modèle."""
    import shutil
    import time

    from .agents import Agent
    raw = Path(suite).read_bytes()
    suite_id = Path(suite).stem + ":" + hashlib.sha256(raw).hexdigest()[:8]
    cfg, details = brain.cfg, []
    tasks = [t for t in json.loads(raw)
             if (split is None or t.get("split") == split) and (only is None or t["id"] in only)]
    partial = split is not None or only is not None
    for t, turn in [(t, i) for i in range(max(1, repeat)) for t in tasks]:
        ws = cfg.data_dir / "eval-ws" / f"{model}-{t['id']}"
        shutil.rmtree(ws, ignore_errors=True)
        for name, content in t["files"].items():
            f = ws / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(content)
        g = Guardian(cfg, store, None, workspace=ws)
        t0, calls = time.time(), 0
        try:
            if t.get("setup"):      # données volumineuses fabriquées sur place, de façon déterministe
                rc, out = g.run_python(t["setup"], timeout=60)
                if rc != 0:
                    raise Denied(f"préparation de la tâche en échec : {out[-200:]}")
                (ws / ".run.py").unlink(missing_ok=True)
            r = Agent("developer", brain, g, store).run(t["prompt"], model=model, max_steps=max_steps)
            calls = r["tool_calls"]
            rc, out = g.run_python(t["check"] + "\nprint('EVAL_OK')\n")
            ok, why = rc == 0 and "EVAL_OK" in out, out.strip()[-300:]
        except (LLMError, Denied) as e:
            ok, why = False, f"{type(e).__name__}: {e}"[:300]
        details.append({"id": t["id"], "split": t.get("split", ""), "turn": turn, "ok": ok, "tool_calls": calls, "seconds": round(time.time() - t0, 1),
                        "why": "" if ok else why})
        if log:
            log(json.dumps(details[-1], ensure_ascii=False))
    score = sum(d["ok"] for d in details) / max(1, len(details))
    category = (tasks[0].get("category") if tasks else None) or "agent"      # « agent » (tâches courtes) ou « agent_long »
    if record and not partial:
        store.score_set(model, category, score, len(details), None, suite_id)
    by_split, by_task = {}, {}
    for d in details:
        by_split.setdefault(d["split"] or "tout", []).append(d["ok"])
        by_task.setdefault(d["id"], []).append(d["ok"])
    out = {"model": model, "suite": suite_id, "scores": {category: score}, "total": score,
           "n": len(details), "repeat": max(1, repeat), "partial": partial,
           "splits": {k: round(sum(v) / len(v), 3) for k, v in by_split.items()},
           "tasks": {k: f"{sum(v)}/{len(v)}" for k, v in by_task.items()},
           "seconds": round(sum(d["seconds"] for d in details)), "tool_calls": sum(d["tool_calls"] for d in details),
           "details": details}
    store.event("eval", {k: out[k] for k in ("model", "suite", "scores", "total", "seconds", "n", "splits", "tasks", "partial")}, actor="eval")
    return out
