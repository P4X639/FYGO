#!/usr/bin/env python3
"""V0.23 chantier A — fichiers de données FICTIFS et déterministes (graines fixes) du jeu outils_v023. Aucune donnée réelle.
- commandes.csv : virgule, décimales à point, dates ISO, remises parfois vides, statut, 2 doublons exacts ;
- capteurs.csv : point-virgule, décimales à virgule, dates JJ/MM/AAAA, températures « 21,5 », manquants NA ;
- budget.xlsx : feuille « Dépenses » (Mois en date, Service, Poste, Montant, Prévu) et feuille « Effectifs » ;
- notes.xlsx : feuille unique « Notes » (Élève, Classe, Matière, Note avec cellules vides = absences, Coefficient).
Les classeurs sont écrits par openpyxl (valeurs, aucune formule) ; un JUMEAU CSV de chaque feuille (décimales à point,
dates ISO, manquant = vide) est écrit dans oracle/, HORS des racines de l'espace documentaire : il ne sert qu'à l'oracle.
Lancer avec ~/upstream/venv-tools/bin/python (openpyxl). Relancer régénère les mêmes données (empreintes dans le jeu)."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

H = Path(__file__).resolve().parent
OUT, ORA = H / "jeux", H / "oracle"


def commandes(rng):
    regions = ["Nord", "Sud", "Est", "Ouest"]
    produits = {"Lampe Oslo": ("Luminaire", 39.9), "Applique Riga": ("Luminaire", 54.0), "Chaise Tallinn": ("Mobilier", 89.0),
                "Table Vilnius": ("Mobilier", 249.0), "Tapis Bergen": ("Textile", 129.0), "Plaid Turku": ("Textile", 45.5),
                "Vase Malmö": ("Décoration", 24.9)}
    clients = [f"CL-{i:03d}" for i in range(1, 61)]
    rows = []
    for i in range(1, 951):
        d = date(2025, 1, 1) + timedelta(days=rng.randrange(0, 365))
        p = rng.choice(list(produits))
        cat, prix = produits[p]
        q = rng.randint(1, 12)
        rem = "" if rng.random() < 0.3 else str(rng.choice([5, 10, 15, 20]))
        st = rng.choices(["livrée", "annulée", "en attente"], [85, 8, 7])[0]
        rows.append([f"C{i:05d}", d.isoformat(), rng.choice(clients), rng.choice(regions), p, cat, str(q), f"{prix:.2f}", rem, st])
    rows += [rows[40], rows[612]]                                      # 2 doublons exacts
    head = ["Commande", "Date", "Client", "Région", "Produit", "Catégorie", "Quantité", "Prix unitaire", "Remise", "Statut"]
    with open(OUT / "commandes.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([head] + rows)


def capteurs(rng):
    capt = {"T-01": "Atelier", "T-02": "Atelier", "T-03": "Stockage", "T-04": "Stockage", "T-05": "Bureaux", "T-06": "Serveurs"}
    base = {"Atelier": 19.0, "Stockage": 14.5, "Bureaux": 21.0, "Serveurs": 23.5}
    lines = ["Date;Capteur;Zone;Température;Humidité;Alerte"]
    for i in range(1100):
        d = date(2025, 1, 1) + timedelta(days=rng.randrange(0, 334))
        c = rng.choice(list(capt))
        z = capt[c]
        t = base[z] + rng.gauss(0, 2.2) + (3 if d.month in (7, 8) else 0)
        h = rng.uniform(30, 75)
        ts = "NA" if rng.random() < 0.03 else f"{t:.1f}".replace(".", ",")
        hs = "NA" if rng.random() < 0.05 else f"{h:.1f}".replace(".", ",")
        al = "oui" if (ts != "NA" and t > base[z] + 4) else "non"
        lines.append(f"{d:%d/%m/%Y};{c};{z};{ts};{hs};{al}")
    (OUT / "capteurs.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def budget(rng, wb):
    ws = wb.active
    ws.title = "Dépenses"
    head = ["Mois", "Service", "Poste", "Montant", "Prévu"]
    ws.append(head)
    twin = [head]
    services = ["Informatique", "Ressources humaines", "Logistique", "Marketing", "Direction"]
    postes = ["Fournitures", "Prestations", "Déplacements", "Logiciels"]
    for m in range(1, 13):
        for s in services:
            for p in postes:
                if rng.random() < 0.15:
                    continue
                prev = round(rng.uniform(800, 9000), -1)
                mt = round(prev * rng.uniform(0.7, 1.35), 2)
                d = date(2025, m, 1)
                mts = None if rng.random() < 0.03 else mt
                ws.append([d, s, p, mts, prev])
                twin.append([d.isoformat(), s, p, "" if mts is None else f"{mt:.2f}", f"{prev:.2f}"])
    for c in ws["A"][1:]:
        c.number_format = "yyyy-mm-dd"
    with open(ORA / "budget.xlsx#Dépenses.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(twin)
    e = wb.create_sheet("Effectifs")
    e.append(["Service", "Effectif", "Site"])
    tw = [["Service", "Effectif", "Site"]]
    for s, n, site in [("Informatique", 14, "Rennes"), ("Ressources humaines", 6, "Rennes"), ("Logistique", 23, "Brest"),
                       ("Marketing", 9, "Rennes"), ("Direction", 4, "Rennes")]:
        e.append([s, n, site])
        tw.append([s, str(n), site])
    with open(ORA / "budget.xlsx#Effectifs.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(tw)


def notes(rng, wb):
    ws = wb.active
    ws.title = "Notes"
    head = ["Élève", "Classe", "Matière", "Note", "Coefficient"]
    ws.append(head)
    twin = [head]
    coef = {"Mathématiques": 4, "Français": 3, "Histoire": 2, "Anglais": 2, "Physique": 3}
    for cl in ["3A", "3B", "3C"]:
        for k in range(1, 23):
            el = f"{cl}-{k:02d}"
            lvl = rng.uniform(-3, 3)
            for mat, co in coef.items():
                absent = rng.random() < 0.04
                n = max(0.0, min(20.0, round(11 + lvl + rng.gauss(0, 3), 1)))
                ws.append([el, cl, mat, None if absent else n, co])
                twin.append([el, cl, mat, "" if absent else f"{n:.1f}", str(co)])
    with open(ORA / "notes.xlsx#Notes.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(twin)


if __name__ == "__main__":
    import openpyxl
    OUT.mkdir(parents=True, exist_ok=True)
    ORA.mkdir(parents=True, exist_ok=True)
    commandes(random.Random(20261201))
    capteurs(random.Random(20261202))
    for fn, name, seed in [(budget, "budget.xlsx", 20261203), (notes, "notes.xlsx", 20261204)]:
        wb = openpyxl.Workbook()
        fn(random.Random(seed), wb)
        for ws in wb.worksheets:                     # dates de création figées : octets reproductibles
            pass
        wb.properties.created = wb.properties.modified = __import__("datetime").datetime(2026, 11, 26)
        wb.save(OUT / name)
    print("ok")
