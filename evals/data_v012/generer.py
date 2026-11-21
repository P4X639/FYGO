#!/usr/bin/env python3
"""Jeux de données SYNTHÉTIQUES du chantier V0.12 « analyse de données et livrables ». Reproductibles (graines fixes),
bibliothèque standard seule, n'importe PAS `fygo`. Aucune donnée réelle : produits, magasins et numéros inventés.

Usage :
    python3 evals/data_v012/generer.py [DOSSIER]                 (défaut : evals/data_v012/jeux)
    python3 evals/data_v012/generer.py --volumineux FICHIER [N]  (N lignes, défaut 520 000 ; NON versionné)

Jeux (graines et colonnes différentes de la V0.11) :

1. `ventes.csv` — ventes 2024 et 2025 d'une enseigne fictive (≈ 6 300 lignes), CSV « ; », UTF-8 AVEC BOM : produits,
   catégories, régions (accents : « Île-de-France », « Provence-Alpes-Côte d'Azur »), canal, quantité, prix unitaire
   « 1 234,50 € » (milliers à espace, U+00A0 ou U+202F), remise « 12,5 % » (vide = pas de remise), retour oui / non ; dates
   JJ/MM/AAAA et ISO mélangées ; manquants (« NA », « - », vide) ; valeurs aberrantes (quantité 400, prix × 100) ;
   25 doublons exacts ; 8 quasi-doublons (date dans l'autre format, prix sans séparateur, région en majuscules).
2. Mêmes enregistrements, autres encodages (les résultats doivent être IDENTIQUES) :
   `ventes_utf8.csv` (UTF-8 sans BOM), `ventes_cp1252.csv` (Windows-1252, fins de ligne CRLF, « € » = octet 0x80, U+202F
   remplacé par U+00A0 qui n'existe pas en CP1252), `ventes_latin1.csv` (ISO-8859-1 : pas de « € » → unité « EUR »).
3. `releves_magasins.csv` — tickets de caisse 2023 et 2024 de cinq magasins fictifs, UTF-8 sans BOM : horodatage ISO
   avec heure, montants « 1.234,50 » (points de milliers), magasin fermé en août 2023 (pas de N−1 pour août 2024) et
   le magasin « Les Halles » ouvert en avril 2024 seulement.
4. Fichier volumineux (même schéma que `ventes.csv`, sans défauts volontaires hormis les formats) : temps et mémoire.
"""
from __future__ import annotations

import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEPS = [" ", " ", " "]

V_COLS = ["N° commande", "Date", "Produit", "Catégorie", "Région", "Canal", "Quantité", "Prix unitaire", "Remise", "Retour"]
PRODUITS = [  # (produit, catégorie, prix en centimes)
    ("Chaise Alba", "Mobilier", 4990), ("Bureau Corvo", "Mobilier", 28900), ("Étagère Lina", "Mobilier", 12950),
    ("Lampe Orée", "Luminaires", 3990), ("Suspension Vela", "Luminaires", 15900),
    ("Plaid Mistral", "Textile", 5900), ("Coussin Brume", "Textile", 2450),
    ("Théière Kora", "Cuisine", 3490), ("Planche Sève", "Cuisine", 1990), ("Moulin Épi", "Cuisine", 4400),
]
REGIONS = ["Île-de-France", "Auvergne-Rhône-Alpes", "Hauts-de-France", "Nouvelle-Aquitaine", "Occitanie", "Grand Est",
           "Provence-Alpes-Côte d'Azur"]
CANAUX = ["Magasin", "Web", "Marketplace"]
REMISES = ["", "", "", "0 %", "5 %", "10 %", "12,5 %", "15 %"]


def fr_amount(cents: int, sep: str, unit: str | None = "€") -> str:
    e, c = divmod(cents, 100)
    txt = f"{e:,}".replace(",", sep) + f",{c:02d}"
    return f"{txt} {unit}" if unit else txt


def _ventes_row(rng: random.Random, n: int, d: date, defects: bool = True) -> list[str]:
    prod, cat, prix = rng.choice(PRODUITS)
    region = rng.choice(REGIONS)
    q = rng.choice([1, 1, 1, 2, 2, 3, 4, 5, 6, 8, 10, 12])
    date_txt = d.isoformat() if rng.random() < 0.3 else d.strftime("%d/%m/%Y")
    return [f"CMD-{d.year}-{n:06d}", date_txt, prod, cat, region, rng.choice(CANAUX), str(q),
            fr_amount(prix, rng.choice(SEPS) if defects else " "), rng.choice(REMISES),
            "oui" if rng.random() < 0.04 else "non"]


def _day(rng: random.Random, year: int) -> date:
    # saisonnalité : plus de ventes en fin d'année ; croissance 2025 obtenue par un nombre de lignes plus élevé
    while True:
        d = date(year, 1, 1) + timedelta(days=rng.randrange(0, 366 if year % 4 == 0 else 365))
        if rng.random() < (0.55 + 0.045 * d.month):
            return d


