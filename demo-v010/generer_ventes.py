#!/usr/bin/env python3
"""Jeu de ventes SYNTHÉTIQUE pour le cas pratique FYGO Data V0.10 — reproductible (graine fixe), bibliothèque standard seule,
n'importe pas `fygo`. Aucune donnée réelle.

Usage : python3 demo-v010/generer_ventes.py DOSSIER   → DOSSIER/ventes.csv et DOSSIER/ventes.xlsx (même contenu logique)

- 12 mois (janvier à décembre 2025), 6 produits, 5 régions, quantités, prix unitaires, remises (fractions), payé (booléen) ;
- CSV « à la française » : séparateur « ; », virgule décimale, dates JJ/MM/AAAA, UTF-8 ;
- XLSX écrit à la main (zipfile) : nombres, dates en numéro de série (style 14), chaînes partagées ET en ligne, booléens ;
- défauts VOLONTAIRES : quantités vides, prix « NA », remises vides, régions vides, dates vides, une quantité aberrante,
  12 lignes exactement dupliquées (copie intégrale d'une ligne, numéro de commande compris).
"""
from __future__ import annotations

import io
import random
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

SEED = 20261120
COLUMNS = ["commande", "date", "produit", "region", "quantite", "prix_unitaire", "remise", "paye"]
PRODUITS = {"Clavier": 39.9, "Souris": 19.5, "Écran 27": 249.0, "Casque": 79.0, "Webcam": 59.9, "Station d'accueil": 149.0}
REGIONS = {"Nord": 1.0, "Sud": 1.35, "Est": 0.8, "Ouest": 1.15, "Centre": 0.6}     # poids de tirage (performances différentes)
REMISES = [0.0, 0.0, 0.0, 0.05, 0.1, 0.15]


def rows() -> list[dict]:
    """Lignes logiques (valeurs Python ; None = manquant ; « NA » = marqueur texte), duplications comprises, ordre final."""
    rnd = random.Random(SEED)
    out = []
    regions = list(REGIONS)
    weights = [REGIONS[r] for r in regions]
    for n in range(1, 601):
        d = date(2025, 1, 1) + timedelta(days=rnd.randrange(365))
        prod = rnd.choice(list(PRODUITS))
        prix = round(PRODUITS[prod] * rnd.choice([1.0, 1.0, 0.95, 1.05]), 2)
        out.append({"commande": f"C{n:05d}", "date": d, "produit": prod, "region": rnd.choices(regions, weights)[0],
                    "quantite": rnd.randint(1, 20), "prix_unitaire": prix, "remise": rnd.choice(REMISES),
                    "paye": rnd.random() < 0.9})
    # défauts volontaires, à des positions tirées (reproductibles)
    pos = rnd.sample(range(600), 22)
    for k in pos[0:5]:
        out[k]["quantite"] = None
    for k in pos[5:9]:
        out[k]["prix_unitaire"] = "NA"
    for k in pos[9:15]:
        out[k]["remise"] = None
    for k in pos[15:18]:
        out[k]["region"] = None
    for k in pos[18:20]:
        out[k]["date"] = None
    out[pos[20]]["quantite"] = 500                        # valeur aberrante (saisie erronée simulée)
    # 12 lignes dupliquées à l'identique, insérées plus loin dans le fichier
    for k in rnd.sample(range(600), 12):
        out.insert(rnd.randrange(k + 1, len(out) + 1), dict(out[k]))
    return out


def _num_fr(x) -> str:
    return repr(x).replace(".", ",") if isinstance(x, float) else str(x)


def csv_text() -> str:
    lines = [";".join(COLUMNS)]
    for r in rows():
        cells = [r["commande"], r["date"].strftime("%d/%m/%Y") if r["date"] else "", r["produit"], r["region"] or "",
                 "" if r["quantite"] is None else str(r["quantite"]),
                 r["prix_unitaire"] if isinstance(r["prix_unitaire"], str) else _num_fr(r["prix_unitaire"]),
                 "" if r["remise"] is None else _num_fr(float(r["remise"])), "oui" if r["paye"] else "non"]
        lines.append(";".join(cells))
    return "\n".join(lines) + "\n"


def xlsx_bytes() -> bytes:
    shared: list[str] = []
    pos: dict[str, int] = {}

    def s(v: str) -> int:
        if v not in pos:
            pos[v] = len(shared)
            shared.append(v)
        return pos[v]

    def esc(t: str) -> str:
        return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&apos;")
    col = "ABCDEFGH"
    xml_rows = ['<row r="1">' + "".join(f'<c r="{col[k]}1" t="s"><v>{s(c)}</v></c>' for k, c in enumerate(COLUMNS)) + "</row>"]
    for n, r in enumerate(rows(), 2):
        c = [f'<c r="A{n}" t="inlineStr"><is><t>{r["commande"]}</t></is></c>']       # chaîne en ligne
        if r["date"]:
            c.append(f'<c r="B{n}" s="1"><v>{(r["date"] - date(1899, 12, 30)).days}</v></c>')
        c.append(f'<c r="C{n}" t="s"><v>{s(r["produit"])}</v></c>')
        if r["region"]:
            c.append(f'<c r="D{n}" t="s"><v>{s(r["region"])}</v></c>')
        if r["quantite"] is not None:
            c.append(f'<c r="E{n}"><v>{r["quantite"]}</v></c>')
        p = r["prix_unitaire"]
        c.append(f'<c r="F{n}" t="s"><v>{s(p)}</v></c>' if isinstance(p, str) else f'<c r="F{n}"><v>{p!r}</v></c>')
        if r["remise"] is not None:
            c.append(f'<c r="G{n}"><v>{float(r["remise"])!r}</v></c>')
        c.append(f'<c r="H{n}" t="b"><v>{1 if r["paye"] else 0}</v></c>')
        xml_rows.append(f'<row r="{n}">' + "".join(c) + "</row>")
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
          '<sheet name="ventes" sheetId="1" r:id="rId1"/></sheets></workbook>')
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


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 1
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    (out / "ventes.csv").write_text(csv_text(), encoding="utf-8")
    (out / "ventes.xlsx").write_bytes(xlsx_bytes())
    print(f"{out}/ventes.csv et ventes.xlsx : {len(rows())} lignes de données")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
