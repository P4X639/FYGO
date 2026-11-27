# Rapport de mise en œuvre

## Résumé
- La fonction `mediane(xs)` a été implémentée.
- Les tests unitaires couvrent les cas impairs, pairs et liste vide.
- Tous les tests passent.

## Méthode
- Le fichier `mediane.py` contient la fonction.
- Le fichier `test_median.py` utilise `unittest` pour les assertions.
- Aucun test n’a échoué.

## Résultats
| Cas | Valeur attendue | Valeur obtenue |
|-----|-----------------|----------------|
| [3,1,2] | 2 | 2 |
| [4,1,3,2] | 2.5 | 2.5 |
| [] | ValueError | ValueError |

## Limites
- La fonction ne gère pas les éléments non numériques.
- La complexité est O(n log n) due au tri.

## Recommandations
- Ajouter des tests pour des listes contenant des flottants.
- Documenter la complexité dans la docstring.
