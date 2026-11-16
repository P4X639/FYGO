# correctif.py — appliquer et inverser un diff au format unifié

Écrire `correctif.py` (bibliothèque standard, **sans** utiliser `difflib` ni de commande externe) :

    appliquer(lignes: list[str], diff: str) -> list[str]
    inverser(diff: str) -> str
    class CorrectifError(Exception)

`lignes` : le texte d'origine, une chaîne par ligne, sans fin de ligne.
`diff` : un diff unifié tel que le produit
`"\n".join(difflib.unified_diff(a, b, "a", "b", lineterm="", n=contexte))` — c'est-à-dire :

- deux lignes d'en-tête `--- a` et `+++ b` (à ignorer ; elles peuvent manquer) ;
- des blocs introduits par `@@ -d,n +D,N @@` : `d` = première ligne concernée dans l'origine
  (numérotée à partir de 1), `n` = nombre de lignes de l'origine dans le bloc ; idem `D,N` pour
  le résultat. `,n` est omis quand il vaut 1. Quand `n` vaut 0, `d` désigne la ligne *après
  laquelle* insérer (0 = tout début) ;
- dans un bloc, chaque ligne commence par une espace (contexte), `-` (retirée) ou `+` (ajoutée).
  Une ligne de contexte vide peut apparaître comme une ligne totalement vide.

`appliquer` retourne le texte modifié sans altérer `lignes`. Elle lève `CorrectifError` si une
ligne de contexte ou une ligne retirée ne correspond pas exactement au texte à l'endroit indiqué,
si un en-tête de bloc est mal formé, ou si le nombre de lignes d'un bloc contredit son en-tête.
Un diff vide retourne une copie du texte.

`inverser(diff)` retourne le diff inverse : `appliquer(b, inverser(d)) == a` quand
`appliquer(a, d) == b`.
