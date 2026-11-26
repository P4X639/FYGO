#!/usr/bin/env python3
"""V0.24 chantier C — oracle INDÉPENDANT du second jeu outils_v024 (copie de oracle_v023, fichiers data_v024) : bibliothèque standard seulement (csv, statistics), aucun code
de fygo.dataset / fygo.dataanalyse / chat.dataplan. Mêmes règles que l'oracle V0.22 (reprises ici) :
- doublons exacts retirés (première occurrence gardée), sauf `brut` (profil du fichier) ;
- manquant : cellule vide ou NA, N/A, null, - ; ignoré par les agrégats, sauf formule « _ou_0 » ;
- filtres texte : égalité exacte ; nombres et dates : comparaison numérique / chronologique ;
- écart-type et variance : ÉCHANTILLON (n − 1), comme `statistics.stdev` / `statistics.variance` ;
- classeurs XLSX : lus par leur JUMEAU CSV (data_v024/oracle/<fichier>#<feuille>.csv, écrit par le générateur à partir des
  mêmes valeurs ; décimales à point, dates ISO), jamais par le lecteur XLSX de FYGO."""
from __future__ import annotations

import csv
import re
import statistics
from datetime import datetime
from pathlib import Path

H = Path(__file__).resolve().parent / "data_v024"
ROOT, ORA = H / "jeux", H / "oracle"
MISSING = {"", "NA", "N/A", "null", "-"}
PREMIERE_FEUILLE = {"stock.xlsx": "Articles"}


def read(name: str, brut: bool = False, feuille: str | None = None):
    if name.endswith(".xlsx"):
        text = (ORA / f"{name}#{feuille or PREMIERE_FEUILLE[name]}.csv").read_text(encoding="utf-8")
        delim = ","
    else:
        text = (ROOT / name).read_bytes().decode("utf-8-sig")
        delim = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    rows = list(csv.reader(text.splitlines(), delimiter=delim))
    head, body = rows[0], [r for r in rows[1:] if r]
    if not brut:
        seen, keep_ = set(), []
        for r in body:
            if tuple(r) not in seen:
                seen.add(tuple(r))
                keep_.append(r)
        body = keep_
    return head, [dict(zip(head, r)) for r in body], delim == ";"


def num(cell: str, comma: bool):
    c = (cell or "").strip()
    if c in MISSING:
        return None
    c = re.sub(r"\s*(€|EUR|kg|%)$", "", c).replace(" ", "").replace("\xa0", "").replace(" ", "")
    if comma and "," in c:
        c = c.replace(".", "").replace(",", ".")
    try:
        return float(c)
    except ValueError:
        return None


def dt(cell: str):
    c = (cell or "").strip()
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(c, f)
        except ValueError:
            pass
    return None


def keep(row: dict, f, comma: bool) -> bool:
    col, op, val = f
    cell = row.get(col, "")
    if op in ("date>=", "date<=", "date<", "date>"):
        d, ref = dt(cell), datetime.fromisoformat(val)
        return d is not None and {"date>=": d >= ref, "date<=": d <= ref, "date<": d < ref, "date>": d > ref}[op]
    if op in ("annee", "trimestre", "mois"):
        d = dt(cell)
        if d is None:
            return False
        got = {"annee": str(d.year), "trimestre": f"{d.year}-T{(d.month - 1) // 3 + 1}", "mois": f"{d.year}-{d.month:02d}"}[op]
        return got == val
    if op in (">", ">=", "<", "<="):
        x = num(cell, comma)
        return x is not None and {">": x > val, ">=": x >= val, "<": x < val, "<=": x <= val}[op]
    if op == "=":
        return cell.strip() not in MISSING and cell == val
    raise ValueError(op)


FORMULES = {
    "valeur_stock": lambda r, c: (None if None in (num(r["Prix"], c), num(r["Stock"], c)) else num(r["Prix"], c) * num(r["Stock"], c)),
    "cout_par_kg": lambda r, c: (None if not num(r["Poids"], c) or num(r["Coût"], c) is None else num(r["Coût"], c) / num(r["Poids"], c)),
}

def agg(fn: str, vals: list):
    vals = [v for v in vals if v is not None]
    if fn == "compte":
        return float(len(vals))
    if not vals:
        return None
    if fn in ("ecart_type", "variance") and len(vals) < 2:
        return None
    return {"somme": sum, "moyenne": statistics.fmean, "mediane": statistics.median, "max": max, "min": min,
            "ecart_type": statistics.stdev, "variance": statistics.variance}[fn](vals)


def compute(spec: dict):
    """spec : fichier, feuille, filtres [[col, op, val]], agg, mesure ou formule, par, ordre, top, groupes, lignes,
    manquants_de, lignes_brutes, distincts, brut."""
    head, rows, comma = read(spec["fichier"], brut=spec.get("brut", False), feuille=spec.get("feuille"))
    if spec.get("lignes_brutes"):
        return float(len(rows))
    rows = [r for r in rows if all(keep(r, f, comma) for f in spec.get("filtres", []))]
    if spec.get("manquants_de"):
        return float(sum((r.get(spec["manquants_de"], "") or "").strip() in MISSING for r in rows))
    if spec.get("distincts"):
        return float(len({r[spec["distincts"]] for r in rows if r[spec["distincts"]].strip() not in MISSING}))

    def value(r):
        if spec.get("formule"):
            return FORMULES[spec["formule"]](r, comma)
        if spec["agg"] == "compte" and not spec.get("mesure"):
            return 1.0
        return num(r[spec["mesure"]], comma)

    if spec.get("par"):
        groups: dict[str, list] = {}
        for r in rows:
            k = r[spec["par"]]
            if k.strip() in MISSING:
                continue
            groups.setdefault(k, []).append(value(r))
        res = {k: agg(spec["agg"], v) for k, v in groups.items()}
        res = {k: v for k, v in res.items() if v is not None and (not spec.get("groupes") or k in spec["groupes"])}
        ranked = sorted(res.items(), key=lambda kv: kv[1], reverse=spec.get("ordre", "desc") == "desc")
        return ranked[:spec.get("top", len(ranked))]
    return agg(spec["agg"], [value(r) for r in rows])
