#!/usr/bin/env python3
"""Jeux de données SYNTHÉTIQUES du chantier V0.11 « assistant analyste de données ». Reproductibles (graines fixes),
bibliothèque standard seule, n'importe PAS `fygo`. Aucune donnée réelle : noms de fournisseurs, techniciens, villes et
entrepôts inventés.

Usage : python3 evals/data_v011/generer.py [DOSSIER]   (défaut : evals/data_v011/jeux)

Trois jeux indépendants (graines, colonnes et formats différents) :

1. `achats.csv` — achats fournisseurs, CSV « ; » à la française : montants « 1 234,50 € » (milliers à espace, espace
   insécable ou espace fine insécable), poids « 12 kg » / « 3,5 kg » / « 1 250 kg », dates JJ/MM/AAAA et ISO mélangées,
   manquants (vide, « NA », « - »), doublons exacts, quasi-doublons (mise en forme différente), DEUX colonnes de montant
   (« Montant HT » et « Montant TTC »).
2. `stocks.xlsx` — mouvements de stock, classeur écrit à la main (zipfile) : dates en numéro de série (style 14) ET en
   texte (« 15/03/2025 », ISO), valeurs numériques ET texte (« 1 234,50 € »), quantités texte « 1 200 », marqueurs NA,
   deux colonnes d'en-tête identique « montant » (HT et TTC non étiquetés), doublons exacts et quasi-doublons.
3. `interventions.json` — liste d'objets : coûts en nombre JSON ou en texte (« 1 234,50 € »), null / clé absente / « NA »,
   objet imbriqué (`site.ville`), durées en unités MÉLANGÉES (« 1,5 h », « 45 min ») : à signaler, pas à additionner,
   aucun relevé en avril (trou de calendrier), doublons exacts et quasi-doublons (casse, espaces).
"""
from __future__ import annotations

import io
import json
import random
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

SEPS = [" ", " ", " "]          # séparateurs de milliers : espace, insécable, fine insécable


def fr_amount(cents: int, rng: random.Random, unit: str | None = "€", sep: str | None = None) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    e, c = divmod(cents, 100)
    s = f"{e:,}".replace(",", sep if sep is not None else rng.choice(SEPS))
    txt = f"{sign}{s},{c:02d}"
    return f"{txt} {unit}" if unit else txt


def fr_date(d: date, rng: random.Random, p_iso: float = 0.4) -> str:
    return d.isoformat() if rng.random() < p_iso else d.strftime("%d/%m/%Y")


# --- 1. achats.csv --------------------------------------------------------------------------------------------------
ACH_COLS = ["N° commande", "Date", "Fournisseur", "Catégorie", "Quantité", "Poids", "Montant HT", "Montant TTC", "Statut"]
FOURN = ["Atelier Bresle", "Coopérative du Vexin", "Métallerie Orvane", "Papeterie Lunel"]
CATEG = ["Emballage", "Matière", "Outillage"]


def achats() -> str:
    rng = random.Random(110101)
    rows = []
    for n in range(1, 79):
        d = date(2025, 1, 1) + timedelta(days=rng.randrange(0, 181))      # janvier à juin 2025
        ht = rng.randrange(4_000, 2_400_000)                                # centimes
        if n == 41:
            ht = 9_875_000                                                  # valeur aberrante volontaire (98 750,00)
        ttc = round(ht * 1.2)
        kg10 = rng.randrange(5, 15_000)                                     # dixièmes de kg
        poids = f"{kg10 // 10:,}".replace(",", " ") + ("" if kg10 % 10 == 0 else f",{kg10 % 10}") + " kg"
        r = [f"CMD-2025-{n:04d}", fr_date(d, rng), rng.choice(FOURN), rng.choice(CATEG), str(rng.randrange(1, 500)),
             poids, fr_amount(ht, rng, "€" if rng.random() < 0.7 else None), fr_amount(ttc, rng, "€" if rng.random() < 0.7 else None),
             rng.choice(["Livrée", "Livrée", "En attente"])]
        rows.append(r)
    # manquants volontaires
    rows[3][1] = ""
    rows[17][1] = "NA"
    rows[5][2] = "-"
    rows[29][2] = ""
    rows[8][4] = "NA"
    rows[22][5] = ""
    rows[11][6] = "NA"
    rows[33][6] = "-"
    rows[47][6] = ""
    rows[52][7] = "NA"
    # quasi-doublons : même contenu, mise en forme différente (signalés, PAS retirés)
    src1 = next(k for k in range(14, 70) if any(c in rows[k][6] for c in SEPS))      # montant à séparateur de milliers
    q1 = list(rows[src1])
    q1[6] = q1[6].replace(" ", "").replace(" ", "").replace(" ", "")       # « 1234,50 € » au lieu de « 1 234,50 € »
    q2 = list(rows[27])
    q2[2] = "  " + q2[2].upper() + " "                                                # casse et espaces
    q3 = list(rows[60])
    y, m, dd = (q3[1].split("-") if "-" in q3[1] else list(reversed(q3[1].split("/"))))
    q3[1] = f"{dd}/{m}/{y}" if "-" in rows[60][1] else f"{y}-{m}-{dd}"               # même date, autre format
    # doublons exacts : copie intégrale
    for pos, src in ((20, 7), (50, 19), (70, 44)):
        rows.insert(pos, list(rows[src]))
    rows.insert(35, q1)
    rows.insert(64, q2)
    rows.append(q3)
    out = io.StringIO()
    out.write(";".join(ACH_COLS) + "\n")
    for r in rows:
        out.write(";".join(r) + "\n")
    return out.getvalue()


