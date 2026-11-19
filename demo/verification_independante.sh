#!/usr/bin/env bash
# Vérification INDÉPENDANTE de quelques chiffres produits par `fygo data` : awk et SQLite (module sqlite3), sans importer fygo.
# Usage : bash demo/verification_independante.sh (depuis la racine du clone). Sortie : demo/verification_independante.txt
set -euo pipefail
export LC_ALL=C          # sinon awk lit « 100.5 » comme 100 en locale française
cd "$(dirname "$0")"
E=entrees
echo "== awk =="
echo "llamacpp-ops-CPU.csv : enregistrements = $(awk 'NR>1' $E/llamacpp-ops-CPU.csv | wc -l)"
echo "llamacpp-ops-CPU.csv : supported par valeur (champ 5, guillemets retirés) :"
awk -F'","' 'NR>1 {c[$5]++} END {for (k in c) print "  " k " " c[k]}' $E/llamacpp-ops-CPU.csv | sort
echo "llamacpp-ops-CPU.csv : non supportés par op_name :"
awk -F'","' 'NR>1 && $5=="0" {c[$2]++} END {for (k in c) print "  " k "," c[k]}' $E/llamacpp-ops-CPU.csv | sort
echo "ubuntu.csv : lignes courtes (moins de 9 champs) = $(awk -F, 'NR>1 && NF<9' $E/ubuntu.csv | wc -l)"
echo "ubuntu.csv : eol-server renseigné = $(awk -F, 'NR>1 && $7!=""' $E/ubuntu.csv | wc -l)"
echo "== SQLite =="
python3 -I - <<'PY'
import csv, math, sqlite3
db = sqlite3.connect(":memory:")
def load(name, path):
    rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
    head, width = rows[0], len(rows[0])
    db.execute(f"CREATE TABLE {name} (" + ",".join(f'"{h}"' for h in head) + ")")
    db.executemany(f"INSERT INTO {name} VALUES (" + ",".join("?" * width) + ")",
                   [(r + [""] * width)[:width] for r in rows[1:]])
load("ops", "entrees/llamacpp-ops-CPU.csv")
load("ubu", "entrees/ubuntu.csv")
n, s, ss = db.execute("SELECT COUNT(*), SUM(CAST(supported AS INTEGER)), SUM(CAST(supported AS INTEGER)*CAST(supported AS INTEGER)) FROM ops").fetchone()
mean = s / n
print(f"ops : n={n} somme(supported)={s} moyenne={mean!r} ecart_type(n-1)={math.sqrt((ss - n * mean * mean) / (n - 1))!r}")
print("ops : 3 premières op_name (ordre alphabétique) — compte, somme(supported), moyenne(supported) :")
for r in db.execute("SELECT op_name, COUNT(*), SUM(CAST(supported AS INTEGER)), AVG(CAST(supported AS INTEGER)) FROM ops GROUP BY op_name ORDER BY op_name LIMIT 3"):
    print("  ", r)
print("ops : nombre de groupes op_name =", db.execute("SELECT COUNT(DISTINCT op_name) FROM ops").fetchone()[0])
print("ubu : min(created), max(release), max(eol-legacy) =", db.execute(
    "SELECT MIN(created), MAX(release), (SELECT MAX(\"eol-legacy\") FROM ubu WHERE \"eol-legacy\" != '') FROM ubu").fetchone())
print("ubu : LTS encore maintenues au 2026-11-19 =", [r[0] for r in db.execute(
    "SELECT version FROM ubu WHERE version LIKE '%LTS%' AND eol >= '2026-11-19' ORDER BY version")])
PY
if [ -f entrees/genere-200k.csv ]; then
  echo "== awk, jeu généré genere-200k.csv (graine 42) : groupe, moyenne(valeur), compte =="
  awk -F, 'NR>1{c[$2]++; s[$2]+=$3} END{for(k in c) printf "  %s %.3f %d\n",k,s[k]/c[k],c[k]}' entrees/genere-200k.csv | sort
fi
