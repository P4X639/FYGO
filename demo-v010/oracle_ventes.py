#!/usr/bin/env python3
"""ORACLE indépendant du cas pratique « ventes » (FYGO Data V0.10). N'importe PAS `fygo` : lecture CSV par le module `csv`,
calculs en Python pur, règles écrites ici et dans docs/DATA-V010.md.

Usage : python3 demo-v010/oracle_ventes.py ventes.csv > attendu.json

Règles (identiques à celles déclarées à FYGO, mais implémentées séparément) :
1. Manquant : cellule vide (après retrait des espaces) ou marqueur NA, N/A, null, - (casse ignorée).
2. Doublons : lignes identiques sur toutes les colonnes (espaces de bord retirés, après la règle 1) ; la première
   occurrence est gardée, les suivantes retirées.
3. CA d'une ligne = quantite × prix_unitaire × (1 − remise), dans cet ordre de calcul. Si l'une des trois variables manque,
   la ligne n'a pas de CA (exclue des sommes) ; la cause comptée est la PREMIÈRE variable manquante dans l'ordre
   quantite, prix_unitaire, remise.
4. Région manquante → groupe « (vide) » (sa ligne compte dans le total). Date manquante → mois « (vide) ».
5. Sommes par math.fsum ; quartiles « inclusifs » (interpolation linéaire, = QUARTILE.INCLUS) ; z-score avec l'écart-type
   d'échantillon (n − 1), seuil 3 ; IQR 1,5.
"""
import csv
import json
import math
import sys
from datetime import date

MISSING = {"", "na", "n/a", "null", "-"}


def miss(x: str) -> bool:
    return x.strip().lower() in MISSING


def num(x: str):
    x = x.strip()
    return float(x.replace(",", ".")) if ("," in x or "." in x) else int(x)


def quartiles(xs):
    s = sorted(xs)
    n = len(s)

    def q(p):
        h = (n - 1) * p
        lo = math.floor(h)
        return s[lo] + (h - lo) * (s[min(lo + 1, n - 1)] - s[lo])
    return q(0.25), q(0.75)


def main(path: str) -> dict:
    with open(path, encoding="utf-8", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        raw = [r for r in rd]
    norm = [tuple("" if miss(x) else x.strip() for x in r) for r in raw]
    seen, kept, dup = set(), [], []
    for i, r in enumerate(norm):
        if r in seen:
            dup.append(i + 1)
        else:
            seen.add(r)
            kept.append((i + 1, dict(zip(head, r))))
    causes = {}
    ca_rows = []
    for n, r in kept:
        cause = next((v for v in ("quantite", "prix_unitaire", "remise") if r[v] == ""), None)
        if cause:
            causes[cause] = causes.get(cause, 0) + 1
            continue
        q, p, rem = num(r["quantite"]), num(r["prix_unitaire"]), num(r["remise"])
        ca_rows.append((n, r, q * p * (1 - rem)))
    total = math.fsum(c for _, _, c in ca_rows)
    by_region, by_month = {}, {}
    for n, r, c in ca_rows:
        by_region.setdefault(r["region"] or "(vide)", []).append(c)
        if r["date"]:
            d, m, y = r["date"].split("/")
            key = f"{int(y):04d}-{int(m):02d}"
            date(int(y), int(m), int(d))
        else:
            key = "(vide)"
        by_month.setdefault(key, []).append(c)
    regions = sorted(((k, math.fsum(v), len(v)) for k, v in by_region.items()), key=lambda x: -x[1])
    cas = [c for _, _, c in ca_rows]
    q1, q3 = quartiles(cas)
    lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    mean = math.fsum(cas) / len(cas)
    sd = math.sqrt(math.fsum((c - mean) ** 2 for c in cas) / (len(cas) - 1))
    # variante « CA brut » (sans remise) : même règle, la remise n'est pas une variable (une remise manquante n'exclut rien)
    brut, brut_reg, brut_mois = [], {}, {}
    for n, r in kept:
        if r["quantite"] == "" or r["prix_unitaire"] == "":
            continue
        v = num(r["quantite"]) * num(r["prix_unitaire"])
        brut.append(v)
        brut_reg.setdefault(r["region"] or "(vide)", []).append(v)
        if r["date"]:
            d, m, y = r["date"].split("/")
            brut_mois.setdefault(f"{int(y):04d}-{int(m):02d}", []).append(v)
        else:
            brut_mois.setdefault("(vide)", []).append(v)
    variante = {"definition": "quantite × prix_unitaire (remise ignorée)", "ca_total": math.fsum(brut), "lignes_avec_ca": len(brut),
                "ca_par_region": {k: math.fsum(v) for k, v in brut_reg.items()}, "ca_mensuel": {k: math.fsum(v) for k, v in brut_mois.items()}}
    return {"source": path, "variante_brute": variante, "regles": __doc__.split("Règles")[1].strip(),
            "lignes_fichier": len(raw), "doublons_retires": len(dup), "doublons_enregistrements": dup,
            "lignes_retenues": len(kept), "ca_manquant_par_cause": causes, "lignes_avec_ca": len(ca_rows),
            "ca_total": total, "ca_moyen_par_ligne": mean,
            "ca_par_region": [{"rang": k + 1, "region": g, "ca": s, "lignes": n, "part": s / total} for k, (g, s, n) in enumerate(regions)],
            "ca_mensuel": [{"mois": k, "ca": math.fsum(v), "lignes": len(v)}
                           for k, v in sorted(by_month.items(), key=lambda kv: (kv[0] == "(vide)", kv[0]))],
            "iqr": {"q1": q1, "q3": q3, "borne_basse": lo, "borne_haute": hi,
                    "aberrantes": [n for n, _, c in ca_rows if c < lo or c > hi]},
            "zscore": {"moyenne": mean, "ecart_type": sd, "seuil": 3,
                       "aberrantes": [n for n, _, c in ca_rows if abs(c - mean) / sd > 3]}}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1]), ensure_ascii=False, indent=1))
