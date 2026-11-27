"""Développement HORS modèle (règles seules) : rejoue plan/compose comme data_direct sur un jeu, note avec le juge du harnais.
Usage : python3 horsmodele.py CLONE JEU.json [ids]"""
import json, sys, re
from pathlib import Path
C = Path(sys.argv[1]); sys.path[:0] = [str(C / "evals"), str(C)]
from chat import dataplan as P, tools as T
import outils_v023_eval as E
jeu = json.loads(Path(sys.argv[2]).read_text())
import os; R = (Path(sys.argv[2]).parent / os.environ.get("DOSSIER", jeu.get("dossier", "data_v023/jeux"))).resolve()
T._data_roots = lambda a: [R]
only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
ok = n = 0
for kind in ("donnees", "clarification", "invalides"):
    for x in jeu.get(kind, []):
        if only and x["id"] not in only: continue
        q = x["question"]; name = P.FICHIER.findall(q)
        if not name: print(x["id"], "pas de fichier"); continue
        try:
            text = P.repondre_hors_modele(q, str(R / name[0]), [R], T._data_limits(), lambda o, a: {"data_query": T._data_query, "data_profile": T._data_profile}[o](None, a, ""))
        except Exception as e:
            text = f"(exception {type(e).__name__}: {e})"
        if kind == "donnees":
            att = x["attendu"]
            good = all(i in text for i in att["identifiants"]) if "identifiants" in att else E.judge(text, att) in ("juste", "arrondi")
        elif kind == "clarification":
            nb = P.norm(text); good = bool(E.CLARIF.search(text)) or all(P.norm(c) in nb for c in x["candidats"])
        else: good = re.search(x["motif"], text) is not None
        n += 1; ok += good
        if not good or only: print("ÉCHEC" if not good else "ok", x["id"], q, "\n   ", text[:400].replace("\n", " / "))
print(f"{ok}/{n}")
