"""Livrables TRAÇABLES d'une analyse de données (V0.12) : classeur XLSX et rapport PDF écrits en bibliothèque standard,
leurs lecteurs de contrôle, et la vérification de la chaîne fichier source → journal → livrables.

- XLSX (zipfile + XML SpreadsheetML écrit à la main) : feuille « Synthèse » (source, SHA-256 du fichier et du journal,
  chiffres clés, points d'attention), une feuille par calcul Cxx (valeurs exactes, nombres en cellules numériques),
  feuille « Traçabilité » (opération, filtres, lignes retenues / exclues, empreintes de chaque calcul, règles). Les
  propriétés du document (docProps/core.xml) portent aussi les deux empreintes. Aucune formule, aucune macro.
- PDF 1.4 minimal (texte + tableaux + graphiques en barres tracés en vectoriel ; polices standard Helvetica, codage
  WinAnsi ; flux NON compressés pour rester relisibles sans outil) : chiffres clés, points d'attention, tableaux,
  graphiques, page de traçabilité. Les caractères hors CP1252 sont translittérés (« − » → « - », « ↗ » → « + »…) par
  `pdf_text`, la même fonction sert au contrôle.
- `livrables.json` : manifeste (source, empreinte du journal, empreinte et contenu de chaque livrable).
- `verify_folder` : relit chaque livrable avec les lecteurs ci-dessous (structure ZIP / XML, table xref du PDF, longueurs
  de flux) et compare son contenu au journal ; le journal est lui-même recalculé depuis le fichier source par
  `fygo.dataset.verify`. Rien n'est exécuté, aucun réseau.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

VERSION = "fygo.datalivrable 0.1"
MANIFESTE = "livrables.json"
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


# --- contenu commun ---------------------------------------------------------------------------------------------------
def calc_table(e: dict) -> tuple[list, list[list]]:
    """Tableau d'un calcul du journal : valeurs clés (classement : rang, part ; série : évolutions) si elles existent,
    sinon le résultat brut (`fygo.dataset.result_table`). Valeurs exactes, non arrondies."""
    from .dataset import result_table
    vc = e.get("valeurs_cles")
    if isinstance(vc, list) and vc and isinstance(vc[0], dict):
        keys: list = []
        for x in vc:
            keys += [k for k in x if k not in keys]
        return keys, [[x.get(k) for k in keys] for x in vc]
    if isinstance(vc, dict):
        return list(vc), [list(vc.values())]
    return result_table(e["resultat"])


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _clean(s) -> str:
    return _CTRL.sub("", str(s))


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _trace_rows(j: dict) -> tuple[list, list[list]]:
    from .dataset import describe_op
    hd = ["Calcul", "Libellé", "Formule", "Opération", "Lignes du fichier", "Retenues", "Doublons retirés",
          "Exclues par filtre", "Empreinte des lignes", "Empreinte du résultat", "Fichier", "SHA-256 du fichier"]
    rows = [[e["id"], e["libelle"], e["formule"], describe_op(e["resultat"]["operation"]), e["lignes"]["fichier"],
             e["lignes"]["retenues"], e["lignes"]["exclues_doublons"], e["lignes"]["exclues_filtres"],
             e["lignes"]["empreinte_liste"], e["empreinte_resultat"], e["fichier"], e["sha256_fichier"]] for e in j["calculs"]]
    return hd, rows


def tracabilite_csv(j: dict) -> str:
    from .dataset import to_csv
    return to_csv(*_trace_rows(j))


# --- XLSX ---------------------------------------------------------------------------------------------------------------
_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def _x(s) -> str:
    return (_clean(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _sheet_xml(rows: list[list], bold_rows: set[int]) -> str:
    widths: dict = {}
    out = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, v in enumerate(row):
            if v is None or v == "":
                continue
            ref = f"{_col(c)}{r}"
            if _is_num(v):
                style = 3 if isinstance(v, int) else 2
                cells.append(f'<c r="{ref}" s="{style}"><v>{repr(v) if isinstance(v, float) else v}</v></c>')
                n = len(f"{v:,.2f}")
            else:
                txt = "vrai" if v is True else "faux" if v is False else str(v)
                cells.append(f'<c r="{ref}" t="inlineStr"{" s=" + chr(34) + "1" + chr(34) if r in bold_rows else ""}>'
                             f'<is><t xml:space="preserve">{_x(txt)}</t></is></c>')
                n = len(txt)
            widths[c] = max(widths.get(c, 8), min(n + 2, 70))
        out.append(f'<row r="{r}">' + "".join(cells) + "</row>")
    cols = "".join(f'<col min="{c + 1}" max="{c + 1}" width="{w}" customWidth="1"/>' for c, w in sorted(widths.items()))
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="{_NS}" xmlns:r="{_RNS}">'
            + (f"<cols>{cols}</cols>" if cols else "") + "<sheetData>" + "".join(out) + "</sheetData></worksheet>")


_STYLES = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="{_NS}">'
           '<numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00"/></numFmts>'
           '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
           '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
           '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
           '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
           '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
           '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
           '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
           '<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
           '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def _sheet_name(s: str, used: set) -> str:
    n = re.sub(r"[\[\]:*?/\\]", " ", _clean(s)).strip()[:31] or "Feuille"
    base, k = n, 2
    while n.lower() in used:
        n = f"{base[:28]} {k}"
        k += 1
    used.add(n.lower())
    return n


def xlsx_sheets(j: dict, journal_sha: str) -> list[tuple[str, list[list], set[int], str | None]]:
    """(nom, lignes, lignes en gras, calcul) de chaque feuille : le contenu exact écrit dans le classeur."""
    from .dataanalyse import key_figures
    from .dataset import describe_op
    used: set = set()
    syn = [["Rapport d'analyse (FYGO OS)"], ["Fichier source", Path(j["fichier"]).name], ["Chemin", j["fichier"]],
           ["SHA-256 du fichier source", j["sha256"]], ["Mesure", j["mesure"]], ["Journal de calcul", "journal.json"],
           ["SHA-256 du journal", journal_sha], ["Vérification", j.get("verification", "python3 -m fygo data verify journal.json")],
           [], ["Chiffre clé", "Valeur", "Calcul"]]
    bold = {1, len(syn)}
    syn += [[lab, val, cid] for lab, val, cid in key_figures(j)]
    if j.get("alertes"):
        syn += [[], ["Point d'attention", "Calculs"]]
        bold.add(len(syn))
        syn += [[a["texte"], ", ".join(a["calculs"])] for a in j["alertes"]]
    sheets = [(_sheet_name("Synthèse", used), syn, bold, None)]
    for e in j["calculs"]:
        hd, rows = calc_table(e)
        head = [[e["id"], e["libelle"]], ["Formule", e["formule"]], ["Opération", describe_op(e["resultat"]["operation"])],
                ["Lignes", f"{e['lignes']['fichier']} dans le fichier, {e['lignes']['retenues']} retenues, "
                           f"{e['lignes']['exclues_doublons']} doublon(s) retiré(s), {e['lignes']['exclues_filtres']} exclue(s) par filtre"],
                ["Empreinte du résultat", e["empreinte_resultat"]], ["SHA-256 du fichier source", e["sha256_fichier"]], []]
        sheets.append((_sheet_name(f"{e['id']} {e['libelle']}", used), head + [hd] + rows, {1, len(head) + 1}, e["id"]))
    hd, rows = _trace_rows(j)
    trace = [hd] + rows + [[], ["Règle", "Texte"]] + [[k, v] for k, v in j["regles"].items() if v]
    sheets.append((_sheet_name("Traçabilité", used), trace, {1, len(rows) + 3}, None))
    return sheets


def write_xlsx(j: dict, journal_sha: str) -> bytes:
    sheets = xlsx_sheets(j, journal_sha)
    src = Path(j["fichier"]).name
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>']
    ct += [f'<Override PartName="/xl/worksheets/sheet{k}.xml" ContentType="application/vnd.openxmlformats-officedocument.'
           f'spreadsheetml.worksheet+xml"/>' for k in range(1, len(sheets) + 1)]
    ct.append("</Types>")
    rels = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{_PKG}">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
            "</Relationships>")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties '
            'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f"<dc:title>{_x('Analyse — ' + src)}</dc:title><dc:creator>FYGO OS ({VERSION})</dc:creator>"
            f"<dc:subject>{_x('source ' + src + ' sha256 ' + j['sha256'])}</dc:subject>"
            f"<cp:keywords>{_x('journal sha256 ' + journal_sha)}</cp:keywords>"
            f"<dc:description>{_x('Vérification : python3 -m fygo data verify journal.json')}</dc:description>"
            "</cp:coreProperties>")
    app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties '
           'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           f"<Application>{_x(VERSION)}</Application></Properties>")
    wb = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="{_NS}" xmlns:r="{_RNS}"><sheets>'
          + "".join(f'<sheet name="{_x(n)}" sheetId="{k}" r:id="rId{k}"/>' for k, (n, _, _, _) in enumerate(sheets, 1))
          + "</sheets></workbook>")
    wbrels = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{_PKG}">'
              + "".join(f'<Relationship Id="rId{k}" Type="{_RNS}/worksheet" Target="worksheets/sheet{k}.xml"/>'
                        for k in range(1, len(sheets) + 1))
              + f'<Relationship Id="rId{len(sheets) + 1}" Type="{_RNS}/styles" Target="styles.xml"/></Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name, text):
            zi = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))     # octets déterministes
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, text.encode("utf-8"))
        put("[Content_Types].xml", "".join(ct))
        put("_rels/.rels", rels)
        put("docProps/core.xml", core)
        put("docProps/app.xml", app)
        put("xl/workbook.xml", wb)
        put("xl/_rels/workbook.xml.rels", wbrels)
        put("xl/styles.xml", _STYLES)
        for k, (_, rows, bold, _) in enumerate(sheets, 1):
            put(f"xl/worksheets/sheet{k}.xml", _sheet_xml(rows, bold))
    return buf.getvalue()


def read_xlsx(data: bytes) -> dict:
    """Lecteur de CONTRÔLE (indépendant du lecteur de données) : vérifie la structure (parties requises, types de contenu,
    relations, XML bien formé) et rend {"feuilles": {nom: [[valeurs]]}, "proprietes": {...}, "erreurs": [...]}. Les
    cellules numériques sont rendues en nombre (int si entier écrit sans point)."""
    errs: list = []
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return {"feuilles": {}, "proprietes": {}, "erreurs": ["archive ZIP illisible"]}
    names = set(z.namelist())
    if z.testzip() is not None:
        errs.append("CRC ZIP invalide")
    for need in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/styles.xml"):
        if need not in names:
            errs.append(f"partie absente : {need}")
    if errs:
        return {"feuilles": {}, "proprietes": {}, "erreurs": errs}
    parsed = {}
    for n in names:
        if n.endswith((".xml", ".rels")):
            try:
                parsed[n] = ET.fromstring(z.read(n))
            except ET.ParseError as e:
                errs.append(f"XML mal formé : {n} ({e})")
    if errs:
        return {"feuilles": {}, "proprietes": {}, "erreurs": errs}
    ctn = "{http://schemas.openxmlformats.org/package/2006/content-types}"
    overrides = {o.get("PartName").lstrip("/") for o in parsed["[Content_Types].xml"].iter(ctn + "Override")}
    defaults = {d.get("Extension") for d in parsed["[Content_Types].xml"].iter(ctn + "Default")}
    for n in names:
        if n not in overrides and n.rsplit(".", 1)[-1] not in defaults:
            errs.append(f"type de contenu absent : {n}")
    for o in overrides:
        if o not in names:
            errs.append(f"type de contenu sans partie : {o}")
    for rel in parsed["_rels/.rels"]:
        if rel.get("Target") not in names:
            errs.append(f"relation vers une partie absente : {rel.get('Target')}")
    rels = {r.get("Id"): "xl/" + r.get("Target") for r in parsed["xl/_rels/workbook.xml.rels"]}
    for t in rels.values():
        if t not in names:
            errs.append(f"relation vers une partie absente : {t}")
    ns = "{" + _NS + "}"
    sheets = {}
    for s in parsed["xl/workbook.xml"].iter(ns + "sheet"):
        part = rels.get(s.get("{" + _RNS + "}id"))
        if part not in parsed:
            continue
        grid: list = []
        for row in parsed[part].iter(ns + "row"):
            r = int(row.get("r"))
            while len(grid) < r:
                grid.append([])
            cells = grid[r - 1]
            for c in row.findall(ns + "c"):
                m = re.fullmatch(r"([A-Z]+)(\d+)", c.get("r", ""))
                if not m or int(m[2]) != r:
                    errs.append(f"référence de cellule invalide : {c.get('r')}")
                    continue
                col = 0
                for ch in m[1]:
                    col = col * 26 + ord(ch) - 64
                col -= 1
                while len(cells) <= col:
                    cells.append(None)
                if c.get("t") == "inlineStr":
                    cells[col] = "".join(t.text or "" for t in c.iter(ns + "t"))
                else:
                    v = c.find(ns + "v")
                    txt = v.text if v is not None else ""
                    cells[col] = int(txt) if re.fullmatch(r"-?\d+", txt or "") else float(txt)
        sheets[s.get("name")] = grid
    props = {}
    if "docProps/core.xml" in parsed:
        for el in parsed["docProps/core.xml"]:
            props[el.tag.rsplit("}", 1)[-1]] = el.text or ""
    return {"feuilles": sheets, "proprietes": props, "erreurs": errs}


# --- PDF ----------------------------------------------------------------------------------------------------------------
_TRANSLIT = {"−": "-", "↗": "+", "↘": "-", " ": " ", " ": " ", "≤": "<=", "≥": ">=",
             "→": "->", "←": "<-", "≠": "!=", "≈": "~", "µ": "µ"}
# largeurs Helvetica (AFM standard, 1/1000 em) des caractères 32 à 126 ; autres : 556
_HW = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + \
      [278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667,
       778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556,
       556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
_PAGE_W, _PAGE_H, _MARGIN = 595, 842, 48
_PDF_HEAD = {"part": "part", "evolution_pct": "évolution", "evolution_n1_pct": "évolution N-1", "precedent": "précédent",
             "precedent_n1": "référence N-1", "annee": "année"}


def pdf_text(s) -> str:
    """Texte tel qu'il est écrit dans le PDF (codage WinAnsi / CP1252) : contrôles retirés, caractères hors CP1252
    translittérés ou remplacés par « ? »."""
    s = _clean(s).replace("\u2197 ", "").replace("\u2198 ", "")     # « ↗ +5,8 % » → « +5,8 % » (le signe suffit)
    s = "".join(_TRANSLIT.get(ch, ch) for ch in s)
    return s.encode("cp1252", "replace").decode("cp1252")


def _width(s: str, size: float, bold: bool = False) -> float:
    w = sum(_HW[ord(ch) - 32] if 32 <= ord(ch) <= 126 else 556 for ch in s)
    return w * size / 1000 * (1.06 if bold else 1.0)


def _pdfstr(s: str) -> str:
    b = pdf_text(s).encode("cp1252")
    out = []
    for c in b:
        ch = chr(c)
        if ch in "()\\":
            out.append("\\" + ch)
        elif c < 32 or c > 126:
            out.append(f"\\{c:03o}")
        else:
            out.append(ch)
    return "(" + "".join(out) + ")"


def _wrap(s: str, size: float, width: float, bold: bool = False) -> list[str]:
    words, lines, cur = pdf_text(s).split(" "), [], ""
    for w in words:
        trial = (cur + " " + w) if cur else w
        if _width(trial, size, bold) <= width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        while _width(w, size, bold) > width:                # mot trop long (empreinte, chemin) : coupé
            k = max(1, int(len(w) * width / _width(w, size, bold)))
            lines.append(w[:k])
            w = w[k:]
        cur = w
    lines.append(cur)
    return lines


class _Doc:
    def __init__(self):
        self.pages: list[list[str]] = []
        self.y = 0.0
        self.new_page()

    def new_page(self):
        self.pages.append([])
        self.y = _PAGE_H - _MARGIN

    def need(self, h: float):
        if self.y - h < _MARGIN + 14:
            self.new_page()

    def text(self, x: float, y: float, s: str, size: float = 9, bold: bool = False, color=None):
        c = self.pages[-1]
        if color:
            c.append(f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg")
        c.append(f"BT /{'F2' if bold else 'F1'} {size:g} Tf {x:.2f} {y:.2f} Td {_pdfstr(s)} Tj ET")
        if color:
            c.append("0 0 0 rg")

    def para(self, s: str, size: float = 9, bold: bool = False, indent: float = 0, gap: float = 2):
        for line in _wrap(s, size, _PAGE_W - 2 * _MARGIN - indent, bold):
            self.need(size + gap)
            self.y -= size + gap
            self.text(_MARGIN + indent, self.y, line, size, bold)

    def rect(self, x, y, w, h, color):
        self.pages[-1].append(f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f 0 0 0 rg")

    def line(self, x1, y1, x2, y2, gray=0.6):
        self.pages[-1].append(f"{gray:.2f} G 0.5 w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S 0 G")

    def table(self, header: list, rows: list[list], size: float = 7.5):
        from .dataanalyse import fr

        def show(h, v):
            if v is None:
                return ""
            if h == "part" and _is_num(v):
                return fr(100 * v, 1) + " %"
            if str(h).endswith("_pct") and _is_num(v):
                return ("+" if v > 0 else "") + fr(v, 1) + " %"
            return fr(v, 2) if isinstance(v, float) else fr(v) if _is_num(v) else v
        cells = [[pdf_text(_PDF_HEAD.get(h, h)) for h in header]] + [[pdf_text(show(h, v)) for h, v in zip(header, r)]
                                                                     for r in rows]
        avail = _PAGE_W - 2 * _MARGIN
        nat = [max(_width(r[k], size, True) for r in cells) + 6 for k in range(len(header))]
        cap = max(avail / max(len(header), 1), 60)
        widths = [min(w, cap) for w in nat]
        scale = min(1.0, avail / sum(widths))
        widths = [w * scale for w in widths]
        numeric = [all(_is_num(r[k]) or r[k] is None for r in rows) and rows for k in range(len(header))]
        for n, r in enumerate(cells):
            self.need(size + 4)
            self.y -= size + 3
            x = _MARGIN
            for k, s in enumerate(r):
                w = widths[k]
                while s and _width(s, size, n == 0) > w - 4:
                    s = s[:-2] + "…" if len(s) > 2 else s[:-1]
                if numeric[k] and n:
                    self.text(x + w - 3 - _width(s, size), self.y, s, size)
                else:
                    self.text(x + 2, self.y, s, size, n == 0)
                x += w
            if n == 0:
                self.line(_MARGIN, self.y - 2, _MARGIN + sum(widths), self.y - 2)

    def bars(self, title: str, labels: list, series: list, size: float = 7):
        """Barres horizontales (une ou deux séries) ; valeurs écrites en bout de barre."""
        from .datachart import nice_ticks
        from .dataanalyse import fr
        colors = [(0.784, 0.451, 0.165), (0.231, 0.431, 0.647)]
        ns = len(series)
        bh = 9 if ns > 1 else 11
        group = bh * ns + 4
        h = 18 + len(labels) * group + 22
        self.need(min(h, _PAGE_H - 2 * _MARGIN - 20))
        self.y -= 13
        self.text(_MARGIN, self.y, title, 10, True)
        if ns > 1:
            for k, (name, _) in enumerate(series):
                self.rect(_MARGIN + 300 + k * 90, self.y - 1, 8, 8, colors[k % 2])
                self.text(_MARGIN + 312 + k * 90, self.y, str(name), 8)
        left = _MARGIN + 110
        plot_w = _PAGE_W - _MARGIN - left - 70
        nums = [abs(v) for _, vs in series for v in vs if _is_num(v)]
        ticks = nice_ticks(0, max(nums or [1]) or 1, 4)
        scale = plot_w / (ticks[-1] or 1)
        self.y -= 6
        top = self.y
        for i, lab in enumerate(labels):
            npages = len(self.pages)
            self.need(group + 4)
            if len(self.pages) != npages:       # saut de page pendant le graphique : l'axe repart de la nouvelle page
                top = self.y
            y0 = self.y - group
            self.text(left - 4 - _width(pdf_text(str(lab))[:24], size), y0 + group / 2 - 2, pdf_text(str(lab))[:24], size)
            for k, (_, vs) in enumerate(series):
                v = vs[i]
                yb = y0 + 2 + (ns - 1 - k) * bh
                bw = abs(v) * scale if _is_num(v) else 0
                if bw:
                    self.rect(left, yb, bw, bh - 2, colors[(k + (0 if ns > 1 else 1)) % 2])
                self.text(left + bw + 3, yb + 1, fr(v, 2) if isinstance(v, float) else fr(v), size - 1)
            self.y = y0
        self.line(left, self.y, left, top, 0.3)
        self.y -= 4


def write_pdf(j: dict, journal_sha: str) -> bytes:
    from .dataanalyse import key_figures
    src = Path(j["fichier"]).name
    d = _Doc()
    d.para(f"Rapport d'analyse - {src}", 16, True, gap=6)
    d.para(f"Fichier source : {j['fichier']}", 8)
    d.para(f"SHA-256 du fichier source : {j['sha256']}", 8)
    d.para(f"Mesure : {j['mesure']}", 8)
    d.para(f"Journal de calcul : journal.json - SHA-256 {journal_sha}", 8)
    d.para("Chaque chiffre porte l'identifiant du calcul qui le produit [Cxx] ; vérification : "
           "python3 -m fygo data verify journal.json (recalcule depuis le fichier source et contrôle ce PDF).", 8)
    d.y -= 6
    d.para("Chiffres clés", 12, True, gap=5)
    for lab, val, cid in key_figures(j):
        d.para(f"{lab} : {val} [{cid}]", 9, indent=6)
    if j.get("alertes"):
        d.y -= 4
        d.para("Points d'attention", 12, True, gap=5)
        for a in j["alertes"][:12]:
            d.para(f"- {a['texte']} [{', '.join(a['calculs'])}]", 8, indent=6)
        if len(j["alertes"]) > 12:
            d.para(f"({len(j['alertes']) - 12} autre(s) point(s) d'attention : voir le rapport HTML ou le classeur)", 8, indent=6)
    for e in j["calculs"]:
        vc = e.get("valeurs_cles")
        if isinstance(vc, list) and vc and "rang" in vc[0]:
            rows = [x for x in vc if x["somme"] is not None][:25]
            d.y -= 8
            d.bars(f"{e['libelle']} [{e['id']}]", [x["valeur"] for x in rows], [("somme", [x["somme"] for x in rows])])
    month = next((e for e in j["calculs"] if e["libelle"].endswith("mensuel")), None)
    if month:
        vals = {x["mois"]: x["somme"] for x in month["valeurs_cles"] if x["mois"] != "(vide)"}
        years = sorted({k[:4] for k in vals})
        pairs = [y for y in years if str(int(y) - 1) in years]
        if pairs:
            n, p = pairs[-1], str(int(pairs[-1]) - 1)
            ms = [f"{m:02d}" for m in range(1, 13) if f"{n}-{m:02d}" in vals or f"{p}-{m:02d}" in vals]
            d.y -= 8
            d.bars(f"{month['libelle']} : {n} comparé à {p} [{month['id']}]", ms,
                   [(p, [vals.get(f"{p}-{m}") for m in ms]), (n, [vals.get(f"{n}-{m}") for m in ms])])
    for e in j["calculs"]:
        if e["resultat"]["operation"]["type"] == "profil":
            continue
        hd, rows = calc_table(e)
        d.y -= 8
        d.para(f"[{e['id']}] {e['libelle']}", 11, True, gap=4)
        d.para(f"Formule : {e['formule']}", 7.5)
        d.para(f"Lignes : {e['lignes']['fichier']} dans le fichier, {e['lignes']['retenues']} retenues, "
               f"{e['lignes']['exclues_doublons']} doublon(s) retiré(s), {e['lignes']['exclues_filtres']} exclue(s) par filtre.", 7.5)
        if e["resultat"]["operation"]["type"] == "pivot" and len(hd) > 8:
            d.para(f"Tableau croisé de {len(hd) - 1} colonnes : voir le classeur (feuille {e['id']}).", 7.5)
            continue
        if len(rows) > 60:
            d.para(f"{len(rows)} lignes : les 60 premières ci-dessous, toutes dans le classeur (feuille {e['id']}).", 7.5)
        d.table(hd, rows[:60])
    d.new_page()
    d.para("Traçabilité", 14, True, gap=6)
    d.para(f"Fichier source : {src} - SHA-256 {j['sha256']}", 8)
    d.para(f"Journal de calcul : journal.json - SHA-256 {journal_sha}", 8)
    for e in j["calculs"]:
        d.y -= 3
        d.para(f"[{e['id']}] {e['libelle']}", 9, True)
        d.para(f"Opération : {e['operation']}", 7, indent=8)
        d.para(f"Empreinte du résultat : {e['empreinte_resultat']}", 7, indent=8)
        d.para(f"Empreinte des lignes retenues : {e['lignes']['empreinte_liste']}", 7, indent=8)
    d.y -= 3
    d.para("Règles de calcul", 11, True, gap=4)
    for k, v in j["regles"].items():
        if v:
            d.para(f"{k} : {v}", 7, indent=8)
    return _assemble(d.pages, {"Title": f"Analyse - {src}", "Subject": f"source {src} sha256 {j['sha256']}",
                               "Keywords": f"journal sha256 {journal_sha}", "Producer": VERSION, "Creator": "FYGO OS"})


def _info_str(s: str) -> str:
    return "<FEFF" + _clean(s).encode("utf-16-be").hex().upper() + ">"


def _assemble(pages: list[list[str]], info: dict) -> bytes:
    n = total = len(pages)
    objs: list[bytes] = []
    # 1 catalogue, 2 pages, 3 F1, 4 F2, 5 info, puis (page, contenu) × n
    kids = " ".join(f"{6 + 2 * k} 0 R" for k in range(n))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    objs.append(("<< " + " ".join(f"/{k} {_info_str(v)}" for k, v in info.items()) + " >>").encode())
    for k, ops in enumerate(pages):
        label = f"Page {k + 1} / {total} - {info.get('Title', '')}"
        foot = f"BT /F1 7 Tf {_MARGIN} 24 Td {_pdfstr(label)} Tj ET"
        stream = ("\n".join(ops + [foot]) + "\n").encode("latin-1")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_PAGE_W} {_PAGE_H}] "
                    f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {7 + 2 * k} 0 R >>".encode())
        objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for k, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{k} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n".encode() + b"0000000000 65535 f \n"
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def _unescape(s: bytes) -> str:
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):
            nx = s[i + 1]
            if 0x30 <= nx <= 0x37:
                m = re.match(rb"[0-7]{1,3}", s[i + 1:i + 4])
                out.append(int(m.group(), 8) & 0xFF)
                i += 1 + len(m.group())
                continue
            out.append({ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}.get(nx, nx))
            i += 2
            continue
        out.append(c)
        i += 1
    return out.decode("cp1252", "replace")


def read_pdf(data: bytes) -> dict:
    """Lecteur de CONTRÔLE d'un PDF à table xref classique, flux non compressés : vérifie l'en-tête, `startxref`, chaque
    entrée de la table xref (l'objet attendu commence bien à cet octet), `/Length` de chaque flux, l'arbre des pages
    (/Count = nombre de pages) ; extrait le texte (opérateurs Tj) page par page et le dictionnaire /Info."""
    errs: list = []
    if not data.startswith(b"%PDF-1."):
        return {"erreurs": ["en-tête %PDF absent"], "pages": 0, "texte": [], "info": {}}
    if not data.rstrip().endswith(b"%%EOF"):
        errs.append("%%EOF final absent")
    m = list(re.finditer(rb"startxref\s+(\d+)\s+%%EOF", data))
    if not m:
        return {"erreurs": errs + ["startxref absent"], "pages": 0, "texte": [], "info": {}}
    x = int(m[-1].group(1))
    xm = re.match(rb"xref\s+0\s+(\d+)\s*\n", data[x:])
    if not xm:
        return {"erreurs": errs + ["startxref ne pointe pas sur une table xref"], "pages": 0, "texte": [], "info": {}}
    count = int(xm.group(1))
    pos = x + xm.end()
    entries = [data[pos + 20 * k: pos + 20 * (k + 1)] for k in range(count)]
    objs = {}
    for k, en in enumerate(entries):
        em = re.fullmatch(rb"(\d{10}) (\d{5}) ([nf])[ \r][\n\r]", en)
        if not em:
            errs.append(f"entrée xref {k} mal formée")
            continue
        if em.group(3) == b"f":
            continue
        off = int(em.group(1))
        om = re.match(rb"(\d+) 0 obj\s*(.*?)\s*endobj", data[off:], re.S)
        if not om or int(om.group(1)) != k:
            errs.append(f"objet {k} : décalage xref faux ({off})")
            continue
        objs[k] = om.group(2)
    tm = re.search(rb"trailer\s*<<(.*?)>>\s*startxref", data[x:], re.S)
    trailer = tm.group(1) if tm else b""
    sm = re.search(rb"/Size (\d+)", trailer)
    if not sm or int(sm.group(1)) != count:
        errs.append("trailer : /Size incohérent")
    streams = {}
    for k, body in objs.items():
        sm2 = re.match(rb"<<(.*?)>>\s*stream\r?\n(.*)endstream$", body, re.S)
        if sm2:
            lm = re.search(rb"/Length (\d+)", sm2.group(1))
            raw = sm2.group(2)
            if not lm or int(lm.group(1)) != len(raw):
                errs.append(f"objet {k} : /Length {lm.group(1).decode() if lm else '?'} ≠ {len(raw)} octets")
            if b"/Filter" in sm2.group(1):
                errs.append(f"objet {k} : flux compressé (non pris en charge par ce lecteur)")
            streams[k] = raw
    root = re.search(rb"/Root (\d+) 0 R", trailer)
    pages_obj = None
    if root and int(root.group(1)) in objs:
        pm = re.search(rb"/Pages (\d+) 0 R", objs[int(root.group(1))])
        pages_obj = int(pm.group(1)) if pm else None
    if pages_obj not in objs:
        errs.append("catalogue sans arbre de pages")
        return {"erreurs": errs, "pages": 0, "texte": [], "info": {}}
    kids = [int(k) for k in re.findall(rb"(\d+) 0 R", re.search(rb"/Kids \[(.*?)\]", objs[pages_obj], re.S).group(1))]
    cm = re.search(rb"/Count (\d+)", objs[pages_obj])
    if not cm or int(cm.group(1)) != len(kids):
        errs.append("/Count ≠ nombre de pages")
    texts = []
    for kid in kids:
        body = objs.get(kid, b"")
        if b"/Type /Page" not in body:
            errs.append(f"objet {kid} : pas une page")
            continue
        cref = re.search(rb"/Contents (\d+) 0 R", body)
        raw = streams.get(int(cref.group(1)), b"") if cref else b""
        texts.append([_unescape(s) for s in re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", raw, re.S)])
    info = {}
    im = re.search(rb"/Info (\d+) 0 R", trailer)
    if im and int(im.group(1)) in objs:
        for key, hexs in re.findall(rb"/(\w+) <FEFF([0-9A-F]*)>", objs[int(im.group(1))]):
            info[key.decode()] = bytes.fromhex(hexs.decode()).decode("utf-16-be")
    return {"erreurs": errs, "pages": len(kids), "objets": len(objs), "texte": texts, "info": info}


# --- manifeste et vérification ------------------------------------------------------------------------------------------
def build(j: dict, journal_text: str) -> tuple[dict, dict]:
    """(fichiers binaires {nom: octets}, manifeste partiel) des livrables XLSX, PDF et CSV de traçabilité."""
    jsha = _sha(journal_text.encode("utf-8"))
    files = {"rapport.xlsx": write_xlsx(j, jsha), "rapport.pdf": write_pdf(j, jsha),
             "tracabilite.csv": tracabilite_csv(j).encode("utf-8")}
    return files, {"journal_sha256": jsha}


def manifest(j: dict, journal_text: str, files: dict) -> dict:
    """Manifeste : source, journal et chaque fichier produit (empreinte, octets, format, calculs qu'il contient)."""
    def calcs_of(name: str) -> list:
        m = re.fullmatch(r"(C\d+)(?:\.fr)?\.csv", name)
        if m:
            return [m[1]]
        if name in ("rapport.xlsx", "rapport.pdf", "rapport.html", "rapport.md", "tracabilite.csv"):
            return [e["id"] for e in j["calculs"]]
        g = next((g for g in j.get("graphiques", []) if g["fichier"] == name), None)
        return [g["calcul"]] if g else []
    return {"module": VERSION, "source": {"fichier": j["fichier"], "sha256": j["sha256"]},
            "journal": {"fichier": "journal.json", "sha256": _sha(journal_text.encode("utf-8"))},
            "livrables": [{"fichier": n, "format": n.rsplit(".", 1)[-1], "octets": len(b),
                           "sha256": _sha(b), "calculs": calcs_of(n)} for n, b in sorted(files.items())],
            "verification": "python3 -m fygo data verify journal.json (recalcul depuis la source, puis contrôle de chaque livrable)"}


def _same(a, b) -> bool:
    if _is_num(a) and _is_num(b):
        return a == b or abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    if a in (None, "") and b in (None, ""):
        return True
    if isinstance(a, bool) or isinstance(b, bool):
        return str(a).lower() in ("true", "vrai") and str(b).lower() in ("true", "vrai") or \
            str(a).lower() in ("false", "faux") and str(b).lower() in ("false", "faux")
    return _clean(a) == _clean(b)


def check_xlsx(data: bytes, j: dict, journal_sha: str) -> list[str]:
    r = read_xlsx(data)
    errs = list(r["erreurs"])
    if errs:
        return errs
    for name, rows, _, cid in xlsx_sheets(j, journal_sha):
        got = r["feuilles"].get(name)
        if got is None:
            errs.append(f"feuille absente : {name}")
            continue
        for k, row in enumerate(rows):
            g = got[k] if k < len(got) else []
            g = g + [None] * (len(row) - len(g))
            if not all(_same(a, b) for a, b in zip(row, g)):
                errs.append(f"feuille « {name} », ligne {k + 1} : contenu différent du journal" + (f" (calcul {cid})" if cid else ""))
                break
        if len(got) > len(rows) and any(any(c not in (None, "") for c in x) for x in got[len(rows):]):
            errs.append(f"feuille « {name} » : lignes en trop")
    if j["sha256"] not in r["proprietes"].get("subject", ""):
        errs.append("propriétés du classeur : empreinte de la source absente")
    if journal_sha not in r["proprietes"].get("keywords", ""):
        errs.append("propriétés du classeur : empreinte du journal absente")
    return errs


def check_pdf(data: bytes, j: dict, journal_sha: str) -> list[str]:
    from .dataanalyse import key_figures
    r = read_pdf(data)
    errs = list(r["erreurs"])
    if errs:
        return errs
    flat = "\n".join("\n".join(p) for p in r["texte"])
    joined = flat.replace("\n", "")
    for lab, val, cid in key_figures(j):
        if pdf_text(f"{lab} : {val} [{cid}]").replace(" ", "") not in joined.replace(" ", ""):
            errs.append(f"chiffre clé absent ou différent : {lab} [{cid}]")
    for e in j["calculs"]:
        if pdf_text(f"Empreinte du résultat : {e['empreinte_resultat']}") not in joined:
            errs.append(f"empreinte du calcul {e['id']} absente de la page de traçabilité")
    if j["sha256"] not in joined or journal_sha not in joined:
        errs.append("empreinte de la source ou du journal absente du texte")
    if j["sha256"] not in r["info"].get("Subject", "") or journal_sha not in r["info"].get("Keywords", ""):
        errs.append("dictionnaire /Info : empreintes absentes")
    return errs


def verify_folder(folder: Path, j: dict, journal_bytes: bytes) -> list[dict]:
    """Contrôles des livrables d'un dossier d'analyse (à ajouter à ceux de `fygo.dataset.verify`)."""
    from .dataset import export
    mpath = folder / MANIFESTE
    if mpath.is_symlink() or not mpath.is_file():
        return []
    try:
        m = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [{"livrable": MANIFESTE, "conforme": False, "raison": f"manifeste illisible : {e}"}]
    out = []
    jsha = _sha(journal_bytes)
    ok = m.get("journal", {}).get("sha256") == jsha and m.get("source", {}).get("sha256") == j["sha256"]
    out.append({"livrable": MANIFESTE, "operation": "journal et source du manifeste", "conforme": ok,
                **({} if ok else {"raison": "le journal ou la source ne correspondent pas au manifeste"})})
    by_id = {e["id"]: e for e in j["calculs"]}
    for it in m.get("livrables", []):
        name = it.get("fichier", "")
        p = folder / name
        c = {"livrable": name, "operation": f"empreinte et contenu ({it.get('format')})"}
        if "/" in name or name.startswith(".") or p.is_symlink() or not p.is_file():
            out.append(dict(c, conforme=False, raison="fichier absent ou refusé"))
            continue
        data = p.read_bytes()
        errs = [] if _sha(data) == it.get("sha256") else ["fichier modifié depuis la production (SHA-256)"]
        if name.endswith(".xlsx"):
            errs += check_xlsx(data, j, jsha)
        elif name.endswith(".pdf"):
            errs += check_pdf(data, j, jsha)
        elif name == "tracabilite.csv":
            errs += [] if data.decode("utf-8", "replace") == tracabilite_csv(j) else ["traçabilité différente du journal"]
        elif re.fullmatch(r"C\d+\.csv", name):
            e = by_id.get(name[:-4])
            errs += [] if e and data.decode("utf-8", "replace") == export(e["resultat"], "csv") else ["tableau différent du journal"]
        elif re.fullmatch(r"C\d+\.fr\.csv", name):
            e = by_id.get(name[:-7])
            errs += [] if e and data.decode("utf-8", "replace") == export(e["resultat"], "csv-fr") else ["tableau différent du journal"]
        out.append(dict(c, conforme=not errs, **({"raison": " ; ".join(errs[:5])} if errs else {})))
    return out


def read_csv_rows(data: bytes) -> list[list[str]]:
    """Relecture d'un CSV produit (UTF-8, BOM éventuel, « , » ou « ; »)."""
    text = data.decode("utf-8-sig")
    delim = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    return list(csv.reader(io.StringIO(text), delimiter=delim))
