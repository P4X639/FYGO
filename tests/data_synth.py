"""Jeux de données SYNTHÉTIQUES à réponses connues pour `fygo data` (V0.9, critère CB-10).

Ce module n'importe PAS `fygo` : les fichiers sont construits par des formules déterministes (aucun hasard), et les
réponses attendues sont **calculées analytiquement** à partir de ces formules (sommes de suites périodiques, comptes par
congruence), avec le détail du calcul en commentaire. Le même contenu logique est écrit dans plusieurs formats et
encodages : un module correct doit donner exactement les mêmes chiffres pour chacun.

Construction (i = 0 … 239, puis copie exacte des lignes i = 0 … 4 à la fin : 245 enregistrements) :

- id = i + 1
- region = Nord, Sud, Est, Ouest selon i mod 4 ; produit = A, B, C selon i mod 3 ; ville (accents) selon i mod 4
- date = 2026-01-01 + (i mod 30) jours
- unites = (i mod 10) + 1, sauf : i mod 20 = 7 → « NA » ; i mod 20 = 13 → vide ; i mod 40 = 19 → « null » ; i mod 40 = 39 → « - »
- prix = 1,25 × ((i mod 8) + 1) (multiples exacts de 1/4 : sommes exactes en binaire)
- valeur = 100, sauf i = 50 → 10000 et i = 51 → −9000 (deux aberrantes ; Q1 = Q3 = 100, IQR = 0)

Usage : `python3 tests/data_synth.py DOSSIER` écrit tous les fichiers et `reponses_connues.json`.
"""
from __future__ import annotations

import io
import json
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

REGIONS = ["Nord", "Sud", "Est", "Ouest"]
PRODUITS = ["A", "B", "C"]
VILLES = ["Saint-Étienne", "Orléans", "Besançon", "Nîmes"]
COLUMNS = ["id", "region", "produit", "ville", "date", "unites", "prix", "valeur"]
BASE, DUP = 240, 5
D0 = date(2026, 1, 1)


def unites_cell(i: int) -> str:
    if i % 20 == 7:
        return "NA"
    if i % 20 == 13:
        return ""
    if i % 40 == 19:
        return "null"
    if i % 40 == 39:
        return "-"
    return str(i % 10 + 1)


def valeur(i: int) -> int:
    return {50: 10000, 51: -9000}.get(i, 100)


def logical_rows() -> list[dict]:
    """Enregistrements logiques (valeurs Python ; unites = texte de la cellule, car il porte les marqueurs)."""
    out = []
    for i in list(range(BASE)) + list(range(DUP)):
        out.append({"id": i + 1, "region": REGIONS[i % 4], "produit": PRODUITS[i % 3], "ville": VILLES[i % 4],
                    "date": D0 + timedelta(days=i % 30), "unites": unites_cell(i), "prix": 1.25 * (i % 8 + 1),
                    "valeur": valeur(i)})
    return out


def _prix_txt(x: float, comma: bool) -> str:
    s = f"{x:.2f}"
    return s.replace(".", ",") if comma else s


def csv_text(sep: str = ",", comma: bool = False, fr_dates: bool = False) -> str:
    lines = [sep.join(COLUMNS)]
    for r in logical_rows():
        d = r["date"].strftime("%d/%m/%Y") if fr_dates else r["date"].isoformat()
        lines.append(sep.join([str(r["id"]), r["region"], r["produit"], r["ville"], d, r["unites"],
                               _prix_txt(r["prix"], comma), str(r["valeur"])]))
    return "\r\n".join(lines) + "\r\n"


def json_records() -> list[dict]:
    out = []
    for r in logical_rows():
        u = r["unites"]
        out.append({"id": r["id"], "region": r["region"], "produit": r["produit"], "ville": r["ville"],
                    "date": r["date"].isoformat(), "unites": int(u) if u.isdigit() else (None if u == "" else u),
                    "prix": r["prix"], "valeur": r["valeur"]})
    return out


