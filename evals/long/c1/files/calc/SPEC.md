# Langage calc — spécification

`calc.run(source, env=None)` exécute un programme et retourne la valeur de sa dernière
instruction. `env` (dictionnaire nom -> valeur) est lu et modifié s'il est fourni.
Toute erreur (syntaxe, variable inconnue, division par zéro, fonction inconnue, mauvais
nombre d'arguments, nom réservé, programme vide) lève `calc.CalcError`, et aucune autre exception.

## Lexique
- Nombres : entiers (`42`) et décimaux (`3.14`). Un entier donne un `int`, un décimal un `float`.
- Noms : lettres, chiffres, `_`, ne commençant pas par un chiffre.
- Opérateurs : `+ - * / **`, comparaisons `< <= > >= == !=`, `( ) , ; =`.

## Grammaire et priorités (de la plus faible à la plus forte)
1. Programme : instructions séparées par `;` (un `;` final est permis).
2. Instruction : `let nom = expression` (retourne la valeur affectée) ou expression.
   `let`, `min`, `max`, `abs` sont des noms réservés : on ne peut pas les affecter.
3. Comparaison (une seule par expression, non chaînée) : retourne l'entier `1` ou `0`.
4. `+` et `-` binaires, associatifs à gauche : `10 - 3 - 2` vaut `5`.
5. `*` et `/`, associatifs à gauche : `8 / 4 / 2` vaut `1`.
6. `-` unaire : `-2 ** 2` vaut `-4` (la puissance est plus prioritaire).
7. `**`, associatif à droite : `2 ** 3 ** 2` vaut `512` ; l'exposant peut être négatif : `2 ** -1` vaut `0.5`.
8. Atomes : nombre, variable, appel `f(a, b, …)`, parenthèses.

## Sémantique
- `/` est la division réelle ; si le résultat est entier, il est rendu en `int` : `6 / 3` vaut `2`
  (type `int`), `7 / 2` vaut `3.5`.
- Fonctions : `min` et `max` acceptent un argument ou plus ; `abs` exactement un.
