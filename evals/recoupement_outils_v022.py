#!/usr/bin/env python3
"""V0.22 chantier C — recoupement oracle (bibliothèque standard) ↔ moteur FYGO (fygo.dataset), scénario par scénario, par
traduction MÉCANIQUE du champ `calcul` en opération déclarative. Sert à valider l'oracle avant le gel, et le moteur."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fygo.dataset import run  # noqa: E402

H = Path(__file__).resolve().parent
J = json.loads((H / "outils_v022.json").read_text())
ROOTS = [(H / "data_v022" / "jeux").resolve()]
FORM = {"ca_ventes": "ca = [Quantité] * [Prix unitaire] * (1 - defaut(Remise, 0) / 100)",
        "cout_horaire": "ch = [Coût] / ([Durée (min)] / 60)", "quantite_ou_0": "q0 = defaut([Quantité], 0)"}


def op_of(spec):
    f = str(ROOTS[0] / spec["fichier"])
    if spec.get("manquants_de"):
        return {"type": "profil", "fichier": f, "normaliser": True}, None
    filt, calcs = [], []
    for col, o, v in spec.get("filtres", []):
        if o in ("annee", "trimestre", "mois"):
            calcs.append(f"p_{o} = {o if o != 'annee' else 'annee'}([{col}])")
            filt.append(f"p_{o} = {v}")
        elif o.startswith("date"):
            filt.append(f"{col} {o[4:]} {v}")
        else:
            filt.append(f"{col} {o} {v}")
    mes = spec.get("mesure")
    if spec.get("formule"):
        calcs.append(FORM[spec["formule"]])
        mes = FORM[spec["formule"]].split(" =")[0]
    op = {"fichier": f, "filtres": filt, "calculs": calcs, "dedoublonner": True, "normaliser": True}
    if spec.get("lignes"):
        op.update(type="lignes", colonnes=[spec["lignes"], mes], tri=[f"{mes}:desc"], top=spec["top"])
        return op, "lignes"
    if spec.get("distincts"):
        op.update(type="groupby", agg=[f"distincts:{spec['distincts']}"])
        return op, "scalaire"
    a = f"{spec['agg']}:{mes}" if mes else "compte"
    op.update(type="groupby", agg=[a])
    if spec.get("par"):
        lab = op_label = f"{spec['agg']}({mes})" if mes else "compte(*)"
        op.update(by=[spec["par"]], tri=[f"{op_label}:{spec.get('ordre', 'desc')}"], top=spec.get("top"))
        return op, "classement"
    return op, "scalaire"


def main():
    bad = 0
    for d in J["donnees"]:
        op, kind = op_of(d["calcul"])
        r = run(op, ROOTS)["resultat"]
        if op["type"] == "profil":
            got = next(c["manquants"] for c in r["colonnes"] if c["nom"] == d["calcul"]["manquants_de"])
            want = d["attendu"]["valeur"]
        elif kind == "lignes":
            got = [x[0] for x in r["lignes"]]
            want = d["attendu"]["identifiants"]
        elif kind == "classement":
            got = [[x[0], round(float(x[1]), 6)] for x in r["lignes"]]
            want = d["attendu"]["classement"]
        else:
            got, want = r["lignes"][0][0], d["attendu"]["valeur"]
        ok = (got == want) if not isinstance(want, float) else abs(float(got) - want) <= 0.01
        if isinstance(want, list) and want and isinstance(want[0], list):
            ok = [g[0] for g in got] == [w[0] for w in want] and all(abs(g[1] - w[1]) <= 0.01 for g, w in zip(got, want))
        bad += not ok
        print(d["id"], "OK " if ok else "ÉCART", got if not ok else "", want if not ok else "")
    print("écarts :", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