# --- 2. stocks.xlsx --------------------------------------------------------------------------------------------------
STK_COLS = ["Date", "Entrepôt", "Article", "Quantité", "Valeur", "montant", "montant"]
ENTREPOTS = ["Lyon-Sud", "Rennes Nord", "Douai"]
ARTICLES = ["Palette bois", "Film étirable", "Carton double", "Sangle"]


def stocks_rows() -> list[list]:
    """Cellules logiques : ("n", nombre) | ("d", date) | ("s", texte) | None (absente)."""
    rng = random.Random(220202)
    rows = []
    for n in range(60):
        d = date(2025, 1, 1) + timedelta(days=rng.randrange(0, 273))       # janvier à septembre 2025
        dc = ("d", d)
        if n % 9 == 4:
            dc = ("s", d.strftime("%d/%m/%Y"))
        elif n % 13 == 6:
            dc = ("s", d.isoformat())
        q = rng.randrange(1, 2400)
        qc = ("n", q) if q < 1000 or n % 2 else ("s", f"{q:,}".replace(",", " "))
        v = rng.randrange(1_000, 900_000)                                 # centimes
        vc = ("n", v / 100) if n % 4 else ("s", fr_amount(v, rng, "€" if n % 8 else None, " "))
        ht = rng.randrange(1_000, 300_000)
        rows.append([dc, ("s", rng.choice(ENTREPOTS)), ("s", rng.choice(ARTICLES)), qc, vc, ("n", ht / 100),
                     ("n", round(ht * 1.2) / 100)])
    rows[2][0] = None
    rows[10][1] = ("s", "NA")
    rows[15][3] = ("s", "NA")
    rows[25][4] = None
    rows[31][4] = ("s", "-")
    # quasi-doublon : la même valeur saisie en nombre puis en texte
    q = list(rows[13])                                                 # 13 % 4 ≠ 0 : valeur numérique dans l'original
    q[4] = ("s", fr_amount(round(rows[13][4][1] * 100), random.Random(1), None, " "))
    for pos, src in ((18, 5), (40, 33)):
        rows.insert(pos, list(rows[src]))
    rows.insert(45, q)
    return rows


