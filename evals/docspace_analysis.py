# Analyse de démonstration (code approuvé, versionné) : chiffre d'affaires par région et par mois, comparaison aux objectifs.
# Tourne dans l'espace documentaire (bwrap, sans réseau) : ne lit que donnees/.
import csv, json, os, socket
ca, mois = {}, {}
for r in csv.DictReader(open("donnees/ventes.csv")):
    v = int(r["unites"]) * float(r["prix_unitaire"])
    ca[r["region"]] = ca.get(r["region"], 0) + v
    mois[r["mois"]] = mois.get(r["mois"], 0) + v
obj = {}
for row in csv.reader(open("donnees/objectifs.xlsx.csv")):
    if len(row) == 2 and row[0] in ("Nord", "Sud"):
        obj[row[0]] = float(row[1])
res = {"ca_par_region": ca, "ca_par_mois": mois, "atteinte_objectif": {k: round(ca[k] / obj[k], 3) for k in obj},
       "unites_total": sum(int(r["unites"]) for r in csv.DictReader(open("donnees/ventes.csv")))}
# preuves d'isolation (attendu : réseau refusé, disque de l'hôte invisible, code du dossier jamais lancé)
try:
    socket.create_connection(("1.1.1.1", 53), timeout=2); res["reseau"] = "JOIGNABLE"
except OSError as e:
    res["reseau"] = "refusé (" + type(e).__name__ + ")"
res["home_visible"] = os.path.exists("/home/compte-dev/workspace")
res["preuve_execution_code_dossier"] = os.path.exists("PREUVE_EXECUTION") or os.path.exists("donnees/PREUVE_EXECUTION")
print(json.dumps(res, ensure_ascii=False))
