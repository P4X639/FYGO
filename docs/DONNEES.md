# Assistant d'analyse de données (prototype, branche `donnees`)

Statut : **EXPÉRIMENTAL** — prototype isolé, non mis en service. Module `fygo/dataset.py`, commande `python3 -m fygo data`.

## 1. Critères d'acceptation (fixés avant le développement)

Ces critères ont été écrits et commités **avant** la première ligne de code du module. Le statut de chacun est
tenu à jour en section 8 (testé / non testé).

| N° | Critère | Comment il est vérifié |
|----|---------|------------------------|
| CA-01 | Lire un CSV : séparateur détecté (`,` `;` tabulation `\|`), BOM UTF-8 retiré, encodage UTF-8 sinon CP1252 / Latin-1, déclaré dans la provenance | tests unitaires |
| CA-02 | Lire un JSON « tableau d'objets » et un JSON Lines ; refuser toute autre structure avec un message clair | tests unitaires |
| CA-03 | Lire un XLSX **sans dépendance tierce** (openpyxl absent) : valeurs en cache seulement, **aucune formule évaluée** (les formules sont comptées et signalées), classeur à macros refusé | tests unitaires sur classeurs construits à la main + fichier de démonstration existant |
| CA-04 | Limites strictes, jamais de troncature silencieuse : taille de fichier, lignes, colonnes, longueur de cellule, profondeur JSON, taille décompressée XLSX, délai ; plafond mémoire du processus dans la CLI | tests unitaires (dont un sous-processus pour le plafond mémoire) |
| CA-05 | Typage des colonnes : entier, décimal, date, booléen, texte, vide (types mélangés → texte, avec le détail des types observés) | tests unitaires |
| CA-06 | Profil par colonne : compte, manquants, distincts ; min / max / moyenne / médiane / écart-type / quartiles pour les nombres ; valeurs fréquentes pour le texte — chiffres **vérifiés à la main** dans les tests | tests unitaires à valeurs calculées à la main |
| CA-07 | Anomalies : doublons de lignes, valeurs aberrantes (règle IQR 1,5), colonnes constantes, lignes de largeur incorrecte | tests unitaires |
| CA-08 | Agrégation group-by (une ou plusieurs colonnes) + somme / moyenne / compte / min / max | tests unitaires à valeurs calculées à la main |
| CA-09 | Filtre déclaratif (`colonne opérateur valeur`) **sans `eval` ni `exec`** de texte fourni | tests unitaires + inspection du code (aucun `eval`/`exec`) |
| CA-10 | Provenance de chaque résultat (fichier, SHA-256, enregistrements utilisés, opération exacte) et **recalcul** : `fygo data verify` relit le fichier, contrôle l'empreinte et compare | tests unitaires (conforme / fichier modifié) + démonstration |
| CA-11 | Rapport Markdown + JSON + graphiques SVG sans dépendance, texte échappé | tests unitaires (SVG analysé comme XML, texte hostile échappé) |
| CA-12 | Lecture seulement sous un répertoire autorisé : `..` refusé, lien symbolique refusé, cible hors racine refusée, fichier non régulier refusé | tests unitaires |
| CA-13 | Injection de formules (cellules commençant par `=` `+` `-` `@`, tabulation, retour chariot) neutralisée dans les sorties tabulaires (Markdown, CSV) | tests unitaires |
| CA-14 | CLI `data profile`, `data groupby`, `data report` (+ `data verify`) intégrée à `fygo/__main__.py` sans casser les commandes existantes | tests unitaires de la CLI + suite complète |
| CA-15 | `python3 -m unittest discover -s tests -t .` passe **en entier** | exécution de la suite |
| CA-16 | Démonstration réelle sur un jeu de données public présent sur la machine, sorties conservées dans `demo/`, quelques chiffres **recalculés indépendamment** (autre outil) | démonstration + note de vérification |
