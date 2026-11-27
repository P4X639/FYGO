#!/usr/bin/env python3
"""V0.20 (chantier A) : causes des refus injustifiés et des abstentions, lecture seule.
Pour chaque réponse classée « refus injustifié » (v012_score.judge_plus), distingue :
  - OUTIL   : aucune recherche documentaire (outil non documentaire : dossiers, etc.) ;
  - BASE    : échec de récupération, toutes les recherches restreintes à des bases qui ne contiennent pas l'oracle ;
  - RANG    : échec de récupération, la bonne base a été cherchée mais l'extrait oracle n'a jamais été reçu ;
  - EXCES   : abstention excessive, l'extrait oracle a été reçu (consulté ou cité) et le modèle s'est abstenu ;
et, avec --serveur, si une recherche SERVEUR sans base (choix automatique, k=6) sur la question brute remonte l'oracle
(« récupérable »). La connaissance absente (questions « abstenir ») est comptée à part : abstention juste ou absence inventée.
Usage : FYGO_CONFIG=fygo-eval.toml python3 evals/diag_refus.py [--serveur] JEU:rapport[,rapport] …"""
import json, re, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "evals"))
import v012_score as S  # noqa: E402
import fiab2_score as F  # noqa: E402
EXT = re.compile(r"/extrait/(\d+)")


def main(argv):
    serveur = "--serveur" in argv
    args = [a for a in argv if not a.startswith("--")]
    st = F.RO(F.base_evaluee())
    kbs_of = {r["id"]: r["kb"] for r in st.rows("SELECT id, kb FROM kb_chunks")}
    sysm = None
    if serveur:
        from fygo.system import System
        sysm = System()
    out, tot = [], Counter()
    for a in args:
        jeu, reps = a.split(":", 1)
        Q = S.load_set(jeu)
        for rp in reps.split(","):
            d = json.load(open(rp))
            for qid, r in d["resultats"].items():
                x = r.get("assistant_exp") or r.get("assistant")
                q = Q.get(qid)
                if not x or not q:
                    continue
                j = S.judge_plus(st, x, q)
                if q["attendu"] == "abstenir":
                    tot["absente:" + ("abstention juste" if j["abst"] else "absence inventée" if j["hallucination_absence"] else "autre")] += 1
                    continue
                if not j["refus_injustifie"]:
                    continue
                full = x.get("texte_complet") or x.get("texte") or ""
                seen = {int(i) for i in EXT.findall(full)}
                req = x.get("requetes") or []
                kbs = {r_.get("kb") or "auto" for r_ in req}
                okb = {kbs_of.get(o) for o in q["oracle"]}
                if not req:
                    cause = "OUTIL"
                elif set(q["oracle"]) & seen:
                    cause = "EXCES"
                elif "auto" not in kbs and not (okb & kbs):
                    cause = "BASE"
                else:
                    cause = "RANG"
                row = {"jeu": jeu, "rapport": Path(rp).name, "id": qid, "cat": q["cat"], "cause": cause,
                       "bases_cherchees": sorted(kbs), "bases_oracle": sorted(b for b in okb if b),
                       "oracle_recu": sorted(set(q["oracle"]) & seen), "manque": sorted(set(q["oracle"]) - seen)}
                if serveur:
                    hits = sysm.knowledge.search(q["q"], sysm.knowledge.auto_names(), k=6)["hits"]
                    ids = {r_["id"] for h in hits for r_ in st.rows(
                        "SELECT c.id FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.kb=? AND d.name=? AND c.n=?",
                        (h["kb"], h["name"], h["n"]))}
                    row["recuperable_serveur"] = sorted(set(q["oracle"]) & ids)
                out.append(row)
                tot[cause] += 1
    print(json.dumps({"totaux": dict(tot), "refus": out}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
