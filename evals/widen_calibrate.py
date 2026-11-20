#!/usr/bin/env python3
"""Étalonnage de l'élargissement automatique (FYGO_CHAT_WIDEN, chat/experimental.py) sur le jeu de DÉVELOPPEMENT
evals/base_choice_dev.json (jamais sur les jeux de validation 3 et 4).

Pour chaque question à base connue et chaque base B du choix automatique, on simule « le modèle a cherché dans B » :
  ici = recherche dans B (k=3) ; ailleurs = recherche dans les autres bases (k=3), scores du modèle de reclassement.
  - B fausse  : l'élargissement est UTILE s'il ajoute un extrait d'une bonne base (rappel) ;
  - B juste   : tout ajout est du BRUIT (faux déclenchement).
  - questions sans réponse : tout ajout est du bruit.
Grille de (plancher, écart). Lecture seule ; aucune donnée écrite. Usage : FYGO_CONFIG=… python3 evals/widen_calibrate.py > rapport.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chat.experimental import widen_pick  # noqa: E402
from fygo.system import System  # noqa: E402

LOS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
MARGINS = [0.0, 0.1, 0.2, 0.3, 0.4]


def main():
    s = System()
    k = s.knowledge
    bases = k.auto_names()
    qs = json.loads((ROOT / "evals" / "base_choice_dev.json").read_text())["questions"]
    cases = []
    for q in qs:
        for b in bases:
            others = [x for x in bases if x != b]
            here = k.search(q["q"], [b], k=3)["hits"]
            there = k.search(q["q"], others, k=3)["hits"]
            strip = lambda hs: [{"kb": h["kb"], "rerank": h.get("rerank")} for h in hs]
            cases.append({"id": q["id"], "cat": q["cat"], "bonnes": q["bases"], "base": b, "ici": strip(here), "ailleurs": strip(there)})
        print(q["id"], file=sys.stderr, flush=True)
    grid = []
    for lo in LOS:
        for m in MARGINS:
            utile = fausse = bruit_juste = juste = bruit_sans = sans = 0
            for c in cases:
                got = widen_pick(c["ici"], c["ailleurs"], lo=lo, margin=m)
                if not c["bonnes"]:
                    sans += 1
                    bruit_sans += bool(got)
                elif c["base"] in c["bonnes"]:
                    juste += 1
                    bruit_juste += bool(got)
                else:
                    fausse += 1
                    utile += any(g["kb"] in c["bonnes"] for g in got)
            grid.append({"plancher": lo, "ecart": m, "rappel_base_fausse": round(utile / fausse, 3),
                         "bruit_base_juste": round(bruit_juste / juste, 3), "bruit_sans_reponse": round(bruit_sans / max(sans, 1), 3),
                         "n": {"fausse": fausse, "juste": juste, "sans": sans}})
    json.dump({"bases": bases, "grille": grid, "cas": cases}, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
