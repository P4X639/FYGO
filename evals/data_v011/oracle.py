#!/usr/bin/env python3
"""ORACLE INDÉPENDANT du chantier V0.11 (assistant analyste de données). N'importe PAS `fygo` : lecteurs CSV (module csv),
XLSX (zipfile + ElementTree) et JSON écrits ici, calculs en Python pur, règles écrites ci-dessous.

Usage : python3 evals/data_v011/oracle.py [questions.json] [dossier des jeux] > attendu.json

Règles (la spécification que l'outil doit respecter ; implémentées ici séparément) :
 1. Manquant : cellule absente, null JSON, vide après retrait des espaces, ou marqueur NA, N/A, null, - (casse ignorée).
 2. Nombre « à la française » : signe facultatif, chiffres groupés par trois avec espace / espace insécable / espace fine
    insécable (« 1 234 »), ou points de milliers suivis d'une virgule (« 1.234,50 ») ; décimales après « , » ou « . » ;
    unité facultative en suffixe (« 12 kg », « 3,5 € »), lettres ou symbole, 6 caractères au plus. Nombres JSON et
    cellules numériques XLSX : valeur native.
 3. Colonne numérique : TOUTES ses valeurs non manquantes sont des nombres (règle 2) et elles portent au plus UNE unité
    (cellules sans unité admises). Entière si aucune valeur n'a de partie décimale écrite. Deux unités ou plus (« h » et
    « min ») : colonne NON numérique, à signaler ; une mesure dessus doit être refusée en nommant les unités.
 4. Date : AAAA-MM-JJ, JJ/MM/AAAA, ou cellule XLSX numérique au style date (numéro de série, origine 1899-12-30).
    Mois = AAAA-MM, trimestre = AAAA-Tn ; date manquante → période « (vide) ».
 5. Doublons exacts : enregistrements identiques sur toutes les colonnes (texte de cellule, espaces de bord retirés, après
    la règle 1) ; la première occurrence est gardée. XLSX : en-tête « montant » répété → deuxième colonne « montant_2 ».
 6. Quasi-doublons (signalés, PAS retirés) : parmi les enregistrements retenus, identiques une fois chaque cellule
    normalisée (nombre → valeur + unité ; date → ISO ; texte → minuscules, espaces réduits) mais pas exactement identiques.
    Compte = enregistrements en trop dans ces groupes.
 7. Filtres : « = » sur texte = égalité exacte (espaces de bord retirés) ; comparaison numérique selon la règle 2.
 8. Mesure : une ligne dont la mesure (ou une variable de l'expression) manque est exclue des sommes et comptée.
    Sommes par math.fsum ; groupe sans aucune valeur → somme nulle (None), pas 0. Regroupement par le texte de la cellule (espaces de bord retirés), manquant → « (vide) ».
 9. Évolution d'une période = (valeur − valeur de la période calendaire IMMÉDIATEMENT précédente) / cette valeur × 100 ;
    nulle (None) pour la première période, si la précédente est absente (trou de calendrier) ou nulle. « (vide) » exclu.
10. Colonnes ambiguës : autres colonnes numériques dont le premier mot du nom (minuscules, sans accents, ≥ 3 lettres) est
    celui d'une colonne de la mesure, et non utilisées par la mesure. Une mesure nommée qui n'est pas exactement une colonne
    mais en désigne plusieurs (ou un en-tête répété) doit être refusée en les nommant.
11. Variantes d'une dimension : valeurs distinctes identiques en minuscules et espaces réduits (« Atelier Bresle » /
    « ATELIER BRESLE »), à signaler.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
import unicodedata
import zipfile
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

MISSING = {"", "na", "n/a", "null", "-"}
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


class Cell:
    """text : texte de la cellule (règle 5) ; native : nombre ou date natif (JSON, XLSX) ou None."""
    __slots__ = ("text", "native")

    def __init__(self, text: str, native=None):
        self.text, self.native = text, native


def is_missing(c: Cell) -> bool:
    return c.native is None and c.text.strip().lower() in MISSING


# --- lecteurs ---------------------------------------------------------------------------------------------------------
def read_csv(p: Path):
    with open(p, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    head = rows[0]
    return head, [[Cell(x) for x in r] for r in rows[1:] if r]


def read_xlsx(p: Path):
    z = zipfile.ZipFile(p)
    shared = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    xfs = list(ET.fromstring(z.read("xl/styles.xml")).find(NS + "cellXfs"))
    datestyle = {i for i, xf in enumerate(xfs) if xf.get("numFmtId") in ("14",)}
    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    grid = []
    for row in sheet.iter(NS + "row"):
        cells = {}
        for c in row.findall(NS + "c"):
            col = ord(re.match(r"[A-Z]", c.get("r"))[0]) - 65
            t, s = c.get("t", "n"), int(c.get("s", "0"))
            v = c.find(NS + "v")
            if t == "s":
                cells[col] = Cell(shared[int(v.text)])
            elif t == "inlineStr":
                cells[col] = Cell("".join(x.text or "" for x in c.iter(NS + "t")))
            elif s in datestyle:
                d = date(1899, 12, 30) + timedelta(days=int(float(v.text)))
                cells[col] = Cell(d.isoformat(), d)
            else:
                cells[col] = Cell(v.text, int(v.text) if re.fullmatch(r"-?\d+", v.text) else float(v.text))
        grid.append(cells)
    width = max(max(c) + 1 for c in grid if c)
    head = [grid[0][k].text for k in range(width)]
    seen = {}
    for k, h in enumerate(head):                    # en-tête répété → nom_2 (règle 5)
        seen[h] = seen.get(h, 0) + 1
        if seen[h] > 1:
            head[k] = f"{h}_{seen[h]}"
    return head, [[g.get(k, Cell("")) for k in range(width)] for g in grid[1:]]


def read_json(p: Path):
    data = json.loads(p.read_text(encoding="utf-8"))

    def flat(o, pre=""):
        out = {}
        for k, v in o.items():
            if isinstance(v, dict):
                out.update(flat(v, f"{pre}{k}."))
            else:
                out[pre + k] = v
        return out
    recs = [flat(o) for o in data]
    head = []
    for r in recs:
        head += [k for k in r if k not in head]

    def cell(v):
        if v is None:
            return Cell("")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return Cell(json.dumps(v), v)
        return Cell(str(v))
    return head, [[cell(r.get(k)) for k in head] for r in recs]


def read(p: Path):
    return {".csv": read_csv, ".xlsx": read_xlsx, ".json": read_json}[p.suffix](p)


# --- nombres et dates -------------------------------------------------------------------------------------------------
GROUPED = re.compile(r"\d{1,3}(?:[   ]\d{3})+")


def number(c: Cell):
    """(valeur, unité, a_des_décimales) ou None."""
    if isinstance(c.native, bool):
        return None
    if isinstance(c.native, (int, float)):
        return c.native, None, isinstance(c.native, float)
    if isinstance(c.native, date):
        return None
    s = c.text.strip()
    k = len(s)
    while k and not s[k - 1].isdigit():
        k -= 1
    body, unit = s[:k].strip(), s[k:].strip() or None
    if unit is not None and (len(unit) > 6 or any(ch.isdigit() or ch in "+-.,/" for ch in unit) or " " in unit):
        return None
    if not body:
        return None
    sign = -1 if body[0] == "-" else 1
    body = body.lstrip("+-")
    intpart, dec = body, None
    if "," in body and "." in body:                 # 1.234,50
        intpart, dec = body.rsplit(",", 1)
        if not re.fullmatch(r"\d{1,3}(\.\d{3})+", intpart):
            return None
        intpart = intpart.replace(".", "")
    elif "," in body or "." in body:
        sep = "," if "," in body else "."
        if body.count(sep) != 1:
            return None
        intpart, dec = body.split(sep)
    if not (re.fullmatch(r"\d+", intpart) or GROUPED.fullmatch(intpart)):
        return None
    if re.fullmatch(r"0\d+", intpart) and dec is None:
        return None                                 # code à zéros de tête
    if dec is not None and not re.fullmatch(r"\d+", dec):
        return None
    digits = re.sub(r"\D", "", intpart)
    if dec is None:
        return sign * int(digits), unit, False
    return sign * float(f"{digits}.{dec}"), unit, True


def to_date(c: Cell):
    if isinstance(c.native, date):
        return c.native
    s = c.text.strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    return None


def column_kind(cells: list[Cell]):
    """('nombre', type, unité) | ('unites', [unités]) | ('date',) | ('texte',)."""
    vals = [c for c in cells if not is_missing(c)]
    nums = [number(c) for c in vals]
    if vals and all(nums):
        units = sorted({u for _, u, _ in nums if u})
        if len(units) > 1:
            return ("unites", units)
        return ("nombre", "decimal" if any(d for _, _, d in nums) else "entier", units[0] if units else None)
    if vals and all(to_date(c) for c in vals):
        return ("date",)
    return ("texte",)


def norm_text(s: str) -> str:
    return " ".join(s.split()).casefold()


def norm_key(c: Cell):
    if is_missing(c):
        return ""
    n = number(c)
    if n:
        return ("n", round(float(n[0]), 6), (n[1] or "").casefold())
    d = to_date(c)
    if d:
        return ("d", d.isoformat())
    return norm_text(c.text)


def stem(name: str) -> str:
    s = "".join(ch for ch in unicodedata.normalize("NFD", name.lower()) if unicodedata.category(ch) != "Mn")
    w = re.split(r"[^a-z0-9]+", s.strip())
    w = [x for x in w if x]
    return w[0] if w else ""


# --- calculs ----------------------------------------------------------------------------------------------------------
def evolution(series: dict, kind: str) -> list:
    keys = sorted(k for k in series if k != "(vide)")

    def prev(k):
        y, n = k.split("-")
        if kind == "mois":
            y, m = int(y), int(n)
            return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
        y, q = int(y), int(n[1])
        return f"{y - 1}-T4" if q == 1 else f"{y}-T{q - 1}"
    out = []
    for k in keys:
        p = series.get(prev(k))
        out.append({"periode": k, "evolution_pct": None if not p else (series[k] - p) / p * 100})
    return out


def answer(q: dict, folder: Path) -> dict:
    head, rows = read(folder / q["fichier"])
    kinds = {h: column_kind([r[j] for r in rows]) for j, h in enumerate(head)}
    col = {h: j for j, h in enumerate(head)}
    att = {"id": q["id"], "lignes_fichier": len(rows)}
    if q.get("types"):
        att["types"] = {c: ({"nombre": kinds[c][1] if kinds[c][0] == "nombre" else None}.get(kinds[c][0]) or kinds[c][0])
                        for c in q["types"]}
    if q.get("unites"):
        att["unites"] = {c: kinds[c][2] for c in q["unites"]}
    hetero = sorted(c for c, k in kinds.items() if k[0] == "unites")
    att["unites_heterogenes"] = {c: kinds[c][1] for c in hetero}
    if q.get("refus"):
        att["refus"] = q["refus"]
        return att
    # sélection : filtres puis doublons exacts (première occurrence gardée)
    idx = list(range(len(rows)))
    for f in q.get("filtres", []):
        j = col[f["colonne"]]
        if kinds[f["colonne"]][0] == "nombre":
            ref = number(Cell(f["valeur"]))[0]
            ops = {">=": lambda a: a >= ref, "<=": lambda a: a <= ref, ">": lambda a: a > ref, "<": lambda a: a < ref,
                   "=": lambda a: a == ref}
            idx = [i for i in idx if not is_missing(rows[i][j]) and ops[f["op"]](number(rows[i][j])[0])]
        else:
            idx = [i for i in idx if not is_missing(rows[i][j]) and rows[i][j].text.strip() == f["valeur"]]
    seen, keep, dups = set(), [], 0
    for i, r in enumerate(rows):
        k = tuple("" if is_missing(c) else c.text.strip() for c in r)
        dup = k in seen
        seen.add(k)
        if i in idx:
            if dup:
                dups += 1
            else:
                keep.append(i)
    att["doublons_exacts"] = dups
    att["lignes_retenues"] = len(keep)
    groups = {}
    for i in keep:
        groups.setdefault(tuple(norm_key(c) for c in rows[i]), []).append(i)
    att["quasi_doublons"] = sum(len(g) - 1 for g in groups.values())
    # mesure
    m = q["mesure"]
    if "=" in m:
        name, expr = (x.strip() for x in m.split("=", 1))
        a, b = re.fullmatch(r"\[(.+?)\]\s*-\s*\[(.+?)\]", expr).groups()
        used = [a, b]

        def val(r):
            x, y = r[col[a]], r[col[b]]
            if is_missing(x) or is_missing(y):
                return None
            return number(x)[0] - number(y)[0]
    else:
        used = [m]

        def val(r):
            c = r[col[m]]
            return None if is_missing(c) else number(c)[0]
    vals = {i: val(rows[i]) for i in keep}
    present = [v for v in vals.values() if v is not None]
    att["compte_mesure"] = len(present)
    att["total"] = math.fsum(present)
    stems = {stem(u) for u in used if len(stem(u)) >= 3}
    att["ambiguite"] = sorted(c for c, k in kinds.items() if k[0] == "nombre" and c not in used and stem(c) in stems)
    for d in q.get("dimensions", []):
        by = {}
        for i in keep:
            c = rows[i][col[d]]
            key = "(vide)" if is_missing(c) else c.text.strip()
            if vals[i] is not None:
                by.setdefault(key, []).append(vals[i])
            else:
                by.setdefault(key, [])
        att.setdefault("par_dimension", {})[d] = {k: (math.fsum(v) if v else None) for k, v in by.items()}
        variants = {}
        for k in by:
            if k != "(vide)":
                variants.setdefault(norm_text(k), []).append(k)
        att.setdefault("variantes", {})[d] = sorted(sorted(v) for v in variants.values() if len(v) > 1)
    if q.get("periode"):
        j = col[q["periode"]]
        for kind in ("mois", "trimestre"):
            s = {}
            for i in keep:
                dt = None if is_missing(rows[i][j]) else to_date(rows[i][j])
                key = "(vide)" if dt is None else (f"{dt.year}-{dt.month:02d}" if kind == "mois"
                                                    else f"{dt.year}-T{(dt.month - 1) // 3 + 1}")
                s.setdefault(key, [])
                if vals[i] is not None:
                    s[key].append(vals[i])
            sums = {k: (math.fsum(v) if v else None) for k, v in s.items()}
            att[f"par_{kind}"] = sums
            att[f"evolution_{kind}"] = evolution(sums, kind)
    return att


def main(argv: list[str]) -> int:
    here = Path(__file__).resolve().parent
    qs = json.loads(Path(argv[1] if len(argv) > 1 else here / "questions.json").read_text(encoding="utf-8"))["questions"]
    folder = Path(argv[2]) if len(argv) > 2 else here / "jeux"
    out = {"oracle": "evals/data_v011/oracle.py (n'importe pas fygo)", "attendus": [answer(q, folder) for q in qs]}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
