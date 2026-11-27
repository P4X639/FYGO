#!/usr/bin/env python3
"""V0.24 chantier C — fichiers FICTIFS et déterministes (graines fixes) du TROISIÈME jeu gelé outils_v024b. Aucune donnée réelle.
- tickets.csv : point-virgule, décimales à virgule, dates JJ/MM/AAAA, satisfaction parfois vide, 2 doublons exacts ;
- trajets.csv : virgule, décimales à point, date-heure ISO, retards manquants « NA » ;
- rh.xlsx : feuilles « Salariés » (première) et « Formations » ; jumeaux CSV pour l'oracle dans oracle/.
Lancer avec ~/upstream/venv-tools/bin/python (openpyxl)."""
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

H = Path(__file__).resolve().parent
OUT, ORA = H / "jeux", H / "oracle"


def tickets(rng):
    eq = {"Réseau": 3.5, "Logiciel": 5.0, "Matériel": 8.0, "Accès": 1.5}
    lines = ["Ticket;Ouverture;Équipe;Priorité;Canal;Durée;Satisfaction;Résolu"]
    rows = []
    for i in range(1, 901):
        d = date(2025, 1, 1) + timedelta(days=rng.randrange(0, 365))
        e = rng.choice(list(eq))
        pr = rng.choices(["haute", "normale", "basse"], [20, 55, 25])[0]
        ca = rng.choice(["Téléphone", "Courriel", "Portail"])
        du = max(0.2, rng.gauss(eq[e], eq[e] / 3))
        sa = "" if rng.random() < 0.08 else str(max(1, min(5, round(rng.gauss(4 if du < eq[e] else 3, 1)))))
        re_ = "non" if rng.random() < 0.15 else "oui"
        rows.append(f"TK-{i:04d};{d:%d/%m/%Y};{e};{pr};{ca};{du:.1f}".replace(".", ",") + f";{sa};{re_}")
    rows += [rows[77], rows[640]]
    (OUT / "tickets.csv").write_text("\n".join(lines + rows) + "\n", encoding="utf-8")


def trajets(rng):
    lignes = {"L1": 12.0, "L2": 18.5, "L3": 7.2, "L4": 25.0}
    head = ["Trajet", "Départ", "Ligne", "Conducteur", "Distance", "Passagers", "Retard", "Météo"]
    rows = []
    for i in range(1, 701):
        t = datetime(2025, 1, 1, 5, 0) + timedelta(minutes=rng.randrange(0, 365 * 24 * 60))
        li = rng.choice(list(lignes))
        me = rng.choices(["sec", "pluie", "neige"], [70, 24, 6])[0]
        dist = round(lignes[li] * rng.uniform(0.9, 1.1), 1)
        pas = rng.randint(3, 60)
        ret = max(0, int(rng.gauss({"sec": 2, "pluie": 5, "neige": 11}[me], 3)))
        rows.append([f"TR-{i:04d}", t.strftime("%Y-%m-%d %H:%M:%S"), li, f"C-{rng.randint(1, 14):02d}", f"{dist:.1f}", str(pas),
                     "NA" if rng.random() < 0.05 else str(ret), me])
    with open(OUT / "trajets.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([head] + rows)


def rh(rng, wb):
    ws = wb.active
    ws.title = "Salariés"
    head = ["Matricule", "Service", "Contrat", "Ancienneté", "Salaire", "Télétravail"]
    ws.append(head)
    tw = [head]
    base = {"Production": 2300, "Ventes": 2700, "Support": 2500, "Finance": 3200}
    for i in range(1, 151):
        s = rng.choice(list(base))
        c = rng.choices(["CDI", "CDD"], [80, 20])[0]
        an = rng.randint(0, 25) if c == "CDI" else rng.randint(0, 2)
        sal = round(base[s] + an * 45 + rng.uniform(-200, 400), 2)
        tt = None if rng.random() < 0.06 else rng.randint(0, 3)
        ws.append([f"M-{i:03d}", s, c, an, sal, tt])
        tw.append([f"M-{i:03d}", s, c, str(an), f"{sal:.2f}", "" if tt is None else str(tt)])
    with open(ORA / "rh.xlsx#Salariés.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(tw)
    f = wb.create_sheet("Formations")
    h2 = ["Formation", "Durée", "Coût", "Places"]
    f.append(h2)
    tw2 = [h2]
    for n, du, co, pl in [("Sécurité", 7, 450.0, 12), ("Tableur", 14, 780.0, 10), ("Management", 21, 1650.0, 8),
                          ("Anglais", 30, 1200.0, 15), ("Secourisme", 7, 300.0, 12), ("Qualité", 14, 950.0, 9),
                          ("Négociation", 10, 870.0, 6), ("Cybersécurité", 12, 1100.0, 10)]:
        f.append([n, du, co, pl])
        tw2.append([n, str(du), f"{co:.2f}", str(pl)])
    with open(ORA / "rh.xlsx#Formations.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(tw2)


if __name__ == "__main__":
    import openpyxl
    tickets(random.Random(20261130))
    trajets(random.Random(20261131))
    wb = openpyxl.Workbook()
    rh(random.Random(20261132), wb)
    wb.properties.created = wb.properties.modified = datetime(2026, 11, 27)
    wb.save(OUT / "rh.xlsx")
    print("ok")
