#!/usr/bin/env python3
"""V0.22 chantier C — oracle INDÉPENDANT du jeu outils_v022 : bibliothèque standard seulement (csv, statistics), aucun code
de fygo.dataset / fygo.dataanalyse. Règles (déclarées dans le jeu) :
- doublons exacts (ligne entière identique) retirés, la première occurrence gardée — sauf `brut` (profil du fichier) ;
- manquants : cellule vide ou NA, N/A, null, - ; une valeur manquante est IGNORÉE par les agrégats (sauf `defaut`) ;
- filtres texte : égalité exacte ; nombres et dates : comparaison numérique / chronologique ;
- nombres français : espaces de milliers, virgule décimale (fichiers « ; »), suffixes €, EUR, kg, % retirés."""
from __future__ import annotations

import csv
import re
import statistics
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "data_v022" / "jeux"
MISSING = {"", "NA", "N/A", "null", "-"}


def read(name: str, brut: bool = False):
    raw = (ROOT / name).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    delim = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    rows = list(csv.reader(text.splitlines(), delimiter=delim))
    head, body = rows[0], [r for r in rows[1:] if r]
    if not brut:
        seen, keep = set(), []
        for r in body:
            t = tuple(r)
            if t not in seen:
                seen.add(t)
                keep.append(r)
        body = keep
    return head, [dict(zip(head, r)) for r in body], delim == ";"


def num(cell: str, comma: bool):
    c = (cell or "").strip()
    if c in MISSING:
        return None
    c = re.sub(r"\s*(€|EUR|kg|%)$", "", c).replace(" ", "").replace("\xa0", "")
    c = c.replace(" ", "")
    if comma:
        c = c.replace(".", "").replace(",", ".") if "," in c else c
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
    # chiffre d'affaires d'une ligne de ventes.csv, remise manquante valant 0
    "ca_ventes": lambda r, c: (None if None in (num(r["Quantité"], c), num(r["Prix unitaire"], c)) else
                               num(r["Quantité"], c) * num(r["Prix unitaire"], c) * (1 - (num(r["Remise"], c) or 0) / 100)),
    # coût horaire d'une intervention
    "cout_horaire": lambda r, c: (None if None in (num(r["Coût"], c), num(r["Durée (min)"], c)) or not num(r["Durée (min)"], c)
                                  else num(r["Coût"], c) / (num(r["Durée (min)"], c) / 60)),
    # Quantité, manquante valant 0
    "quantite_ou_0": lambda r, c: num(r["Quantité"], c) or 0.0,
}


def agg(fn: str, vals: list[float]):
    vals = [v for v in vals if v is not None]
    if fn == "compte":
        return float(len(vals))
    if not vals:
        return None
    return {"somme": sum, "moyenne": statistics.fmean, "mediane": statistics.median, "max": max, "min": min}[fn](vals)


def compute(spec: dict):
    """spec : fichier, filtres [[col, op, val]], agg, mesure (colonne) ou formule, par, ordre, top, lignes, manquants_de."""
    head, rows, comma = read(spec["fichier"], brut=spec.get("brut", False))
    if spec.get("manquants_de"):                                 # profil : nombre de cellules manquantes d'une colonne
        return float(sum((r.get(spec["manquants_de"], "") or "").strip() in MISSING for r in rows))
    rows = [r for r in rows if all(keep(r, f, comma) for f in spec.get("filtres", []))]
    if spec.get("distincts"):
        return float(len({r[spec["distincts"]] for r in rows if r[spec["distincts"]].strip() not in MISSING}))

    def value(r):
        if spec.get("formule"):
            return FORMULES[spec["formule"]](r, comma)
        if spec["agg"] == "compte" and not spec.get("mesure"):
            return 1.0
        return num(r[spec["mesure"]], comma)

    if spec.get("lignes"):                                       # N enregistrements les plus forts : identifiants
        ranked = sorted((r for r in rows if value(r) is not None), key=value, reverse=spec.get("ordre", "desc") == "desc")
        return [r[spec["lignes"]] for r in ranked[:spec["top"]]]
    if spec.get("par"):
        groups: dict[str, list] = {}
        for r in rows:
            k = r[spec["par"]]
            if k.strip() in MISSING:
                continue
            groups.setdefault(k, []).append(value(r))
        res = {k: agg(spec["agg"], v) for k, v in groups.items()}
        res = {k: v for k, v in res.items() if v is not None}
        ranked = sorted(res.items(), key=lambda kv: kv[1], reverse=spec.get("ordre", "desc") == "desc")
        return ranked[:spec.get("top", len(ranked))]
    return agg(spec["agg"], [value(r) for r in rows])
