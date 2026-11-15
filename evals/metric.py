"""Métrique pour `fygo evolve measure --metric` : taux de réussite agentique en une ligne JSON.

Usage : python3 evals/metric.py <modèle> [jeu] [répétitions]      (jeu : controle par défaut)
S'exécute dans l'arbre mesuré (base ou clone) avec sa propre base de données ; le service
d'inférence est celui du dépôt principal (clé transmise par Evolution).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo import evals  # noqa: E402
from fygo.system import System  # noqa: E402

model = sys.argv[1]
split = sys.argv[2] if len(sys.argv) > 2 else "controle"
repeat = int(sys.argv[3]) if len(sys.argv) > 3 else 1
s = System()
r = evals.run_agentic(s.brain, s.store, model, record=False, repeat=repeat, split=None if split == "tout" else split,
                      log=lambda line: print(line, file=sys.stderr))
print(json.dumps({"score": r["total"], "n": r["n"], "tasks": r["tasks"]}))
