"""V0.24 (expérimental, désactivé par défaut) — écriture d'un livrable XLSX, DOCX ou PPTX à partir d'une spécification JSON
ENTIÈREMENT résolue par FYGO (textes, tableaux de valeurs déjà vérifiées), puis relecture indépendante du fichier produit.

Ce fichier n'est PAS importé par FYGO : son texte est exécuté par l'interpréteur de `[chat] livrables_python` (venv-docling :
openpyxl 3.1, python-docx 1.2, python-pptx 1.0, MIT, déjà installés), sous bwrap sans réseau, spécification montée en lecture
seule (`fygo.ingest.isolated`), plafonds de durée et de mémoire. Aucune macro, aucune image, aucun lien ; seules formules : celles compilées par FYGO (V0.25).
Sortie (dernière ligne) : JSON {"b64": fichier, "texte": texte relu, "cellules": valeurs relues des cellules XLSX}.
"""
import base64
import io
import json
import sys


def cell_text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v).replace(".", ",")
    return str(v)


def xlsx(spec):
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Synthèse"
    ws.append([spec["titre"]])
    ws["A1"].font = Font(bold=True, size=14)
    for s in spec["sections"]:
        if s.get("titre"):
            ws.append([s["titre"]])
            ws.cell(ws.max_row, 1).font = Font(bold=True)
        for para in (s.get("texte") or "").split("\n"):
            if para.strip():
                ws.append([para])
        for pt in s.get("points") or []:
            ws.append(["• " + pt])
    used, poser = {"Synthèse"}, []
    for s in spec["sections"]:
        for t in s.get("tableaux") or []:
            base = "".join(c for c in (t.get("titre") or "Tableau") if c not in "[]:*?/\\")[:28].strip() or "Tableau"
            name, k = base, 2
            while name.lower() in {u.lower() for u in used}:
                name, k = f"{base[:25]} {k}", k + 1
            used.add(name)
            sh = wb.create_sheet(name)
            sh.append(list(t["colonnes"]))
            for c in sh[1]:
                c.font = Font(bold=True)
            for r in t["lignes"]:
                sh.append([v if isinstance(v, (int, float)) and not isinstance(v, bool) else ("" if v is None else str(v))
                           for v in r])
            # V0.25 : formules COMPILÉES par FYGO (chat.livrables_chat, grammaire fermée), jamais écrites par le modèle
            for j, f in (t.get("formules") or {}).items():
                poser += [(sh, i + 2, int(j) + 1, "=" + e) for i, e in enumerate(f["excel"]) if e]
            for j, e in (t.get("total") or {}).items():
                poser.append((sh, len(t["lignes"]) + 1, int(j) + 1, "=" + e))
    for sh in wb.worksheets:                          # aucune cellule ne doit être interprétée comme formule
        for row in sh.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value[:1] in "=+-@" and c.data_type == "f":
                    c.data_type = "s"
    for sh, row, col, f in poser:                     # posées APRÈS la neutralisation : seules formules du fichier
        sh.cell(row, col).value = f
    wb.properties.title = spec["titre"]
    wb.properties.creator = "FYGO OS"
    buf = io.BytesIO()
    wb.save(buf)
    data = buf.getvalue()
    wb2 = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    texte, cellules = [], []
    for sh in wb2.worksheets:
        texte.append(f"## {sh.title}")
        for row in sh.iter_rows(values_only=True):
            vals = [v for v in row if v is not None]
            cellules += [[sh.title, v] for v in vals]
            texte.append(" | ".join(cell_text(v) for v in vals))
    return data, "\n".join(texte), cellules


