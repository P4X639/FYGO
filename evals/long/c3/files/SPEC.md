# requete.py — mini-moteur de requêtes sur fichiers CSV

Écrire `requete.py` (bibliothèque standard uniquement) avec :

    executer(sql: str, dossier: str = ".") -> list[dict]
    class RequeteError(Exception)

La table `t` est le fichier `<dossier>/t.csv` (première ligne = noms de colonnes).

## Forme d'une requête
    SELECT <liste> FROM <table> [WHERE <cond> {AND <cond>}] [GROUP BY <colonne>]
           [ORDER BY <colonne ou alias> [ASC|DESC]] [LIMIT <n>]

- Mots-clés et noms de fonctions insensibles à la casse ; noms de colonnes sensibles à la casse.
- `<liste>` : `*`, ou des éléments séparés par des virgules. Un élément est une colonne, ou
  `FONCTION(colonne)`, ou `COUNT(*)`, chacun éventuellement suivi de `AS alias`.
- Fonctions : `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`.
- Alias par défaut d'un agrégat : fonction en minuscules, `_`, colonne — `SUM(montant)` donne la
  clé `sum_montant` ; `COUNT(*)` donne la clé `count`.
- `<cond>` : `colonne OP valeur`, OP parmi `= != < <= > >=` ; valeur : nombre (`12`, `3.5`) ou
  chaîne entre apostrophes (`'en attente'`, espaces permis).

## Types
- Une cellule vide vaut `None` ; sinon `int` si elle s'écrit comme un entier, sinon `float` si
  elle s'écrit comme un décimal, sinon `str`.
- Une condition portant sur une cellule `None` est fausse (y compris avec `!=`). Comparer un
  nombre et une chaîne est faux aussi (sauf `!=`, qui est vrai).

## Agrégats
- Ils ignorent les `None`. `COUNT(colonne)` compte les valeurs non `None` ; `COUNT(*)` compte les lignes.
- `SUM` : arrondi à 2 décimales si un décimal intervient, entier sinon ; `0` s'il n'y a aucune valeur.
- `AVG` : arrondi à 2 décimales ; `None` s'il n'y a aucune valeur. `MIN` / `MAX` : `None` s'il n'y a aucune valeur.
- Sans `GROUP BY`, une requête avec agrégats retourne exactement une ligne.
- Avec `GROUP BY c`, une ligne par valeur distincte de `c` (les `None` forment un groupe), dans
  l'ordre de première apparition ; la liste peut contenir `c` et des agrégats.

## Ordre et limite
- `ORDER BY` trie de façon stable sur une colonne de la table ou sur une clé du résultat
  (alias compris) ; `DESC` inverse. Les `None` vont toujours à la fin, quel que soit le sens.
- `LIMIT n` garde les `n` premières lignes après tri.
- Sans agrégat, le résultat contient, dans l'ordre du fichier, les colonnes demandées (toutes pour `*`).

## Erreurs
`RequeteError` pour : table absente, colonne inconnue (dans la liste, `WHERE`, `GROUP BY`,
`ORDER BY`), requête mal formée (par exemple sans `FROM`, fonction inconnue, `LIMIT` non entier).
