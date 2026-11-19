#!/usr/bin/env bash
# Démonstration reproductible de fygo data V0.9 et de fygo report-doc (depuis n'importe où). Aucun réseau, aucun GPU,
# aucun service : CLI seule. Racine autorisée limitée à demo-v09/entrees (fygo-demo.toml régénéré).
set -uo pipefail
cd "$(dirname "$0")/.."
D=demo-v09
E=$D/entrees
S=$D/sorties
export FYGO_CONFIG=$PWD/$D/fygo-demo.toml
printf '[data]\nroots = ["%s/%s"]\nmemoire_mo = 2048\n[docspace]\nroots = ["%s/%s"]\n' "$PWD" "$E" "$PWD" "$E" > "$FYGO_CONFIG"
rm -rf "$S" && mkdir -p "$S" "$E"
# 1. Entrées : jeux synthétiques à réponses connues (tests/data_synth.py, sans fygo) + jeu public local (ISC)
python3 tests/data_synth.py "$E/synth"
cp /usr/share/distro-info/ubuntu.csv "$E/ubuntu.csv"
sha256sum "$E"/synth/* "$E/ubuntu.csv" | sed "s|$PWD/||" > "$S/entrees.sha256"
f() { python3 -m fygo data "$@"; }
V=$E/synth/ventes-cp1252.csv               # CP1252, « ; », décimales à virgule, dates JJ/MM/AAAA, NA / null / - / vides
# 2. Profil (corrigé : --format md produit du Markdown), mêmes chiffres pour les 6 formats
f profile "$V" --format md > "$S/profil-cp1252.md"
for x in ventes-utf8bom.csv ventes-cp1252.csv ventes-utf16.tsv ventes.json ventes.jsonl ventes.xlsx; do
  f profile "$E/synth/$x" > "$S/profil-${x//./-}.json"
done
f profile "$V" --manquants "" --format csv > "$S/profil-sans-marqueurs.csv"
# 3. Agrégations, tri, top-N, enregistrements, tableau croisé
f groupby "$V" --agg compte --agg somme:unites --agg moyenne:unites --agg mediane:unites --agg ecart_type:unites \
  --agg variance:unites --agg distincts:ville > "$S/global.json"
f groupby "$V" --by region --agg compte --tri "compte(*):desc" --tri region --top 2 --format md > "$S/regions-top2.md"
f groupby "$V" --by region --by produit --agg somme:prix --format csv > "$S/region-produit-prix.csv"
f rows "$V" --colonne id --colonne valeur --tri valeur:desc --top 3 > "$S/top3-valeur.json"
f pivot "$V" --lignes region --colonnes produit --agg compte > "$S/pivot-compte.json"
f pivot "$V" --lignes region --colonnes produit --agg somme:valeur --format md > "$S/pivot-valeur.md"
# 4. Graphiques SVG accessibles (+ résultat JSON vérifiable à côté)
f chart "$V" --genre histogramme --x unites --out "$S/histogramme-unites.svg" > /dev/null
f chart "$V" --genre barres --x ville --out "$S/barres-ville.svg" > /dev/null
f chart "$V" --genre courbe --x date --out "$S/courbe-compte-par-date.svg" > /dev/null
f chart "$V" --genre nuage --x unites --y prix --out "$S/nuage-unites-prix.svg" > /dev/null
f chart "$E/ubuntu.csv" --genre courbe --x release --out "$S/ubuntu-sorties.svg" > /dev/null
# 5. Rapport complet (profil + agrégation + graphiques, tous vérifiables)
f report "$E/ubuntu.csv" --out "$S/rapport-ubuntu" > /dev/null
f report "$V" --out "$S/rapport-ventes" --by region --agg somme:unites --agg mediane:unites > /dev/null
# 6. Vérification (recalcul) : tout conforme, puis falsification détectée
for r in "$S"/global.json "$S"/top3-valeur.json "$S"/pivot-compte.json "$S"/*.json "$S"/rapport-*/rapport.json; do
  [ -f "$r" ] || continue
  case "$r" in *verification*|*falsifie*) continue;; esac
  f verify "$r" > /dev/null; echo "verify $(basename "$(dirname "$r")")/$(basename "$r") → code $?"