def xlsx(columns: list[str], rows: list[list], sheet: str) -> bytes:
    shared: list[str] = []
    pos: dict[str, int] = {}

    def s(v: str) -> int:
        if v not in pos:
            pos[v] = len(shared)
            shared.append(v)
        return pos[v]

    def esc(t: str) -> str:
        return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def ref(k: int, n: int) -> str:
        return "ABCDEFGHIJ"[k] + str(n)
    xml_rows = ['<row r="1">' + "".join(f'<c r="{ref(k, 1)}" t="s"><v>{s(c)}</v></c>' for k, c in enumerate(columns)) + "</row>"]
    for n, r in enumerate(rows, 2):
        cs = []
        for k, cell in enumerate(r):
            if cell is None:
                continue
            kind, v = cell
            if kind == "d":
                cs.append(f'<c r="{ref(k, n)}" s="1"><v>{(v - date(1899, 12, 30)).days}</v></c>')
            elif kind == "n":
                cs.append(f'<c r="{ref(k, n)}"><v>{v!r}</v></c>')
            elif k % 2:
                cs.append(f'<c r="{ref(k, n)}" t="inlineStr"><is><t>{esc(v)}</t></is></c>')
            else:
                cs.append(f'<c r="{ref(k, n)}" t="s"><v>{s(v)}</v></c>')
        xml_rows.append(f'<row r="{n}">' + "".join(cs) + "</row>")
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    pr = "http://schemas.openxmlformats.org/package/2006/relationships"
    ct = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def w(name, text):
            zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, text)
        w("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          f'<Override PartName="/xl/workbook.xml" ContentType="{ct}.sheet.main+xml"/>'
          f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{ct}.worksheet+xml"/>'
          f'<Override PartName="/xl/sharedStrings.xml" ContentType="{ct}.sharedStrings+xml"/>'
          f'<Override PartName="/xl/styles.xml" ContentType="{ct}.styles+xml"/></Types>')
        w("_rels/.rels", f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{pr}"><Relationship Id="rId1" '
          f'Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        w("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8"?><workbook {ns} {rns}><sheets>'
          f'<sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        w("xl/_rels/workbook.xml.rels", f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{pr}">'
          f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
          f'<Relationship Id="rId2" Type="{rel}/sharedStrings" Target="sharedStrings.xml"/>'
          f'<Relationship Id="rId3" Type="{rel}/styles" Target="styles.xml"/></Relationships>')
        w("xl/styles.xml", f'<?xml version="1.0" encoding="UTF-8"?><styleSheet {ns}><fonts count="1"><font/></fonts>'
          '<fills count="1"><fill/></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
          '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14" applyNumberFormat="1"/></cellXfs></styleSheet>')
        w("xl/worksheets/sheet1.xml", f'<?xml version="1.0" encoding="UTF-8"?><worksheet {ns}><sheetData>'
          + "".join(xml_rows) + "</sheetData></worksheet>")
        w("xl/sharedStrings.xml", f'<?xml version="1.0" encoding="UTF-8"?><sst {ns} count="{len(shared)}" uniqueCount="{len(shared)}">'
          + "".join(f"<si><t>{esc(x)}</t></si>" for x in shared) + "</sst>")
    return buf.getvalue()


# --- 3. interventions.json -------------------------------------------------------------------------------------------
TECHS = ["Inès Varlet", "Bastien Morel-Kady", "Odile Ferrant", "Yanis Querbe"]
VILLES = ["Valmont-sur-Lys", "Saint-Aubrac", "Port-Garance"]


def interventions() -> str:
    rng = random.Random(330303)
    out = []
    months = [1, 2, 3, 5, 6]                                           # aucun relevé en avril
    for n in range(1, 56):
        m = months[(n - 1) % len(months)]
        d = date(2025, m, rng.randrange(1, 29))
        cents = rng.randrange(8_000, 450_000)
        k = n % 5
        cout = (cents // 100 if k == 0 else (cents / 100 if k in (1, 2) else fr_amount(cents, rng, "€" if k == 3 else None)))
        duree = f"{rng.randrange(1, 9)},{rng.choice([0, 5])} h" if n % 3 else f"{rng.choice([20, 30, 45])} min"
        o = {"ref": f"INT-{n:04d}", "date": fr_date(d, rng, 0.5), "technicien": rng.choice(TECHS),
             "site": {"ville": rng.choice(VILLES)}, "duree": duree, "cout": cout,
             "statut": rng.choice(["clôturée", "clôturée", "ouverte"])}
        out.append(o)
    out[4]["cout"] = None
    out[9]["cout"] = "NA"
    del out[13]["cout"]                                                 # clé absente
    out[21]["cout"] = ""
    out[7]["date"] = None
    out[30]["technicien"] = "-"
    q = json.loads(json.dumps(out[16]))
    q["technicien"] = q["technicien"].lower() + " "
    q2 = json.loads(json.dumps(out[38]))
    q2["site"]["ville"] = q2["site"]["ville"].upper()
    for pos, src in ((12, 2), (44, 26)):
        out.insert(pos, json.loads(json.dumps(out[src])))
    out.insert(25, q)
    out.append(q2)
    return json.dumps(out, ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str]) -> int:
    d = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent / "jeux"
    d.mkdir(parents=True, exist_ok=True)
    (d / "achats.csv").write_text(achats(), encoding="utf-8")
    (d / "stocks.xlsx").write_bytes(xlsx(STK_COLS, stocks_rows(), "mouvements"))
    (d / "interventions.json").write_text(interventions(), encoding="utf-8")
    print(f"{d}/achats.csv, stocks.xlsx, interventions.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
