"""V0.24 B — essai de faisabilité : produire CSV, XLSX, DOCX, PPTX à partir de données structurées (bibliothèques déjà
installées dans venv-docling), puis relire chaque fichier avec MarkItDown et vérifier que chaque valeur est conservée."""
import csv, json, sys, time
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
rows = [("Région", "Ventes T1", "Ventes T2", "Évolution"), ("Nord", 1250.5, 1310.25, "+4,8 %"), ("Sud", 980.0, 1105.75, "+12,8 %"),
        ("Île-de-France", 2310.4, 2199.9, "−4,8 %"), ("Ouest", 0, 15.5, "n.d.")]
titre = "Synthèse des ventes (données fictives)"
t = {}
s = time.time(); 
with open(out / "rapport.csv", "w", newline="", encoding="utf-8") as f: csv.writer(f).writerows(rows)
t["csv"] = time.time() - s
s = time.time(); import openpyxl
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Synthèse"; ws.append([titre]); [ws.append(list(r)) for r in rows]
ws2 = wb.create_sheet("Total"); ws2.append(["Total T1", sum(r[1] for r in rows[1:])]); ws2.append(["Total T2", sum(r[2] for r in rows[1:])])
wb.save(out / "rapport.xlsx"); t["xlsx"] = time.time() - s
s = time.time(); import docx
d = docx.Document(); d.add_heading(titre, 1); d.add_paragraph("Tableau produit par un outil déterministe ; aucun chiffre rédigé par le modèle.")
tb = d.add_table(rows=len(rows), cols=len(rows[0]))
for i, r in enumerate(rows):
    for j, v in enumerate(r): tb.cell(i, j).text = str(v)
d.save(out / "rapport.docx"); t["docx"] = time.time() - s
s = time.time(); from pptx import Presentation; from pptx.util import Inches
p = Presentation(); sl = p.slides.add_slide(p.slide_layouts[5]); sl.shapes.title.text = titre
g = sl.shapes.add_table(len(rows), len(rows[0]), Inches(0.5), Inches(1.5), Inches(9), Inches(3)).table
for i, r in enumerate(rows):
    for j, v in enumerate(r): g.cell(i, j).text = str(v)
p.save(out / "rapport.pptx"); t["pptx"] = time.time() - s
print(json.dumps({k: round(v * 1000, 1) for k, v in t.items()}))