done | sort -u > "$S/verifications.txt"
python3 -c "import json,sys; d=json.load(open('$S/global.json')); d['resultat']['lignes'][0][1]+=1; json.dump(d,open('$S/global-falsifie.json','w'),ensure_ascii=False)"
f verify "$S/global-falsifie.json" > "$S/global-falsifie.verification.json"; echo "verify global-falsifie.json → code $? (2 attendu)" >> "$S/verifications.txt"
# 7. Comparaison aux réponses connues et à SQLite (sans importer fygo)
python3 $D/comparer.py "$E/synth" "$S" > "$S/comparaison.txt"; CMP=$?
/usr/bin/time -f "%e %M" -o "$TMPDIR/t.txt" python3 -m fygo data report "$V" --out "$TMPDIR/rap-mesure" --by region --agg somme:unites > /dev/null
read T_REP RSS_REP < "$TMPDIR/t.txt"; rm -rf "$TMPDIR/rap-mesure"
{ echo "mesure,valeur,unite"
  echo "comparaison_reponses_connues_et_sqlite_code_sortie,$CMP,0 = tout concorde"
  echo "lignes_OK_dans_comparaison,$(grep -c '^OK ' "$S/comparaison.txt"),lignes"
  echo "lignes_ECART_dans_comparaison,$(grep -c '^ÉCART' "$S/comparaison.txt"),lignes"
  echo "verify_conformes,$(grep -c 'code 0' "$S/verifications.txt"),résultats"
  echo "data_report_ventes_duree,$T_REP,s"
  echo "data_report_ventes_rss_max,$RSS_REP,Ko"; } > $D/mesures.csv
# 8. Outil du chat (appel direct, sans modèle ni service) : data_query borné, racines = espace documentaire
python3 $D/outil_chat.py "$PWD/$E" > "$S/outil-chat.json"
# 9. Document produit : deux générations, même date déclarée → mêmes octets ; puis verify --rebuild
python3 -m fygo report-doc build $D/rapport-spec.json --out "$S/doc-a" --date 2026-11-20T06:00:00 > "$S/doc-a.sortie.json"
python3 -m fygo report-doc build $D/rapport-spec.json --out "$S/doc-b" --date 2026-11-20T06:00:00 > /dev/null
if diff -r "$S/doc-a" "$S/doc-b" > /dev/null; then echo "deux générations : identiques octet pour octet" ; else echo "deux générations : DIFFÉRENTES"; fi > "$S/reproductibilite.txt"
python3 -m fygo report-doc verify "$S/doc-a" --rebuild >> "$S/reproductibilite.txt"; echo "verify --rebuild → code $?" >> "$S/reproductibilite.txt"
rm -rf "$S/doc-b"
/usr/bin/time -f "report-doc build : %e s, RSS max %M Ko" -o "$S/mesures.txt" \
  python3 -m fygo report-doc build $D/rapport-spec.json --out "$TMPDIR/doc-mesure" --date 2026-11-20 > /dev/null
echo "data report (ventes, 245 lignes) : $T_REP s, RSS max $RSS_REP Ko" >> "$S/mesures.txt"
rm -rf "$TMPDIR/doc-mesure"
# 10. Refus
f profile /etc/hostname 2> "$S/refus-hors-racine.txt"; echo "hors racine → code $?" >> "$S/verifications.txt"
f profile "$E/../$E/ubuntu.csv" 2> "$S/refus-pointpoint.txt"; echo "« .. » → code $?" >> "$S/verifications.txt"
echo "démonstration terminée : $S"
