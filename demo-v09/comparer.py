"""Compare les sorties de `fygo data` (fichiers JSON de demo-v09/sorties) aux réponses connues (reponses_connues.json,
calcul analytique) et à SQLite. N'importe PAS fygo. Usage : python3 comparer.py DOSSIER_SYNTH DOSSIER_SORTIES"""
import csv
import json
import math
import sqlite3
import sys
from pathlib import Path

synth, out = Path(sys.argv[1]), Path(sys.argv[2])
exp = json.loads((synth / "reponses_connues.json").read_text())
ok = True


def check(label, got, want, tol=0.0):
    global ok
    good = (abs(got - want) <= tol * max(1.0, abs(want))) if tol and isinstance(want, float) else got == want
    ok &= good
    print(f"{'OK ' if good else 'ÉCART'} {label} : fygo {got!r} — attendu {want!r}")


db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE v (id INT, region TEXT, produit TEXT, ville TEXT, date TEXT, unites INT, prix REAL, valeur INT)")
with open(synth / "ventes-utf8bom.csv", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.reader(f))[1:]
db.executemany("INSERT INTO v VALUES (?,?,?,?,?,?,?,?)",
               [(int(r[0]), r[1], r[2], r[3], r[4], None if r[5].strip().lower() in ("", "na", "null", "-") else int(r[5]),
                 float(r[6]), int(r[7])) for r in rows])
q = lambda s: db.execute(s).fetchall()                                     # noqa: E731

print("== Profil : 6 formats contre les réponses connues ==")
for p in sorted(out.glob("profil-ventes-*.json")):
    r = json.loads(p.read_text())
    cols = {c["nom"]: c for c in r["resultat"]["colonnes"]}
    u = cols["unites"]
    check(f"{p.name} unites somme", u["somme"], exp["unites"]["somme"])
    check(f"{p.name} unites manquants (détail)", u["manquants_detail"], exp["unites"]["detail"])
    check(f"{p.name} unites variance", u["variance"], exp["unites"]["variance"], 1e-12)
    check(f"{p.name} prix somme", cols["prix"]["somme"], exp["prix"]["somme"])
    check(f"{p.name} doublons", r["resultat"]["anomalies"]["doublons"]["lignes_en_trop"], exp["doublons"]["lignes_en_trop"])
    check(f"{p.name} aberrantes valeur", r["resultat"]["anomalies"]["aberrantes"]["valeur"]["compte"], exp["valeur"]["aberrantes"])
print("== Agrégation globale contre SQLite ==")
g = json.loads((out / "global.json").read_text())["resultat"]["lignes"][0]
(n, s, avg, ss, nu), = q("SELECT COUNT(*), SUM(unites), AVG(unites), SUM(unites*unites), COUNT(unites) FROM v")
check("compte(*)", g[0], n)
check("somme(unites)", g[1], s)
check("moyenne(unites)", g[2], avg, 1e-12)
check("mediane(unites)", g[3], exp["unites"]["mediane"])
check("variance(unites) (SQLite, Σx²)", g[5], (ss - s * s / nu) / (nu - 1), 1e-9)
check("ecart_type(unites)", g[4], math.sqrt((ss - s * s / nu) / (nu - 1)), 1e-9)
check("distincts(ville)", g[6], q("SELECT COUNT(DISTINCT ville) FROM v")[0][0])
print("== Tableau croisé et top-N ==")
pv = json.loads((out / "pivot-compte.json").read_text())["resultat"]
want = {f"{a}|{b}": c for a, b, c in q("SELECT region, produit, COUNT(*) FROM v GROUP BY region, produit")}
got = {f"{line[0]}|{p}": line[1 + k] for line in pv["lignes"] for k, p in enumerate(pv["colonnes"][1:-1])}
check("pivot region × produit (SQLite)", got, want)
check("pivot region × produit (réponses connues)", got, exp["pivot_region_produit"])
check("pivot total général", pv["total"][-1], n)
t3 = json.loads((out / "top3-valeur.json").read_text())["resultat"]["enregistrements"]
check("top 3 valeur desc (enregistrements)", t3, exp["top3_valeur_desc"])
c = json.loads((out / "courbe-compte-par-date.json").read_text())["resultat"]["points"]
check("courbe : compte par date", {d: v for d, v in c}, exp["compte_par_date"])
print("RÉSULTAT :", "tout concorde" if ok else "ÉCARTS")
sys.exit(0 if ok else 1)
