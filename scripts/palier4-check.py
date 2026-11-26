#!/usr/bin/env python3
"""Contrôle préalable du palier 4 (option `[knowledge] cite_labels`) — LECTURE SEULE, n'active rien (19/11).

Sur la vraie base documentaire (var/fygo.db, ouverte en lecture seule) :
  1. état de l'option : fygo.toml, environnement du service `fygo-chat-adapter` (doit être désactivée avant le palier 4) ;
  2. inventaire des documents homonymes de chaque base et des libellés qu'ils recevraient (« analyse-csv/SKILL.md ») ;
  3. pour chaque extrait de ces documents : le renvoi LIBELLÉ `[kb · libellé #n/of]` se résout vers ce document et cet
     extrait exactement (find_chunk) ; le renvoi de PRODUCTION `[kb · nom #n/of]` se résout vers lui ou vers rien —
     jamais vers un autre document (résolution stricte, en service depuis le palier 3) ;
  4. compatibilité de retour arrière : les renvois au nom seul déjà écrits dans des conversations restent traités par la
     même résolution, que l'option soit active ou non (find_chunk ne dépend pas de l'option).
Usage : python3 scripts/palier4-check.py > var/reports/jour19-palier4-controle.json   (code 0 si tout est conforme)
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import sqlite3
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.knowledge import find_chunk, labels_for  # noqa: E402


class RO:
    """Accès en lecture seule, même interface `rows` que fygo.store.Store."""
    def __init__(self, path: Path):
        self.c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.c.row_factory = sqlite3.Row

    def rows(self, sql, args=()):
        return [dict(r) for r in self.c.execute(sql, args)]


def service_env() -> dict:
    try:
        r = subprocess.run(["systemctl", "--user", "show", "fygo-chat-adapter", "-p", "Environment", "-p", "MainPID"],
                           capture_output=True, text=True, timeout=10)
        props = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
        pid = props.get("MainPID", "0")
        env = (Path(f"/proc/{pid}/environ").read_bytes().split(b"\0") if pid not in ("", "0") else [])
        names = sorted(e.split(b"=", 1)[0].decode() for e in env if e.startswith(b"FYGO_"))     # noms seulement, jamais les valeurs
        return {"pid": pid, "variables_FYGO": names, "FYGO_CITE_LABELS": "FYGO_CITE_LABELS" in names}
    except Exception as e:
        return {"erreur": f"{type(e).__name__}: {e}"}


def main() -> int:
    cfg = tomllib.loads((ROOT / "fygo.toml").read_text())
    st = RO(ROOT / "var" / "fygo.db")
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": "lecture seule",
           "option": {"fygo.toml [knowledge] cite_labels": cfg.get("knowledge", {}).get("cite_labels", "absente"),
                      "service": service_env()}, "bases": {}}
    ok = True
    groups = st.rows("SELECT kb, name, COUNT(*) AS n FROM kb_docs GROUP BY kb, name HAVING n > 1 ORDER BY kb, name")
    for g in groups:
        docs = st.rows("SELECT id, source FROM kb_docs WHERE kb=? AND name=?", (g["kb"], g["name"]))
        lab = labels_for(st, g["kb"], [g["name"]])
        entry = {"nom": g["name"], "documents": len(docs), "libelles": sorted(lab.values()), "extraits": 0,
                 "libelle_exact": 0, "production_exact": 0, "production_sans_lien": 0, "production_autre_document": 0}
        if len(set(lab.values())) != len(docs):
            ok = False
            entry["defaut"] = "libellés non uniques"
        for d in docs:
            for ch in st.rows("SELECT id, n, of FROM kb_chunks WHERE doc_id=?", (d["id"],)):
                entry["extraits"] += 1
                hit = find_chunk(st, g["kb"], lab[d["id"]], ch["n"], ch["of"])
                entry["libelle_exact"] += bool(hit and hit["id"] == ch["id"])
                prod = find_chunk(st, g["kb"], g["name"], ch["n"], ch["of"])
                if prod is None:
                    entry["production_sans_lien"] += 1
                elif prod["id"] == ch["id"]:
                    entry["production_exact"] += 1
                else:
                    entry["production_autre_document"] += 1
        ok &= entry["libelle_exact"] == entry["extraits"] and entry["production_autre_document"] == 0
        out["bases"].setdefault(g["kb"], []).append(entry)
    tot = lambda k: sum(e[k] for es in out["bases"].values() for e in es)
    out["synthese"] = {"noms_homonymes": len(groups), "extraits": tot("extraits"), "libelle_exact": tot("libelle_exact"),
                       "production_exact": tot("production_exact"), "production_sans_lien": tot("production_sans_lien"),
                       "production_autre_document": tot("production_autre_document"),
                       "option_inactive": out["option"]["fygo.toml [knowledge] cite_labels"] in ("absente", False)
                       and not out["option"]["service"].get("FYGO_CITE_LABELS")}
    out["conforme"] = bool(ok)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