def docx(spec):
    from docx import Document
    d = Document()
    d.core_properties.title = spec["titre"]
    d.core_properties.author = "FYGO OS"
    d.add_heading(spec["titre"], 0)
    for s in spec["sections"]:
        if s.get("titre"):
            d.add_heading(s["titre"], 1)
        for para in (s.get("texte") or "").split("\n"):
            if para.strip():
                d.add_paragraph(para)
        for pt in s.get("points") or []:
            d.add_paragraph(pt, style="List Bullet")
        for t in s.get("tableaux") or []:
            if t.get("titre"):
                d.add_paragraph(t["titre"]).runs[0].bold = True
            tb = d.add_table(rows=1, cols=len(t["colonnes"]))
            tb.style = "Table Grid"
            for c, h in zip(tb.rows[0].cells, t["colonnes"]):
                c.text = str(h)
            for r in t["lignes"]:
                cells = tb.add_row().cells
                for c, v in zip(cells, r):
                    c.text = cell_text(v)
    buf = io.BytesIO()
    d.save(buf)
    data = buf.getvalue()
    d2 = Document(io.BytesIO(data))
    texte = [p.text for p in d2.paragraphs]
    for tb in d2.tables:
        texte += [" | ".join(c.text for c in row.cells) for row in tb.rows]
    return data, "\n".join(texte), []


def pptx(spec):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    p = Presentation()
    p.core_properties.title = spec["titre"]
    p.core_properties.author = "FYGO OS"
    s0 = p.slides.add_slide(p.slide_layouts[0])
    s0.shapes.title.text = spec["titre"]
    s0.placeholders[1].text = "Document produit par FYGO OS"
    per = 12
    for s in spec["sections"]:
        texte = "\n".join([x for x in [(s.get("texte") or "").strip()] if x] + list(s.get("points") or []))
        if texte or not s.get("tableaux"):
            sl = p.slides.add_slide(p.slide_layouts[1])
            sl.shapes.title.text = s.get("titre") or spec["titre"]
            sl.placeholders[1].text = texte
        for t in s.get("tableaux") or []:
            rows = t["lignes"] or [[]]
            for k in range(0, max(len(rows), 1), per):
                part = t["lignes"][k:k + per]
                sl = p.slides.add_slide(p.slide_layouts[5])
                sl.shapes.title.text = (t.get("titre") or s.get("titre") or spec["titre"]) + (f" (suite)" if k else "")
                shp = sl.shapes.add_table(len(part) + 1, len(t["colonnes"]), Inches(0.4), Inches(1.5), Inches(9.2),
                                          Inches(0.4) * (len(part) + 1))
                tb = shp.table
                for j, h in enumerate(t["colonnes"]):
                    tb.cell(0, j).text = str(h)
                for i, r in enumerate(part, 1):
                    for j, v in enumerate(r):
                        tb.cell(i, j).text = cell_text(v)
                for row in tb.rows:
                    for c in row.cells:
                        for para in c.text_frame.paragraphs:
                            for run in para.runs:
                                run.font.size = Pt(11)
    for rid, rel in list(p.part.rels.items()):      # V0.25 : réglages d'imprimante binaires du gabarit par défaut retirés
        if rel.reltype.endswith("/printerSettings"):
            p.part.drop_rel(rid)
    buf = io.BytesIO()
    p.save(buf)
    data = buf.getvalue()
    p2 = Presentation(io.BytesIO(data))
    texte = []
    for sl in p2.slides:
        for sh in sl.shapes:
            if sh.has_text_frame:
                texte.append(sh.text_frame.text)
            if getattr(sh, "has_table", False) and sh.has_table:
                texte += [" | ".join(c.text for c in row.cells) for row in sh.table.rows]
    return data, "\n".join(texte), []


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"], ["--version"]):         # aide sans aucun effet (audit V0.22)
        print(__doc__)
        sys.exit(0)
    spec = json.loads(open(sys.argv[1], encoding="utf-8").read())
    data, texte, cellules = {"xlsx": xlsx, "docx": docx, "pptx": pptx}[spec["format"]](spec)
    print(json.dumps({"b64": base64.b64encode(data).decode(), "texte": texte, "cellules": cellules}, ensure_ascii=False))
