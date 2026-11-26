#!/usr/bin/env python3
"""V0.22 chantier C — génère deux fichiers de données FICTIFS, déterministes (graine fixe), pour le jeu outils_v022 :
- stocks.csv : point-virgule, décimales à virgule, dates JJ/MM/AAAA, poids « 12,5 kg », valeurs « 1 234,50 € », manquants NA ;
- interventions.csv : virgule, décimales à point, horodatages ISO, coûts parfois vides, 3 doublons exacts.
Aucune donnée réelle. Relancer ce script régénère exactement les mêmes octets (vérifié par SHA-256 dans le jeu)."""
import random
from datetime import date, datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent / "jeux"


def fr(x: float, dec: int = 2) -> str:
    s = f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")
    return s


def stocks(rng: random.Random) -> str:
    entrepots = ["Lyon", "Lille", "Nantes", "Marseille"]
    articles = {"Palette bois": ("Emballage", 22.0, 9.5), "Carton double": ("Emballage", 1.8, 2.4),
                "Film étirable": ("Emballage", 3.2, 14.0), "Vis inox": ("Quincaillerie", 0.4, 18.0),
                "Charnière acier": ("Quincaillerie", 0.9, 6.5), "Rail alu": ("Profilés", 4.5, 31.0),
                "Tube PVC": ("Profilés", 2.1, 7.8), "Cornière acier": ("Profilés", 6.0, 24.5)}
    lines = ["Date;Entrepôt;Article;Famille;Mouvement;Quantité;Poids;Valeur"]
    d0 = date(2025, 1, 1)
    rows = []
    for i in range(1400):
        d = d0 + timedelta(days=rng.randrange(0, 365))
        e = rng.choice(entrepots)
        a = rng.choice(list(articles))
        fam, kg, prix = articles[a]
        mvt = "entrée" if rng.random() < 0.55 else "sortie"
        q = rng.randint(1, 60)
        qs = "NA" if rng.random() < 0.02 else str(q)
        poids = fr(q * kg, 1) + " kg"
        valeur = fr(q * prix) + " €" if rng.random() > 0.03 else ""
        rows.append(f"{d:%d/%m/%Y};{e};{a};{fam};{mvt};{qs};{poids};{valeur}")
    rows += rows[17:19] + rows[401:402]                    # 3 doublons exacts
    rows.sort(key=lambda r: (r[6:10], r[3:5], r[0:2]))
    return "\n".join(lines + rows) + "\n"


def interventions(rng: random.Random) -> str:
    techs = ["Amina", "Bruno", "Chloé", "Dmitri", "Élise"]
    sites = ["Siège", "Usine Nord", "Dépôt Sud", "Agence Est"]
    lines = ["Ticket,Ouverture,Technicien,Site,Priorité,Durée (min),Coût,Statut"]
    t0 = datetime(2025, 3, 1, 7, 0, 0)
    rows = []
    for i in range(1, 801):
        t = t0 + timedelta(minutes=rng.randrange(0, 60 * 24 * 200))
        p = rng.choices(["P1", "P2", "P3"], [1, 3, 6])[0]
        dur = rng.randint(10, 240) if p != "P1" else rng.randint(60, 480)
        cout = "" if rng.random() < 0.04 else f"{dur * rng.choice([0.9, 1.1, 1.25]) + rng.randint(0, 40):.2f}"
        st = rng.choices(["clos", "en cours", "annulé"], [8, 1, 1])[0]
        rows.append(f"INT-{i:04d},{t:%Y-%m-%d %H:%M:%S},{rng.choice(techs)},{rng.choice(sites)},{p},{dur},{cout},{st}")
    rows += rows[100:102] + rows[555:556]                  # 3 doublons exacts
    return "\n".join(lines + rows) + "\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "stocks.csv").write_text(stocks(random.Random(20261126)), encoding="utf-8")
    (OUT / "interventions.csv").write_text(interventions(random.Random(20261127)), encoding="utf-8")
    print("ok")