def xlsx_bytes() -> bytes:
    """Classeur XLSX minimal mais conforme, écrit en bibliothèque standard : chaînes partagées, nombres, dates en numéro
    de série (base 1900, style numFmtId 14), cellules vides omises."""
    shared: list[str] = []
    pos: dict[str, int] = {}

    def s(v: str) -> int:
        if v not in pos:
            pos[v] = len(shared)
            shared.append(v)
        return pos[v]

    def col(k: int) -> str:
        return "ABCDEFGH"[k]

    def esc(t: str) -> str:
        return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    rows = ['<row r="1">' + "".join(f'<c r="{col(k)}1" t="s"><v>{s(c)}</v></c>' for k, c in enumerate(COLUMNS)) + "</row>"]
    for n, r in enumerate(logical_rows(), 2):
        cells = [f'<c r="A{n}"><v>{r["id"]}</v></c>']
        for k, key in ((1, "region"), (2, "produit"), (3, "ville")):
            cells.append(f'<c r="{col(k)}{n}" t="s"><v>{s(r[key])}</v></c>')
        serial = (r["date"] - date(1899, 12, 30)).days
        cells.append(f'<c r="E{n}" s="1"><v>{serial}</v></c>')
        u = r["unites"]
        if u.isdigit():
            cells.append(f'<c r="F{n}"><v>{u}</v></c>')
        elif u:
            cells.append(f'<c r="F{n}" t="s"><v>{s(u)}</v></c>')
        cells.append(f'<c r="G{n}"><v>{r["prix"]!r}</v></c>')
        cells.append(f'<c r="H{n}"><v>{r["valeur"]}</v></c>')
        rows.append(f'<row r="{n}">' + "".join(cells) + "</row>")
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    pr = "http://schemas.openxmlformats.org/package/2006/relationships"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def w(name, text):
            zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, text)
        w("[Content_Types].xml",
          '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '</Types>')
        w("_rels/.rels", f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{pr}"><Relationship Id="rId1" '
          'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        w("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8"?><workbook {ns} {rns}><sheets>'
          '<sheet name="ventes" sheetId="1" r:id="rId1"/></sheets></workbook>')
        w("xl/_rels/workbook.xml.rels", f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{pr}">'
          '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
          '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
          '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
          '</Relationships>')
        w("xl/styles.xml", f'<?xml version="1.0" encoding="UTF-8"?><styleSheet {ns}><fonts count="1"><font/></fonts>'
          '<fills count="1"><fill/></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
          '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14" applyNumberFormat="1"/></cellXfs></styleSheet>')
        w("xl/worksheets/sheet1.xml", f'<?xml version="1.0" encoding="UTF-8"?><worksheet {ns}><sheetData>'
          + "".join(rows) + "</sheetData></worksheet>")
        w("xl/sharedStrings.xml", f'<?xml version="1.0" encoding="UTF-8"?><sst {ns} count="{len(shared)}" uniqueCount="{len(shared)}">'
          + "".join(f"<si><t>{esc(x)}</t></si>" for x in shared) + "</sst>")
    return buf.getvalue()


# Fichiers : nom → octets. Même contenu logique, formats et encodages différents.
def files() -> dict[str, bytes]:
    return {
        "ventes-utf8bom.csv": b"\xef\xbb\xbf" + csv_text(",").encode("utf-8"),
        "ventes-cp1252.csv": csv_text(";", comma=True, fr_dates=True).encode("cp1252"),
        "ventes-utf16.tsv": csv_text("\t").encode("utf-16"),
        "ventes.json": json.dumps(json_records(), ensure_ascii=False, indent=0).encode("utf-8"),
        "ventes.jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in json_records()).encode("utf-8"),
        "ventes.xlsx": xlsx_bytes(),
    }


# --- réponses connues (calcul analytique, détail en commentaire) ------------------------------------------------------
def expected() -> dict:
    n = BASE + DUP                                                   # 240 + 5 = 245 enregistrements
    # unites : marqueurs sur la base (240 = 12 périodes de 20 = 6 périodes de 40)
    #   i ≡ 7 (20) → « NA » : 12 ; i ≡ 13 (20) → vide : 12 ; i ≡ 19 (40) → « null » : 6 ; i ≡ 39 (40) → « - » : 6
    #   les 5 copies (i = 0 … 4) n'ont aucun marqueur.
    missing = {"vides": 12, "NA": 12, "null": 6, "-": 6}
    present = n - sum(missing.values())                             # 245 − 36 = 209
    # somme : base complète 24 × (1 + … + 10) = 24 × 55 = 1320 ; retirer i ≡ 7 (20) → valeur 8 (×12 = 96),
    # i ≡ 13 (20) → valeur 4 (×12 = 48), i ≡ 19 et 39 (40) → valeur 10 (×12 = 120) ; ajouter les copies 1+2+3+4+5 = 15.
    s_unites = 1320 - 96 - 48 - 120 + 15                             # 1071
    # somme des carrés (pour la variance) : base 24 × (1² + … + 10²) = 24 × 385 = 9240 ;
    # retirer 12 × 64 + 12 × 16 + 12 × 100 = 2160 ; ajouter 1 + 4 + 9 + 16 + 25 = 55.
    ss_unites = 9240 - 2160 + 55                                     # 7135
    var_unites = (ss_unites - s_unites ** 2 / present) / (present - 1)
    # médiane : effectifs par valeur v = 1 … 10 sur les présents. Base : 24 par valeur, moins 12 pour v = 8 et v = 4,
    # moins 12 pour v = 10 ; copies : +1 pour v = 1 … 5.
    counts = {v: 24 for v in range(1, 11)}
    counts[8] -= 12
    counts[4] -= 12
    counts[10] -= 12
    for v in range(1, 6):
        counts[v] += 1
    #   cumul : v1 25, v2 50, v3 75, v4 88, v5 113, v6 137 … ; 209 valeurs → médiane = 105e valeur → v = 5
    cum, med = 0, None
    for v in range(1, 11):
        cum += counts[v]
        if med is None and cum >= (present + 1) // 2:
            med = v
    # prix = 1,25 × (k + 1), k = i mod 8 : base 30 périodes × 1,25 × 36 = 1350 ; copies 1,25 × (1+2+3+4+5) = 18,75
    s_prix = 1350 + 18.75                                            # 1368,75 (exact en binaire)
    # valeur : 243 × 100 + 10000 − 9000 = 25300 ; Q1 = Q3 = 100 → bornes IQR [100 ; 100] → 2 aberrantes (enr. 51 et 52)
    s_valeur = 243 * 100 + 10000 - 9000
    # region : 60 chacune sur la base ; copies i = 0 … 4 → Nord, Sud, Est, Ouest, Nord
    region_count = {"Est": 61, "Nord": 62, "Ouest": 61, "Sud": 61}
    # region × produit : i mod 4 et i mod 3 parcourent les 12 couples (restes chinois, 240 = 20 × 12) → 20 chacun ;
    # copies : (Nord,A) (Sud,B) (Est,C) (Ouest,A) (Nord,B) → +1
    pivot = {(r, p): 20 for r in REGIONS for p in PRODUITS}
    for i in range(DUP):
        pivot[(REGIONS[i % 4], PRODUITS[i % 3])] += 1
    # date : 2026-01-01 … 2026-01-30, 8 par jour sur la base, +1 pour les 5 premiers jours
    per_day = {(D0 + timedelta(days=k)).isoformat(): 8 + (1 if k < DUP else 0) for k in range(30)}
    return {
        "enregistrements": n, "colonnes": COLUMNS,
        "unites": {"compte": present, "manquants": n - present, "detail": missing, "somme": s_unites,
                   "moyenne": s_unites / present, "variance": var_unites, "mediane": med, "min": 1, "max": 10, "distincts": 10},
        "prix": {"somme": s_prix, "min": 1.25, "max": 10.0, "distincts": 8},
        "valeur": {"somme": s_valeur, "aberrantes": 2, "aberrantes_enregistrements": [51, 52], "min": -9000, "max": 10000},
        "doublons": {"lignes_en_trop": DUP, "groupes": DUP, "exemples": [[i + 1, BASE + i + 1] for i in range(DUP)]},
        "region_compte": region_count,
        "pivot_region_produit": {f"{r}|{p}": v for (r, p), v in pivot.items()},
        "compte_par_date": per_day, "date_min": "2026-01-01", "date_max": "2026-01-30",
        "top3_valeur_desc": [51, 1, 2],                              # 10000 puis les 100 dans l'ordre d'origine
        "ville_distincts": 4,
    }


def write(folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files().items():
        (folder / name).write_bytes(data)
    exp = expected()
    (folder / "reponses_connues.json").write_text(json.dumps(exp, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return exp


if __name__ == "__main__":
    write(Path(sys.argv[1]))
