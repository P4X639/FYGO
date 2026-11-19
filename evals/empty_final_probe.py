#!/usr/bin/env python3
"""Réponses finales vides de FYGO Assistant — sonde directe du serveur de modèles (nuit du 19 au 20/11, docs/FIABILITE-ASSISTANT-2.md).

Deux temps, sur une COPIE de la base (FYGO_CONFIG = configuration dont `paths.data` est la copie) :

  record  Les questions données sont posées à FYGO Assistant **dans ce processus** (même code que l'adaptateur, sans HTTP).
          Chaque appel de `Brain.chat` est enregistré : historique exact envoyé au modèle, outils déclarés ou non, réponse
          (contenu, raisonnement, appels d'outils, finish_reason). Le texte reste dans le fichier de sortie (données de la
          documentation FYGO et d'un corpus public ; jamais de clé).
  replay  Pour chaque historique enregistré qui finit sur un tour **sans outil déclaré**, ou sur un tour intermédiaire (on
          supprime alors les outils pour se placer dans la condition du dernier tour), l'historique est renvoyé tel quel au
          serveur (http://127.0.0.1:8080/v1/chat/completions) en faisant varier un seul facteur à la fois :
          tools absent / tools présent / tools présent + tool_choice=none ; max_tokens ; effort de raisonnement ; historique
          aplati ou sans messages d'outil ; flux ; et `reasoning_format=none` pour lire le texte brut (canaux harmony).

La clé du serveur est lue dans le fichier configuré, jamais affichée. Usage :
  FYGO_CONFIG=… python3 evals/empty_final_probe.py record x-hom-09 x-fren-04 … > record.json
  python3 evals/empty_final_probe.py replay record.json [répétitions] > replay.json
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
log = lambda *a: print(*a, file=sys.stderr, flush=True)
URL = os.environ.get("FYGO_PROBE_LLM", "http://127.0.0.1:8080/v1/chat/completions")


def _key() -> str:
    from fygo.config import Config
    _, key = Config().endpoint("local")
    return key or ""


def post(payload: dict, timeout: float = 900) -> dict:
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {_key()}"})
    t0 = time.time()
    if payload.get("stream"):
        content, reasoning, calls, finish = [], [], 0, None
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for line in r:
                line = line.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                d = json.loads(line[5:])
                ch = (d.get("choices") or [{}])[0]
                delta = ch.get("delta") or {}
                content.append(delta.get("content") or "")
                reasoning.append(delta.get("reasoning_content") or "")
                calls += len(delta.get("tool_calls") or [])
                finish = ch.get("finish_reason") or finish
        return {"content": "".join(content), "reasoning": "".join(reasoning), "tool_calls": calls, "finish": finish,
                "seconds": round(time.time() - t0, 2), "tokens": None}
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    ch = data["choices"][0]
    m = ch["message"]
    return {"content": m.get("content") or "", "reasoning": m.get("reasoning_content") or "",
            "tool_calls": len(m.get("tool_calls") or []), "tool_names": [t["function"]["name"] for t in m.get("tool_calls") or []],
            "finish": ch.get("finish_reason"), "seconds": round(time.time() - t0, 2),
            "tokens": (data.get("usage") or {}).get("completion_tokens")}


# --- analyse du texte brut (reasoning_format=none) -------------------------------------------------------------------
CHANNEL = re.compile(r"<\|channel\|>(\w+)(?:\s+to=([\w.]+))?")


def channels(raw: str) -> dict:
    """Canaux harmony présents dans le texte brut : analysis / commentary / final, et destinataire éventuel (to=functions.x)."""
    found = CHANNEL.findall(raw or "")
    to = re.findall(r"to=([\w.]+)", raw or "")
    after_end = (raw or "").split("<|end|>", 1)[1] if "<|end|>" in (raw or "") else ""
    return {"canaux": [c for c, _ in found], "destinataires": to, "final": "final" in [c for c, _ in found],
            "texte_apres_analysis": len(after_end.strip()), "debut_apres_analysis": after_end.strip()[:120]}


def classify(r: dict) -> str:
    if r.get("error"):
        return "erreur"
    if r["tool_calls"]:
        return "appel_outil"
    if (r["content"] or "").strip():
        return "texte"
    return "vide_" + str(r["finish"])


# --- temps 1 : enregistrement ------------------------------------------------------------------------------------------
def record(ids: list[str]) -> dict:
    from chat.adapter import Adapter
    from fygo.system import System
    qs = {q["id"]: q for q in json.load(open(ROOT / "evals" / "validation_set_3.json"))["questions"]}
    s = System()
    a = Adapter(s, "http://127.0.0.1:8094")
    calls: list[dict] = []
    real = s.brain.chat

    def spy(category, messages, *, tools=None, **kw):
        r = real(category, messages, tools=tools, **kw)
        calls.append({"messages": copy.deepcopy(messages), "tools": copy.deepcopy(tools), "kw": {k: v for k, v in kw.items() if k in ("max_tokens", "model")},
                      "reponse": {"content": r["content"], "reasoning": r["reasoning"], "tool_calls": r["tool_calls"],
                                  "finish": r.get("finish_reason"), "tokens": (r.get("usage") or {}).get("completion_tokens")}})
        return r
    s.brain.chat = spy
    out = []
    for qid in ids:
        calls.clear()
        t0 = time.time()
        text = "".join(a.assistant.answer({"messages": [{"role": "user", "content": qs[qid]["q"]}]}))
        out.append({"id": qid, "q": qs[qid]["q"], "secondes": round(time.time() - t0, 1), "reponse": text, "appels": list(calls),
                    "tour_final_sans_outil": bool(calls) and calls[-1]["tools"] is None,
                    "vide": "n'a pas conclu" in text})
        log(qid, "appels", len(calls), "final sans outil" if out[-1]["tour_final_sans_outil"] else "", "VIDE" if out[-1]["vide"] else "")
    return {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "questions": out}


# --- temps 2 : rejeu ---------------------------------------------------------------------------------------------------
def strip_tools(messages: list[dict]) -> list[dict]:
    """Historique sans aucun message d'outil ni appel d'outil (système + échanges en texte)."""
    return [{"role": m["role"], "content": m.get("content") or ""} for m in messages
            if m["role"] == "system" or (m["role"] in ("user", "assistant") and not m.get("tool_calls"))]


def variants(messages: list[dict], tools: list[dict], model: str) -> dict[str, dict]:
    from chat.assistant import conclusion_messages, FINAL
    base = {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": 4096}
    return {
        "prod": base,                                                         # condition exacte du dernier tour de production
        "brut": {**base, "reasoning_format": "none"},                         # texte brut : canaux harmony
        "outils_presents": {**base, "tools": tools},
        "outils_choice_none": {**base, "tools": tools, "tool_choice": "none"},
        "outils_choice_none_brut": {**base, "tools": tools, "tool_choice": "none", "reasoning_format": "none"},
        "max_tokens_16k": {**base, "max_tokens": 16384},
        "effort_low": {**base, "chat_template_kwargs": {"reasoning_effort": "low"}},
        "effort_high": {**base, "chat_template_kwargs": {"reasoning_effort": "high"}},
        "flux": {**base, "stream": True},
        "aplati": {**base, "messages": conclusion_messages(messages)},
        "sans_outil_hist": {**base, "messages": strip_tools(messages)},
        "temp_0": {**base, "temperature": 0.0},
        # candidats de correctif : consigne explicite de conclusion ajoutée à l'historique, effort « low », combinaisons
        "consigne": {**base, "messages": messages + [{"role": "user", "content": FINAL}]},
        "consigne_low": {**base, "messages": messages + [{"role": "user", "content": FINAL}],
                         "chat_template_kwargs": {"reasoning_effort": "low"}},
        "aplati_low": {**base, "messages": conclusion_messages(messages), "chat_template_kwargs": {"reasoning_effort": "low"}},
    }


def replay(path: str, reps: int = 2, only: list[str] | None = None) -> dict:
    rec = json.load(open(path))
    rows = []
    for q in rec["questions"]:
        # dernier appel sans outil (s'il existe), sinon le dernier historique après un résultat d'outil
        targets = [(i, c) for i, c in enumerate(q["appels"]) if c["tools"] is None]
        if not targets:
            withtool = [(i, c) for i, c in enumerate(q["appels"]) if c["messages"][-1]["role"] == "tool"]
            targets = withtool[-1:]
        tools_ref = next((c["tools"] for c in q["appels"] if c["tools"]), [])
        for i, c in targets:
            model = c["kw"].get("model") or "gpt-oss-20b"
            for name, payload in variants(c["messages"], tools_ref, model).items():
                if only and name not in only:
                    continue
                for k in range(reps):
                    try:
                        r = post(payload)
                    except Exception as e:                 # noqa: BLE001 — on garde la trace de l'erreur
                        r = {"error": f"{type(e).__name__}: {str(e)[:200]}", "content": "", "reasoning": "", "tool_calls": 0, "finish": None}
                    row = {"id": q["id"], "appel": i, "origine_vide": not (c["reponse"]["content"] or "").strip() and not c["reponse"]["tool_calls"],
                           "variante": name, "rep": k, "issue": classify(r), "finish": r.get("finish"), "tokens": r.get("tokens"),
                           "content_chars": len(r.get("content") or ""), "reasoning_chars": len(r.get("reasoning") or ""),
                           "tool_names": r.get("tool_names"), "seconds": r.get("seconds"), "error": r.get("error")}
                    if payload.get("reasoning_format") == "none":
                        row["brut"] = channels(r.get("content") or "")
                        row["brut_fin"] = (r.get("content") or "")[-300:]
                    row["contenu_debut"] = (r.get("content") or "")[:200]
                    rows.append(row)
                    if os.environ.get("FYGO_PROBE_JSONL"):           # trace au fil de l'eau (survit à une interruption)
                        with open(os.environ["FYGO_PROBE_JSONL"], "a") as f:
                            f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    log(q["id"], i, name, k, row["issue"], row["finish"], row["tokens"], row.get("brut", {}).get("canaux"))
    summary: dict[str, dict] = {}
    for r in rows:
        s = summary.setdefault(r["variante"], {})
        s[r["issue"]] = s.get(r["issue"], 0) + 1
    return {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "source": path, "repetitions": reps, "resume": summary, "essais": rows}


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("record", "replay"):
        sys.exit(__doc__)
    if sys.argv[1] == "record":
        print(json.dumps(record(sys.argv[2:]), ensure_ascii=False, indent=1))
    else:
        only = os.environ.get("FYGO_PROBE_ONLY")
        print(json.dumps(replay(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2, only.split(",") if only else None),
                         ensure_ascii=False, indent=1))
