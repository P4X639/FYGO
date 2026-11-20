"""Appel DIRECT des outils du chat data_profile / data_query (sans modèle, sans service, sans base FYGO) : montre la sortie
bornée réellement rendue au modèle. Usage : python3 outil_chat.py RACINE_DOCSPACE"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from chat import tools as T            # noqa: E402
from fygo.config import Config         # noqa: E402

root = sys.argv[1]
cfg = Config(overrides={"docspace.roots": [root], "chat.outils_donnees": True})
a = SimpleNamespace(s=SimpleNamespace(cfg=cfg), owner=lambda: True)
f = f"{root}/synth/ventes.xlsx"
out = {"outils_proposes": [t.name for t in T.REGISTRY if t.name.startswith("data_") and t.available(a)],
       "data_query_groupby": json.loads(T._data_query(a, {"fichier": f, "operation": "groupby", "by": ["region"],
                                                           "agg": ["somme:unites", "mediane:unites"], "tri": ["somme(unites):desc"]}, "")),
       "data_query_lignes_borne": json.loads(T._data_query(a, {"fichier": f, "operation": "lignes", "colonnes": ["id", "date"]}, ""))}
try:
    T._data_profile(a, {"fichier": "/etc/hostname"}, "")
except Exception as e:                  # noqa: BLE001
    out["refus_hors_racine"] = f"{type(e).__name__}: {e}"
off = SimpleNamespace(s=SimpleNamespace(cfg=Config(overrides={"docspace.roots": [root]})), owner=lambda: True)
out["sans_reglage_outils_proposes"] = [t.name for t in T.REGISTRY if t.name.startswith("data_") and t.available(off)]
print(json.dumps(out, ensure_ascii=False, indent=1))
