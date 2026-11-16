import csv, os, tempfile
from requete import executer, RequeteError

def conv(v):
    if v == "": return None
    for f in (int, float):
        try: return f(v)
        except ValueError: pass
    return v
def table(n):
    return [{k: conv(v) for k, v in r.items()} for r in csv.DictReader(open(n + ".csv", newline=""))]
CL, CO = table("clients"), table("commandes")
def eq(sql, want):
    got = executer(sql)
    assert got == want, f"{sql}\n obtenu  {got[:4]}\n attendu {want[:4]}"

eq("SELECT * FROM clients", CL)
eq("select nom, ville from clients where ville = 'Le Mans'", [{"nom": r["nom"], "ville": r["ville"]} for r in CL if r["ville"] == "Le Mans"])
eq("SELECT id FROM clients WHERE age >= 40 AND ville != 'Paris'", [{"id": r["id"]} for r in CL if r["age"] is not None and r["age"] >= 40 and r["ville"] != "Paris"])
eq("SELECT id FROM clients WHERE age != 30", [{"id": r["id"]} for r in CL if r["age"] is not None and r["age"] != 30])
eq("SELECT id FROM commandes WHERE statut = 'en attente' AND montant < 100.5", [{"id": r["id"]} for r in CO if r["statut"] == "en attente" and r["montant"] is not None and r["montant"] < 100.5])
eq("SELECT id FROM commandes WHERE produit = 3", [])
eq("SELECT id FROM commandes WHERE produit != 3", [{"id": r["id"]} for r in CO])
m = [r["montant"] for r in CO if r["montant"] is not None]
s = sum(m); s = round(s, 2) if isinstance(s, float) else s
eq("SELECT COUNT(*), COUNT(montant), SUM(montant), AVG(montant), MIN(montant), MAX(montant) AS plus_haut FROM commandes",
   [{"count": len(CO), "count_montant": len(m), "sum_montant": s, "avg_montant": round(sum(m) / len(m), 2), "min_montant": min(m), "plus_haut": max(m)}])
eq("SELECT COUNT(*) AS n, SUM(montant), AVG(montant), MAX(montant) FROM commandes WHERE id > 1000", [{"n": 0, "sum_montant": 0, "avg_montant": None, "max_montant": None}])
ints = [r["client_id"] for r in CO]
got = executer("SELECT SUM(client_id) FROM commandes")
assert got == [{"sum_client_id": sum(ints)}] and type(got[0]["sum_client_id"]) is int
groups = {}
for r in CO: groups.setdefault(r["produit"], []).append(r)
def tot(rs):
    v = [r["montant"] for r in rs if r["montant"] is not None]; t = sum(v)
    return round(t, 2) if isinstance(t, float) else t
want = [{"produit": p, "n": len(rs), "total": tot(rs)} for p, rs in groups.items()]
eq("SELECT produit, COUNT(*) AS n, SUM(montant) AS total FROM commandes GROUP BY produit", want)
eq("SELECT produit, COUNT(*) AS n, SUM(montant) AS total FROM commandes GROUP BY produit ORDER BY total DESC LIMIT 2", sorted(want, key=lambda r: -r["total"])[:2])
ages = {}
for r in CL: ages.setdefault(r["ville"], []).append(r["age"])
def avg(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 2) if v else None
eq("SELECT ville, AVG(age) FROM clients GROUP BY ville", [{"ville": v, "avg_age": avg(a)} for v, a in ages.items()])
g = {}
for r in CL: g.setdefault(r["age"], []).append(r)
assert None in g, "le jeu d'exemple doit contenir un âge vide"
eq("SELECT age, COUNT(*) FROM clients GROUP BY age", [{"age": a, "count": len(rs)} for a, rs in g.items()])
some = sorted([r for r in CL if r["age"] is not None], key=lambda r: r["age"]); none = [r for r in CL if r["age"] is None]
eq("SELECT nom FROM clients ORDER BY age", [{"nom": r["nom"]} for r in some + none])
some_d = sorted([r for r in CL if r["age"] is not None], key=lambda r: -r["age"])
eq("SELECT nom, age FROM clients ORDER BY age DESC LIMIT 5", [{"nom": r["nom"], "age": r["age"]} for r in (some_d + none)[:5]])
eq("SELECT nom AS n FROM clients ORDER BY n DESC LIMIT 1", [{"n": max(r["nom"] for r in CL)}])
eq("SELECT id FROM commandes ORDER BY statut ASC LIMIT 0", [])
with tempfile.TemporaryDirectory() as t:
    open(os.path.join(t, "x.csv"), "w").write("a,b\n1,u\n2.5,\n")
    assert executer("SELECT * FROM x", t) == [{"a": 1, "b": "u"}, {"a": 2.5, "b": None}]
for bad in ("SELECT * FROM absente", "SELECT inconnue FROM clients", "SELECT * FROM clients WHERE zzz = 1", "SELECT nom clients",
            "SELECT MEDIAN(age) FROM clients", "SELECT * FROM clients LIMIT deux", "SELECT COUNT(*) FROM clients GROUP BY zzz", "SELECT * FROM clients ORDER BY zzz"):
    try:
        executer(bad)
    except RequeteError:
        pass
    except Exception as e:
        raise AssertionError(f"{bad!r} lève {type(e).__name__} au lieu de RequeteError")
    else:
        raise AssertionError(f"{bad!r} aurait dû lever RequeteError")
