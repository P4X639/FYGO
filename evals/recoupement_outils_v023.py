#!/usr/bin/env python3
"""V0.23 chantier A — recoupement oracle (bibliothèque standard) ↔ moteur FYGO (fygo.dataset), par traduction MÉCANIQUE du
champ `calcul` en opération déclarative. Sert à valider l'oracle AVANT le gel (aucune stratégie n'est en jeu)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fygo.dataset import run  # noqa: E402

H = Path(__file__).resolve().parent
J = json.loads((H / "outils_v023.json").read_text())
ROOTS = [(H / "data_v023" / "jeux").resolve()]
FORM = {"montant_cmd": "m = [Quantité] * [Prix unitaire] * (1 - defaut(Remise, 0) / 100)", "note_ou_0": "n0 = defaut(Note, 0)"}


def filtres(spec):
    filt, calcs = [], []
    for col, o, v in spec.get("filtres", []):
        if o in ("annee", "trimestre", "mois"):
            calcs.append(f"p_{o} = {o}([{col}])")
            filt.append(f"p_{o} = {v}")
        elif o.startswith("date"):
            filt.append(f"{col} {o[4:]} {v}")
        else:
            filt.append(f"{col} {o} {v}")
    return filt, calcs


def one(spec):
    f = str(ROOTS[0] / spec["fichier"])
    filt, calcs = filtres(spec)
    if spec.get("manquants_de") or spec.get("lignes_brutes"):
        r = run({"type": "profil", "fichier": f, "normaliser": True, **({"filtres": filt} if filt else {}),
                 **({"calculs": calcs} if calcs else {})}, ROOTS)["resultat"]
        if spec.get("lignes_brutes"):
            return float(r.get("lignes_total") or r.get("lignes"))
        return float(next(c["manquants"] for c in r["colonnes"] if c["nom"] == spec["manquants_de"]))
    mes = spec.get("mesure")
    if spec.get("formule"):
        calcs.append(FORM[spec["formule"]])
        mes = FORM[spec["formule"]].split(" =")[0]
    op = {"type": "groupby", "fichier": f, "filtres": filt, "calculs": calcs, "dedoublonner": True, "normaliser": True}
    if spec.get("distincts"):
        op["agg"] = [f"distincts:{spec['distincts']}"]
        return float(run(op, ROOTS)["resultat"]["lignes"][0][0])
    a = f"{spec['agg']}:{mes}" if mes else "compte"
    op["agg"] = [a]
    if spec.get("par"):
        lab = f"{spec['agg']}({mes})" if mes else "compte(*)"
        op.update(by=[spec["par"]], tri=[f"{lab}:{spec.get('ordre', 'desc')}"])
        rows = [[x[0], float(x[1])] for x in run(op, ROOTS)["resultat"]["lignes"] if x[1] is not None]
        if spec.get("groupes"):
            rows = [x for x in rows if x[0] in spec["groupes"]]
        return rows[:spec.get("top", len(rows))]
    return float(run(op, ROOTS)["resultat"]["lignes"][0][0])


def main():
    bad = 0
    for d in J["donnees"]:
        specs = d["calcul"] if isinstance(d["calcul"], list) else [d["calcul"]]
        got = [one(s) for s in specs]
        a = d["attendu"]
        if "valeurs" in a:
            ok = all(abs(g - w) <= 0.01 for g, w in zip(got, a["valeurs"]))
        elif "classement" in a:
            g = got[0]
            ok = [x[0] for x in g] == [x[0] for x in a["classement"]] and all(abs(x[1] - y[1]) <= 0.01 for x, y in zip(g, a["classement"]))
        else:
            ok = abs(got[0] - a["valeur"]) <= 0.01
        bad += not ok
        print(d["id"], "OK" if ok else f"ÉCART fygo={got} oracle={a}")
    print("écarts :", bad, "/", len(J["donnees"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