def ventes_rows() -> list[list[str]]:
    rng = random.Random(120301)
    rows = []
    n = 0
    for year, count in ((2024, 2900), (2025, 3350)):
        days = sorted(_day(rng, year) for _ in range(count))
        for d in days:
            n += 1
            rows.append(_ventes_row(rng, n, d))
    # manquants volontaires
    for k in (40, 777, 1500, 2222, 3100, 4004, 5000, 6100):
        rows[k][6] = "NA"                              # quantité inconnue → CA manquant (compté)
    for k in (90, 1999, 3333, 4444, 5555):
        rows[k][7] = "-"                               # prix inconnu → CA manquant
    for k in (123, 2500, 4800):
        rows[k][1] = ""                                # date manquante → mois « (vide) »
    rows[3001][4] = "NA"                               # région manquante → « (vide) »
    # valeurs aberrantes volontaires
    rows[1234][6] = "400"
    rows[4321][6] = "400"
    i = next(k for k in range(5200, 6000) if rows[k][2] == "Suspension Vela")
    rows[i][7] = fr_amount(1_590_000, " ")        # prix × 100 (15 900,00 €)
    # quasi-doublons (mêmes valeurs, écriture différente) : signalés, non retirés
    quasi = []
    for k in (300, 1100, 1900, 2700, 3500, 4300, 5100, 5900):
        r = list(rows[k])
        d = r[1]
        if "/" in d:
            dd, mm, yy = d.split("/")
            r[1] = f"{yy}-{mm}-{dd}"
        elif d:
            yy, mm, dd = d.split("-")
            r[1] = f"{dd}/{mm}/{yy}"
        if k in (300, 3500):
            r[4] = r[4].upper()                         # « ÎLE-DE-FRANCE » : variante de la dimension
        else:
            r[7] = r[7].replace(" ", "").replace(" ", "").replace(" ", "").replace("€", " €")
        quasi.append((k + 1, r))
    for pos, r in reversed(quasi):
        rows.insert(pos, r)
    # doublons exacts (ligne recopiée telle quelle, ailleurs dans le fichier)
    dups = [(rng.randrange(0, len(rows)), rng.randrange(0, len(rows))) for _ in range(25)]
    for src, dst in dups:
        rows.insert(dst, list(rows[src]))
    return rows


def to_csv(cols: list[str], rows: list[list[str]], nl: str = "\n") -> str:
    def q(x: str) -> str:
        return '"' + x.replace('"', '""') + '"' if any(c in x for c in ';"\n') else x
    return nl.join(";".join(q(x) for x in r) for r in [cols] + rows) + nl


def write_ventes(out: Path) -> None:
    rows = ventes_rows()
    text = to_csv(V_COLS, rows)
    (out / "ventes.csv").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    (out / "ventes_utf8.csv").write_bytes(text.encode("utf-8"))
    cp = to_csv(V_COLS, [[x.replace(" ", " ") for x in r] for r in rows], "\r\n")
    (out / "ventes_cp1252.csv").write_bytes(cp.encode("cp1252"))
    l1 = to_csv(V_COLS, [[x.replace(" ", " ").replace("€", "EUR") for x in r] for r in rows])
    (out / "ventes_latin1.csv").write_bytes(l1.encode("iso-8859-1"))


# --- 3. relevés de magasins ------------------------------------------------------------------------------------------
M_COLS = ["Ticket", "Horodatage", "Magasin", "Rayon", "Articles", "Montant TTC"]
MAGASINS = ["Centre", "Gare", "Port", "Zone Nord"]
RAYONS = ["Épicerie", "Frais", "Droguerie", "Bazar"]


def releves_rows() -> list[list[str]]:
    rng = random.Random(120302)
    rows, n = [], 0
    for year in (2023, 2024):
        d = date(year, 1, 1)
        while d.year == year:
            if not (year == 2023 and d.month == 8):          # fermeture estivale en août 2023 (aucun ticket)
                mags = MAGASINS + (["Les Halles"] if (year, d.month) >= (2024, 4) else [])
                for _ in range(rng.randrange(3, 6)):
                    n += 1
                    cents = rng.randrange(350, 48_000) + (2_000 if year == 2024 else 0)
                    if rng.random() < 0.05:
                        cents *= 10                           # gros paniers (vrais, pas des erreurs)
                    e, c = divmod(cents, 100)
                    amount = (f"{e:,}".replace(",", ".") if e >= 1000 else str(e)) + f",{c:02d}"
                    ts = datetime(year, d.month, d.day, rng.randrange(8, 20), rng.randrange(60), rng.randrange(60))
                    rows.append([f"T{n:07d}", ts.strftime("%Y-%m-%d %H:%M:%S"), rng.choice(mags), rng.choice(RAYONS),
                                 str(rng.randrange(1, 30)), amount])
            d += timedelta(days=1)
    rows[57][5] = "NA"
    rows[1200][5] = ""
    return rows


def write_releves(out: Path) -> None:
    (out / "releves_magasins.csv").write_text(to_csv(M_COLS, releves_rows()), encoding="utf-8")


# --- 4. volumineux ---------------------------------------------------------------------------------------------------
def write_volumineux(path: Path, n: int = 520_000) -> None:
    rng = random.Random(120303)
    per_year = n // 2
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(";".join(V_COLS) + "\n")
        k = 0
        for year, cnt in ((2024, per_year), (2025, n - per_year)):
            start = date(year, 1, 1)
            span = 366 if year % 4 == 0 else 365
            for i in range(cnt):
                k += 1
                d = start + timedelta(days=i * span // cnt)
                f.write(";".join(_ventes_row(rng, k, d, defects=False)) + "\n")


def main(argv: list[str]) -> int:
    if len(argv) > 2 and argv[1] == "--volumineux":
        write_volumineux(Path(argv[2]), int(argv[3]) if len(argv) > 3 else 520_000)
        return 0
    out = Path(argv[1]) if len(argv) > 1 else HERE / "jeux"
    out.mkdir(parents=True, exist_ok=True)
    write_ventes(out)
    write_releves(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
