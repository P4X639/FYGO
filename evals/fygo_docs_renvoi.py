#!/usr/bin/env python3
"""Notation complémentaire du jeu fygo_docs_20 (V0.20) : « juste avec renvoi pertinent ».
Strict (evals/v012_score.py) : clés + renvoi `[base · document #n/total]` valide. Le palier 4 cite souvent la SECTION
(« [Administrer FYGO OS — procédures > 11. Minuteurs…] ») ou le document (« [ADMINISTRATION.md #16/22] ») : ce renvoi est
compté pertinent s'il nomme le fichier ou le titre de section (texte après « > », normalisé) d'un extrait de fygo-docs
qui CONTIENT les clés (dans la base désignée, ici la nouvelle indexation). Lecture seule. Usage : python3 evals/fygo_docs_renvoi.py RAPPORT.json BASE_ORACLES.db"""
import json, re, sqlite3, sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_run import has_keys, abstains  # noqa: E402


def n(t):
    t = unicodedata.normalize("NFKD", t.lower().replace("’", "'"))
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c)))


def main():
    rap, db = json.load(open(sys.argv[1]))["resultats"], sqlite3.connect(sys.argv[2])
    jeu = {q["id"]: q for q in json.load(open(Path(__file__).parent / "fygo_docs_20.json"))["questions"]}
    out = {"justes_renvoi_pertinent": 0, "cles": 0, "abstentions": 0, "vides": 0, "detail": {}}
    for qid, q in jeu.items():
        x = rap[qid]["assistant_exp"]; t = x.get("texte") or ""
        porteurs = [r for r in db.execute("SELECT c.text, d.name FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id "
                                          "WHERE c.kb='fygo-docs'") if has_keys(r[0], q["keys"])]
        refs = {n(nm) for _, nm in porteurs} | {s for s in (n(tx.split("\n")[0].strip("[]").split(">")[-1].strip()) for tx, _ in porteurs) if len(s) > 6}
        renvoi = any(r in n(t) for r in refs)
        cles = has_keys(t, q["keys"])
        ok = cles and renvoi and not abstains(t)
        out["cles"] += cles; out["justes_renvoi_pertinent"] += ok
        out["abstentions"] += abstains(t); out["vides"] += not t.strip()
        out["detail"][qid] = {"cles": cles, "renvoi_pertinent": renvoi, "ok": ok}
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
