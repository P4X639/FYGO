# Synthèse des tests automatisés

| Contrôle | Résultat |
|---|---|
| Version en service (dépôt d'origine, `release-check` du 01/12) | 11/11 ; 1 313 tests, 0 échec, 0 ignoré |
| Historique d'origine, avec README et documents de publication (clone) | 1 313 tests : 1 308 réussis, 5 ignorés |
| **Copie publique** (version candidate du 02/12/2026) | 1 313 tests dans 96 modules : 1 308 réussis, 5 ignorés, 0 échec, 0 erreur |

- **Version candidate :** elle a le même code et les mêmes tests que cette copie. Ensuite, seuls les documents de publication et les
  références Gitleaks, qui dépendent des SHA, ont changé.
- **Tests ignorés :** ils ont besoin de bubblewrap, qui ne peut pas tourner dans l'environnement d'essai. **Ils réussissent dans un environnement adapté** (28 tests sur 28 dans leurs deux modules).
- **Méthode :** un module à la fois, avec un délai maximum et l'arrêt des processus enfants en cas de dépassement.
- **Écarts avec l'original :** certains fichiers de test sont anonymisés. Deux classeurs fictifs nécessaires à trois tests sont conservés.
- **Limites :** beaucoup de tests remplacent les modèles et services par des simulations. Leur réussite **ne prouve pas la qualité
  des réponses** : celle-ci est mesurée à part ([Bêta 1](../BETA1-RAPPORT.md)) et n'atteint pas encore l'objectif.

Pour lancer les tests depuis la racine du dépôt (certains dépendent de l'environnement) :

```bash
python3 -m unittest discover -s tests -t .
```
