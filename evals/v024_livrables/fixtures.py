"""Données FICTIVES de l'essai des livrables (V0.24). Usage : ~/upstream/venv-docling/bin/python fixtures.py DOSSIER
Écrit budget_2025.csv, budget_2026.csv (deux versions d'un même budget) et commande_revisee.docx (tableau Word, version
révisée de la commande du PDF numérisé O3-tableau)."""
import csv
import sys
from pathlib import Path

from docx import Document

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
B25 = [("poste", "montant", "responsable"), ("Fournitures", "12480.5", "Kerboul"), ("Maintenance", "38900", "Le Gall"),
       ("Formation", "7650.25", "Morvan"), ("Déplacements", "5120", "Kerboul"), ("Logiciels", "21300", "Tanguy")]
B26 = [("poste", "montant", "responsable"), ("Fournitures", "11950.5", "Kerboul"), ("Maintenance", "38900", "Le Gall"),
       ("Formation", "9100", "Morvan"), ("Logiciels", "22750.75", "Tanguy"), ("Sécurité", "4300", "Riou")]
for name, rows in (("budget_2025.csv", B25), ("budget_2026.csv", B26)):
    with open(out / name, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
with open(out / "ventes_detail.csv", "w", newline="", encoding="utf-8") as f:     # 40 lignes, valeurs déterministes
    w = csv.writer(f)
    w.writerow(("date", "magasin", "article", "quantite", "montant"))
    for i in range(40):
        w.writerow((f"2026-{1 + i % 12:02d}-{1 + (i * 7) % 28:02d}", ("Brest", "Quimper", "Vannes", "Lorient")[i % 4],
                    ("Ramettes", "Toner", "Classeurs", "Agrafeuses", "Surligneurs")[i % 5], 3 + (i * 37) % 91,
                    round(12.5 + (i * 53) % 977 + (i % 7) * 0.35, 2)))
d = Document()
d.add_heading("Commande révisée (document fictif)", 1)
rows = [("Article", "Quantité", "Prix unitaire", "Total"), ("Ramettes A4", "260", "4,85", "1 261,00"),
        ("Toner noir", "18", "62,40", "1 123,20"), ("Classeurs", "60", "3,10", "186,00"), ("Agrafeuses", "12", "14,90", "178,80"),
        ("Surligneurs", "40", "1,25", "50,00")]
t = d.add_table(rows=0, cols=4)
for r in rows:
    cells = t.add_row().cells
    for c, v in zip(cells, r):
        c.text = v
d.save(out / "commande_revisee.docx")
print("ok")
