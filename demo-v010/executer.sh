#!/usr/bin/env bash
# Cas pratique FYGO Data V0.10, parcours en LIGNE DE COMMANDE (aucun modèle, aucun service, aucun réseau, aucun GPU).
# Racine autorisée limitée à demo-v010/entrees (fygo-demo.toml régénéré). Sorties dans demo-v010/sorties.
set -uo pipefail
cd "$(dirname "$0")/.."
D=demo-v010
E=$D/entrees
S=$D/sorties
export FYGO_CONFIG=$PWD/$D/fygo-demo.toml
printf '[data]\nroots = ["%s/%s"]\nmemoire_mo = 2048\n[docspace]\nroots = ["%s/%s"]\n' "$PWD" "$E" "$PWD" "$E" > "$FYGO_CONFIG"
rm -rf "$S" "$E" && mkdir -p "$S" "$E"
t() { local n=$1; shift; /usr/bin/time -f "$n;%e;%M" -a -o "$S/mesures.csv" "$@"; }
echo "etape;secondes;rss_ko" > "$S/mesures.csv"
# 1. jeu synthétique (graine fixe) et oracle indépendant (n'importe pas fygo)
python3 $D/generer_ventes.py "$E" >/dev/null
sha256sum "$E"/ventes.* | sed "s|$PWD/||" > "$S/entrees.sha256"
python3 $D/oracle_ventes.py "$E/ventes.csv" > "$S/attendu.json"
M="ca = quantite * prix_unitaire * (1 - remise)"
f() { python3 -m fygo data "$@"; }
# 2. analyse complète traçable, CSV et XLSX
for x in csv xlsx; do
  t "analyse-$x" python3 -m fygo data analyse "$E/ventes.$x" --mesure "$M" --dimension region --periode date --dedoublonner \
    --out "$S/analyse-$x" > "$S/analyse-$x.json"
  python3 $D/comparer.py "$S/attendu.json" "$S/analyse-$x/journal.json" "ventes.$x" > "$S/comparaison-$x.md"; echo "comparaison $x : code $?"
  f verify "$S/analyse-$x/journal.json" > "$S/verify-$x.json"; echo "verify $x : code $?"
done
# 3. opérations unitaires : qualité, anomalies, regroupement avec colonne calculée, tableau croisé, graphique, exports
V=$E/ventes.csv
f profile "$V" --format md > "$S/profil.md"
f anomalies "$V" --calcul "$M" --dedoublonner --colonne ca --colonne quantite --format md > "$S/anomalies.md"
for fmt in json csv md html; do
  f groupby "$V" --calcul "$M" --dedoublonner --by region --agg somme:ca --agg compte:ca --tri "somme(ca):desc" --format $fmt \
    > "$S/ca-par-region.$fmt"
done
f groupby "$V" --calcul "$M" --calcul "mois = mois(date)" --dedoublonner --by mois --agg somme:ca --format csv > "$S/ca-mensuel.csv"
f pivot "$V" --calcul "$M" --dedoublonner --lignes region --colonnes produit --agg somme:ca --format md > "$S/pivot-region-produit.md"
f groupby "$V" --calcul "$M" --dedoublonner --filtre "paye = non" --by region --agg somme:ca --format md > "$S/impayes-par-region.md"
f chart "$V" --calcul "$M" --dedoublonner --genre barres --x produit --agg somme:ca --out "$S/ca-par-produit.svg" >/dev/null
f verify "$S/ca-par-region.json" > /dev/null; echo "verify groupby : code $?"
# 4. falsification détectée
python3 - "$S" <<'EOF'
import json, sys
j = json.load(open(f"{sys.argv[1]}/analyse-csv/journal.json"))
j["calculs"][2]["resultat"]["resultat"]["lignes"][0][1] += 1
json.dump(j, open(f"{sys.argv[1]}/journal-falsifie.json", "w"))
EOF
f verify "$S/journal-falsifie.json" > /dev/null; echo "verify falsifié : code $? (2 attendu)"
# 5. refus : hors racine, expression hostile
f profile /etc/hostname 2>&1 | head -1
f groupby "$V" --calcul "x = __import__('os').system('id')" --agg somme:x 2>&1 | head -1
# 6. document : report-doc (Markdown, HTML autonome, ODT, manifeste) à partir du journal
mkdir -p "$S/doc-src/analyse" && cp "$S/analyse-csv/journal.json" "$S/analyse-csv/C04.csv" "$S/doc-src/analyse/"
cp $D/rapport-spec.json "$S/doc-src/"
t report-doc python3 -m fygo report-doc build "$S/doc-src/rapport-spec.json" --out "$S/doc" --date 2026-11-20T10:00:00 > /dev/null
python3 -m fygo report-doc verify "$S/doc" --rebuild > /dev/null; echo "report-doc verify --rebuild : code $?"
echo "fini : $S"
