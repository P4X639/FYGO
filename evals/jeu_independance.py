#!/usr/bin/env python3
"""Contrôle d'indépendance d'un nouveau jeu de validation par rapport aux jeux précédents (protocole palier 5, V0.13).

Une question du nouveau jeu est REFUSÉE si :
  - son texte normalisé est identique à celui d'une question antérieure ;
  - sa similarité de mots (Jaccard sur les mots de 4 lettres et plus) avec une question antérieure atteint 0,8
    (entre 0,5 et 0,8 : même gabarit de question, seulement SIGNALÉ pour relecture) ;
  - elle partage un extrait oracle avec une question antérieure ET les mêmes clés attendues (même fait redemandé).
Un extrait oracle commun avec des clés différentes est seulement SIGNALÉ (un même passage peut porter plusieurs faits).

Usage : python3 evals/jeu_independance.py validation_set_7.json [--seuil 0.8]
Code de sortie 0 si aucune question refusée, 1 sinon. Ne fait aucun appel réseau ni modèle.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

EVALS = Path(__file__).resolve().parent


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s.-]", " ", t)).strip()


def mots(t: str) -> set[str]:
    return {m for m in norm(t).split() if len(m) >= 4}


def anterieurs(nouveau: str) -> list[Path]:
    return sorted(p for p in EVALS.glob("validation_set*.json") if p.name != nouveau) + \
        [p for p in [EVALS / "audit_set.json", EVALS / "assistant_v08_heldout.json"] if p.exists()]


def charger(p: Path) -> list[dict]:
    d = json.load(open(p))
    if isinstance(d, dict):
        d = d.get("questions") or d.get("items") or d.get("cases") or []
    return d if isinstance(d, list) else []


SIGNAL = 0.5


def controle(nouveau: str, seuil: float = 0.8) -> dict:
    neufs = charger(EVALS / nouveau)
    anciens = [(p.name, q) for p in anterieurs(nouveau) for q in charger(p) if isinstance(q, dict) and q.get("q")]
    refus, signal = [], []
    ids = [q["id"] for q in neufs]
    if len(ids) != len(set(ids)):
        refus.append({"id": "*", "motif": "identifiants en double dans le nouveau jeu"})
    for q in neufs:
        nq, mq = norm(q["q"]), mots(q["q"])
        oq, kq = set(q.get("oracle") or []), sorted(map(str, q.get("keys") or []))
        for src, a in anciens:
            if nq == norm(a["q"]):
                refus.append({"id": q["id"], "motif": f"texte identique à {src}:{a.get('id')}"}); break
            ma = mots(a["q"])
            j = len(mq & ma) / len(mq | ma) if mq | ma else 0.0
            if j >= seuil:
                refus.append({"id": q["id"], "motif": f"similarité {j:.2f} avec {src}:{a.get('id')}"}); break
            if j >= SIGNAL:  # même gabarit de question (« valeur par défaut de l'option … ») : à relire, pas refusé
                signal.append({"id": q["id"], "motif": f"similarité {j:.2f} avec {src}:{a.get('id')}"})
            commun = oq & set(a.get("oracle") or [])
            if commun:
                if kq and kq == sorted(map(str, a.get("keys") or [])):
                    refus.append({"id": q["id"], "motif": f"même extrait {sorted(commun)} et mêmes clés que {src}:{a.get('id')}"}); break
                signal.append({"id": q["id"], "motif": f"extrait {sorted(commun)} déjà utilisé par {src}:{a.get('id')}"})
    return {"jeu": nouveau, "questions": len(neufs), "comparees_a": len(anciens), "refusees": refus, "signalees": signal}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    seuil = float(sys.argv[sys.argv.index("--seuil") + 1]) if "--seuil" in sys.argv else 0.8
    if not args:
        sys.exit(__doc__)
    r = controle(args[0], seuil)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(1 if r["refusees"] else 0)
