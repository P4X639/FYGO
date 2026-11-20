#!/usr/bin/env python3
"""Faux déclenchements de chat/clarify.py sur TOUTES les questions des jeux d'évaluation (hors ligne, sans modèle)."""
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chat.clarify import needs_clarification  # noqa: E402

hits, total, attendus = [], 0, []
for f in sorted(glob.glob(str(ROOT / "evals" / "*.json"))):
    try:
        d = json.load(open(f))
    except ValueError:
        continue
    qs = d.get("questions") if isinstance(d, dict) else d
    if not isinstance(qs, list):
        continue
    for q in qs:
        if not isinstance(q, dict):
            continue
        text = q.get("q") or q.get("prompt") or q.get("question")
        if not isinstance(text, str):
            continue
        total += 1
        amb = q.get("attendu") == "clarifier" or "ambig" in str(q.get("cat", ""))
        if needs_clarification(text):
            hits.append({"jeu": Path(f).name, "id": q.get("id"), "q": text, "ambigue_attendue": amb})
        elif q.get("attendu") == "clarifier":
            attendus.append({"jeu": Path(f).name, "id": q.get("id"), "q": text})
print(json.dumps({"questions": total, "declenchements": hits, "clarifications_attendues_manquees": attendus}, ensure_ascii=False, indent=1))
