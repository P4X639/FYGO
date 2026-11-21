#!/usr/bin/env python3
"""ORACLE INDÉPENDANT du chantier V0.12 (analyse de données, cas réalistes). N'importe PAS `fygo` : décodage, lecture CSV
(module csv), nombres, dates, dédoublonnage, agrégats, évolutions et anomalies écrits ici, en Python pur.

Usage :
    python3 evals/data_v012/oracle.py > evals/data_v012/attendu.json
    python3 evals/data_v012/oracle.py --volumineux FICHIER        (attendus du fichier volumineux, sur la sortie standard)

Règles (la spécification ; implémentées ici séparément de l'outil) :
 1. Décodage : BOM UTF-8 → UTF-8 ; sinon UTF-8 strict ; sinon Windows-1252 ; sinon ISO-8859-1. Séparateur « ; ».
 2. Manquant : cellule vide après retrait des espaces, ou NA, N/A, null, - (casse ignorée).
 3. Nombre : chiffres groupés par trois (espace, U+00A0, U+202F) ou points de milliers suivis d'une virgule, décimales
    après « , » ou « . », unité facultative en suffixe (lettres ou symbole, 6 caractères au plus : « € », « EUR », « % »).
 4. Date : AAAA-MM-JJ (heure « HH:MM:SS » facultative) ou JJ/MM/AAAA. Mois AAAA-MM, trimestre AAAA-Tn, année AAAA.
 5. Doublons exacts : enregistrements identiques (texte de chaque cellule, espaces de bord retirés) ; le premier gardé.
 6. Filtres : « = » sur texte : égalité exacte ; « >= » sur une date : comparaison de dates.
 7. Mesures (« formule ») : ca = Quantité × Prix unitaire × (1 − Remise / 100), Remise manquante = 0 ; Quantité ou Prix
    manquant → ligne exclue, comptée sous la PREMIÈRE variable manquante dans l'ordre (Quantité, Prix unitaire).
    panier = Montant TTC / Articles (Montant manquant → exclue). Colonne simple : valeur de la colonne.
 8. Sommes par math.fsum ; regroupement par le texte de la cellule (espaces de bord retirés), manquant → « (vide) ».
 9. Évolution d'une période : par rapport à la période calendaire IMMÉDIATEMENT précédente ; évolution N−1 : par rapport
    à la MÊME période de l'année précédente (mois M de N−1, trimestre Tn de N−1, année N−1). (v − réf) / réf × 100 ;
    nulle (None) si la référence est absente du fichier ou nulle. « (vide) » exclu.
10. Anomalies de la mesure (lignes retenues où elle est calculée) : z = (x − moyenne) / écart-type d'échantillon,
    |z| > 3 ; les cinq plus fortes par |z| décroissant (à égalité : numéro d'enregistrement croissant). IQR : quartiles
    « inclusifs » (interpolation linéaire sur n − 1), hors de [Q1 − 1,5 IQR ; Q3 + 1,5 IQR].
11. Quasi-doublons : parmi les retenus, enregistrements distincts au texte près mais identiques une fois chaque cellule
    normalisée (nombre → valeur arrondie à 1e-6 et unité en minuscules ; date → AAAA-MM-JJ[THH:MM:SS] ; texte → minuscules,
    espaces réduits). Compte = enregistrements en trop.
12. Variantes d'une dimension : valeurs distinctes égales en minuscules et espaces réduits.
13. Statistiques d'une colonne (lignes retenues, valeurs non manquantes) : compte, min, max, somme, moyenne, médiane,
    écart-type d'échantillon.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import statistics
import sys
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MISSING = {"", "na", "n/a", "null", "-"}
NUM = re.compile(r"([+-]?)(\d{1,3}(?:[   ]\d{3})+|\d{1,3}(?:\.\d{3})+(?=,)|\d+)(?:[,.](\d+))?\s*"
                 r"([A-Za-z€%]{1,6})?")


def decode(b: bytes) -> tuple[str, str]:
    if b[:3] == b"\xef\xbb\xbf":
        return b[3:].decode("utf-8"), "utf-8 (BOM)"
    for enc in ("utf-8", "cp1252", "iso-8859-1"):
        try:
            return b.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise ValueError("indécodable")


def read(p: Path):
    text, enc = decode(p.read_bytes())
    rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=";") if r]
    return rows[0], rows[1:], enc


def missing(x: str) -> bool:
    return x.strip().lower() in MISSING


def number(x: str):
    m = NUM.fullmatch(x.strip())
    if not m:
        return None
    digits = re.sub(r"\D", "", m[2])
    if m[3] is None:
        if len(digits) > 1 and digits[0] == "0":
            return None
        return int(m[1] + digits), m[4]
    return float(f"{m[1]}{digits}.{m[3]}"), m[4]


def to_date(x: str):
    s = x.strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}):(\d{2}))?", s)
    if m:
        return datetime(*(int(g) for g in m.groups() if g is not None))
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s)
    if m:
        return datetime(int(m[3]), int(m[2]), int(m[1]))
    return None


def kind(cells: list[str]):
    vals = [c for c in cells if not missing(c)]
    nums = [number(c) for c in vals]
    if vals and all(nums):
        units = sorted({u for _, u in nums if u})
        dec = any(isinstance(v, float) for v, _ in nums)
        return ("decimal" if dec else "entier"), (units[0] if len(units) == 1 else None)
    if vals and all(to_date(c) for c in vals):
        return "date", None
    return "texte", None


def qkey(x: str):
    s = x.strip()
    if not s:
        return ""
    n = number(s)
    if n:
        return ("n", round(float(n[0]), 6), (n[1] or "").casefold())
    d = to_date(s)
    if d:
        return ("d", d.isoformat() if d.time() != datetime.min.time() else d.date().isoformat())
    return " ".join(s.split()).casefold()


def prev(key: str, kind_: str, n1: bool):
    if kind_ == "annee":
        return str(int(key) - 1)
    y, p = key.split("-")
    y = int(y)
    if n1:
        return f"{y - 1}-{p}"
    if kind_ == "mois":
        m = int(p)
        return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    q = int(p[1:])
    return f"{y - 1}-T4" if q == 1 else f"{y}-T{q - 1}"


def evolutions(series: dict, kind_: str, n1: bool) -> dict:
    out = {}
    for k, v in series.items():
        if k == "(vide)":
            continue
        r = prev(k, kind_, n1)
        ref = series.get(r)
        out[k] = (v - ref) / ref * 100 if ref and v is not None else None
    return out


def stats(vals: list) -> dict:
    s = sorted(vals)
    n = len(s)
    med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    mean = math.fsum(s) / n
    sd = math.sqrt(math.fsum((x - mean) ** 2 for x in s) / (n - 1)) if n > 1 else None
    return {"compte": n, "min": s[0], "max": s[-1], "somme": math.fsum(s), "moyenne": mean, "mediane": med, "ecart_type": sd}


def answer(q: dict, folder: Path) -> dict:
    head, rows, enc = read(folder / q["fichier"])
    col = {c: k for k, c in enumerate(head)}
    out = {"id": q["id"], "encodage": enc, "lignes_fichier": len(rows)}
    seen, keep = set(), []
    for k, r in enumerate(rows):
        key = tuple("" if missing(x) else x.strip() for x in r)
        if key in seen:
            continue
        seen.add(key)
        keep.append(k)
    out["doublons_exacts"] = len(rows) - len(keep)
    for f in q.get("filtres", []):
        j = col[f["colonne"]]
        if f["op"] == "=":
            keep = [k for k in keep if rows[k][j].strip() == f["valeur"]]
        elif f["op"] == ">=":
            ref = to_date(f["valeur"])
            keep = [k for k in keep if not missing(rows[k][j]) and to_date(rows[k][j]) >= ref]
    out["lignes_retenues"] = len(keep)
    types = {c: kind([r[col[c]] for r in rows]) for c in head}
    if "types" in q:
        out["types"] = {c: types[c][0] for c in q["types"]}
    if "unites" in q:
        out["unites"] = {c: types[c][1] for c in q["unites"]}

    def num(k, c):
        x = rows[k][col[c]]
        return None if missing(x) else number(x)[0]

    def measure(k):
        if q["formule"] == "ca":
            qt, pu = num(k, "Quantité"), num(k, "Prix unitaire")
            if qt is None:
                return None, "Quantité"
            if pu is None:
                return None, "Prix unitaire"
            rem = num(k, "Remise") or 0
            return qt * pu * (1 - rem / 100), None
        if q["formule"] == "panier":
            mt, art = num(k, "Montant TTC"), num(k, "Articles")
            if mt is None:
                return None, "Montant TTC"
            if art is None:
                return None, "Articles"
            return mt / art, None
        v = num(k, q["formule"])
        return v, (None if v is not None else q["formule"])
    vals, causes = {}, {}
    for k in keep:
        v, c = measure(k)
        if v is None:
            causes[c] = causes.get(c, 0) + 1
        else:
            vals[k] = v
    out["compte_mesure"] = len(vals)
    out["total"] = math.fsum(vals.values())
    if q["formule"] in ("ca", "panier"):
        out["mesure_manquante"] = causes
    out["statistiques"] = {c: stats([num(k, c) for k in keep if num(k, c) is not None]) for c in q.get("statistiques", [])}
    # regroupements
    out["par_dimension"], out["variantes"] = {}, {}
    for d in q.get("dimensions", []):
        g: dict = {}
        for k in keep:
            x = rows[k][col[d]].strip()
            key = "(vide)" if missing(x) else x
            g.setdefault(key, [])
            if k in vals:
                g[key].append(vals[k])
        out["par_dimension"][d] = {key: (math.fsum(v) if v else None) for key, v in g.items()}
        var: dict = {}
        for key in g:
            if key != "(vide)":
                var.setdefault(" ".join(key.split()).casefold(), []).append(key)
        vv = sorted(sorted(v) for v in var.values() if len(v) > 1)
        if vv:
            out["variantes"][d] = vv
    # séries temporelles
    if q.get("periode"):
        j = col[q["periode"]]
        ser = {"mois": {}, "trimestre": {}, "annee": {}}
        for k in keep:
            x = rows[k][j]
            dt = None if missing(x) else to_date(x)
            keys = {"mois": f"{dt.year}-{dt.month:02d}", "trimestre": f"{dt.year}-T{(dt.month - 1) // 3 + 1}",
                    "annee": str(dt.year)} if dt else {"mois": "(vide)", "trimestre": "(vide)", "annee": "(vide)"}
            for kd, key in keys.items():
                ser[kd].setdefault(key, [])
                if k in vals:
                    ser[kd][key].append(vals[k])
        for kd, s in ser.items():
            sums = {key: (math.fsum(v) if v else None) for key, v in sorted(s.items())}
            out[f"par_{kd}"] = sums
            if kd != "annee":
                out[f"evolution_{kd}"] = evolutions(sums, kd, False)
            out[f"evolution_n1_{kd}"] = evolutions(sums, kd, True)
    # anomalies de la mesure
    xs = list(vals.values())
    mean = math.fsum(xs) / len(xs)
    sd = statistics.stdev(xs)
    z = sorted(((k + 1, v, (v - mean) / sd) for k, v in vals.items() if abs(v - mean) / sd > 3), key=lambda t: (-abs(t[2]), t[0]))
    q1, _, q3 = statistics.quantiles(xs, n=4, method="inclusive")
    lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    out["anomalies"] = {"z_compte": len(z), "z_plus_fortes": [t[0] for t in z[:5]], "iqr_bornes": [lo, hi],
                        "iqr_compte": sum(1 for v in xs if v < lo or v > hi)}
    # quasi-doublons
    exact, groups = set(), {}
    for k in keep:
        raw = tuple(x.strip() for x in rows[k])
        if raw in exact:
            continue
        exact.add(raw)
        groups.setdefault(tuple(qkey(x) for x in raw), []).append(k)
    out["quasi_doublons"] = sum(len(v) - 1 for v in groups.values() if len(v) > 1)
    return out


def volumineux(p: Path) -> dict:
    q = {"id": "VOL", "fichier": p.name, "formule": "ca", "dimensions": ["Région"], "periode": "Date"}
    a = answer(q, p.parent)
    return {k: a[k] for k in ("id", "lignes_fichier", "doublons_exacts", "lignes_retenues", "compte_mesure", "total",
                              "par_dimension", "par_mois", "par_trimestre", "par_annee", "evolution_n1_annee")}


def main(argv: list[str]) -> int:
    if len(argv) > 2 and argv[1] == "--volumineux":
        print(json.dumps(volumineux(Path(argv[2])), ensure_ascii=False, indent=1))
        return 0
    qs = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))["questions"]
    res = [answer(q, HERE / "jeux") for q in qs]
    print(json.dumps({"note": "produit par oracle.py (n'importe pas fygo)", "attendus": res}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
