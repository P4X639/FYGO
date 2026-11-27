#!/usr/bin/env python3
"""V0.24 chantier C — fichiers FICTIFS et déterministes (graines fixes) du second jeu gelé outils_v024. Aucune donnée réelle.
- livraisons.csv : virgule, décimales à point, dates ISO, poids parfois NA, 3 doublons exacts ;
- energie.csv : point-virgule, décimales à virgule, dates JJ/MM/AAAA, consommations manquantes « - » ;
- stock.xlsx : feuille « Articles » (première) et feuille « Fournisseurs » ; jumeaux CSV pour l'oracle dans oracle/.
Lancer avec ~/upstream/venv-tools/bin/python (openpyxl)."""
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

H = Path(__file__).resolve().parent
OUT, ORA = H / "jeux", H / "oracle"


def livraisons(rng):
    villes = ["Lyon", "Lille", "Nantes", "Bordeaux", "Toulouse"]
    transp = {"Rapide": 1.4, "Eco": 0.8, "Express": 2.1}
    rows = []
    for i in range(1, 801):
        d = date(2025, 1, 1) + timedelta(days=rng.randrange(0, 365))
        t = rng.choice(list(transp))
        p = round(rng.uniform(0.5, 40), 1)
        cout = round(4 + p * transp[t] + rng.uniform(0, 3), 2)
        delai = max(1, int(rng.gauss({"Rapide": 3, "Eco": 6, "Express": 1.5}[t], 1.2)))
        st = "retard" if rng.random() < 0.12 else "livrée"
        rows.append([f"L{i:04d}", d.isoformat(), t, rng.choice(villes), "NA" if rng.random() < 0.04 else f"{p:.1f}",
                     str(delai), f"{cout:.2f}", st])
    rows += [rows[10], rows[300], rows[555]]
    head = ["Livraison", "Date", "Transporteur", "Ville", "Poids", "Délai", "Coût", "Statut"]
    with open(OUT / "livraisons.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([head] + rows)


def energie(rng):
    sites = {"Alpha": 120.0, "Bravo": 85.0, "Charlie": 150.0}
    lines = ["Date;Site;Compteur;Consommation;Pic;Panne"]
    d0 = date(2025, 1, 1)
    for k in range(365):
        d = d0 + timedelta(days=k)
        for s, base in sites.items():
            c = base * (1.25 if d.month in (1, 2, 12) else 1.0) + rng.gauss(0, 12)
            pic = c / 24 * rng.uniform(1.6, 2.4)
            cs = "-" if rng.random() < 0.03 else f"{c:.1f}".replace(".", ",")
            lines.append(f"{d:%d/%m/%Y};{s};{s[0]}-{1 + k % 2};{cs};{pic:.2f}".replace(".", ",") + (";oui" if rng.random() < 0.02 else ";non"))
    (OUT / "energie.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def stock(rng, wb):
    ws = wb.active
    ws.title = "Articles"
    head = ["Référence", "Famille", "Prix", "Stock", "Seuil"]
    ws.append(head)
    tw = [head]
    fam = ["Visserie", "Outillage", "Électricité", "Peinture"]
    for i in range(1, 181):
        f = rng.choice(fam)
        prix = round(rng.uniform(0.5, 120), 2)
        st = rng.randint(0, 500)
        seuil = rng.choice([10, 20, 50])
        stv = None if rng.random() < 0.05 else st
        ws.append([f"A-{i:03d}", f, prix, stv, seuil])
        tw.append([f"A-{i:03d}", f, f"{prix:.2f}", "" if stv is None else str(st), str(seuil)])
    with open(ORA / "stock.xlsx#Articles.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(tw)
    e = wb.create_sheet("Fournisseurs")
    h2 = ["Fournisseur", "Pays", "Délai", "Note"]
    e.append(h2)
    tw2 = [h2]
    for n, p, dl, no in [("Ferro", "France", 5, 4.2), ("Bolt", "Allemagne", 9, 3.8), ("Pinto", "Italie", 7, 4.5),
                         ("Volta", "France", 3, 3.1), ("Lacca", "Espagne", 11, 4.0), ("Klemm", "Allemagne", 6, 4.7)]:
        e.append([n, p, dl, no])
        tw2.append([n, p, str(dl), f"{no:.1f}"])
    with open(ORA / "stock.xlsx#Fournisseurs.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(tw2)


if __name__ == "__main__":
    import openpyxl
    livraisons(random.Random(20261127))
    energie(random.Random(20261128))
    wb = openpyxl.Workbook()
    stock(random.Random(20261129), wb)
    wb.properties.created = wb.properties.modified = datetime(2026, 11, 27)
    wb.save(OUT / "stock.xlsx")
    print("ok")
