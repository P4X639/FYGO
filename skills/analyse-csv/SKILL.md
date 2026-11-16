---
name: analyse-csv
description: Analyse un fichier CSV - dimensions, types de colonnes, valeurs manquantes, statistiques descriptives, modalités fréquentes. À utiliser dès qu'une mission porte sur des données tabulaires ou un fichier CSV.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-stages: "pre"
  fygo-keywords: "csv, tableau, données tabulaires, statistiques, colonnes"
  fygo-roles: "developer analyst researcher"
---

# Analyse de CSV

Avant d'interpréter un CSV, obtiens son profil : le script `scripts/run.py` (entrée : contenu du CSV) rend un résumé en
Markdown — lignes, colonnes, type de chaque colonne, valeurs manquantes, minimum, maximum, moyenne, médiane, écart type,
modalités les plus fréquentes. Dans une mission, lis le fichier puis calcule avec `py_run` (modules `csv` et `statistics`).

Règles : ne jamais déduire une tendance d'une colonne dont plus de 20 % des valeurs manquent sans le signaler ;
donner les effectifs avec les pourcentages ; ne pas confondre moyenne et médiane quand la distribution est asymétrique.
