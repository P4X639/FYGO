#!/usr/bin/env bash
# Démonstration reproductible de `fygo data` (depuis n'importe où) : régénère toutes les sorties de demo/.
set -uo pipefail
cd "$(dirname "$0")/.."
D=demo
export FYGO_CONFIG=$PWD/$D/fygo-demo.toml            # [data] roots = demo/entrees (et rien d'autre)
printf '[data]\nroots = ["%s/%s/entrees"]\n' "$PWD" "$D" > "$FYGO_CONFIG"
bash $D/preparer.sh
f() { python3 -m fygo data "$@"; }
rm -rf $D/rapport-ubuntu $D/rapport-llamacpp $D/rapport-injection
f profile $D/entrees/ubuntu.csv > $D/ubuntu-profil.json
f report  $D/entrees/ubuntu.csv --out $D/rapport-ubuntu > $D/rapport-ubuntu.sortie.json
f profile $D/entrees/ubuntu.csv --filtre "version contient LTS" --filtre "eol >= 2026-11-19" > $D/ubuntu-lts-encore-maintenues.json
f profile $D/entrees/objectifs.xlsx > $D/objectifs-xlsx-profil.json
f groupby $D/entrees/llamacpp-ops-CPU.csv --by supported --agg compte > $D/llamacpp-groupby-supported.json
f groupby $D/entrees/llamacpp-ops-CPU.csv --by test_mode --by supported --agg compte --format md > $D/llamacpp-mode-supported.md
f groupby $D/entrees/llamacpp-ops-CPU.csv --by op_name --agg compte --filtre "supported = 0" --format csv > $D/llamacpp-non-supportes-par-op.csv
f report  $D/entrees/llamacpp-ops-CPU.csv --out $D/rapport-llamacpp --by op_name --agg compte --agg somme:supported --agg moyenne:supported > /dev/null
f groupby $D/entrees/ventes.csv --by region --agg somme:unites > $D/ventes-groupby.json
python3 -c "import json; d=json.load(open('$D/ventes-groupby.json')); d['resultat']['lignes'][0][1]=501; json.dump(d, open('$D/ventes-groupby-falsifie.json','w'), ensure_ascii=False, indent=1)"
f groupby $D/entrees/injection.csv --by nom --agg somme:montant --format csv > $D/injection-neutralisee.csv
f report  $D/entrees/injection.csv --out $D/rapport-injection > /dev/null
for r in $D/rapport-ubuntu/rapport.json $D/rapport-llamacpp/rapport.json $D/llamacpp-groupby-supported.json \
         $D/ubuntu-lts-encore-maintenues.json $D/ventes-groupby.json $D/ventes-groupby-falsifie.json; do
  f verify "$r" > "${r%.json}.verification.json"; echo "verify $r → code $? (0 = conforme, 2 = écart)"
done
f profile /etc/hostname 2> $D/refus-hors-racine.txt; echo "hors racine → code $?"
ln -sf /etc/hostname $D/entrees/lien.csv; f profile $D/entrees/lien.csv 2> $D/refus-lien.txt; echo "lien symbolique → code $?"; rm -f $D/entrees/lien.csv
f profile "$D/entrees/../entrees/ventes.csv" 2> $D/refus-pointpoint.txt; echo "« .. » → code $?"
python3 $D/generer-200k.py $D/entrees/genere-200k.csv
/usr/bin/time -f "mesure : %e s, RSS max %M Ko" -o $D/charge-200k.mesure python3 -m fygo data profile $D/entrees/genere-200k.csv > /dev/null
f groupby $D/entrees/genere-200k.csv --by groupe --agg moyenne:valeur --agg compte --format md > $D/charge-200k.md
bash $D/verification_independante.sh > $D/verification_independante.txt
rm -f $D/entrees/genere-200k.csv
python3 $D/comparer.py > $D/comparaison.txt
