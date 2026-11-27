# Analyse du dépôt demo-stock

## Fichiers suivis

- `.gitignore`
- `DEMANDE.md`
- `stock/__init__.py`
- `stock/cli.py`
- `stock/depot.py`
- `tests/__init__.py`
- `tests/test_stock.py`

## Dernier commit

- **Empreinte courte** : `9e9af48`
- **Message** : état initial (tâche c2 de la suite longue)

## Méthodes de la classe `Depot`

La classe `Depot` (définie dans `stock/depot.py`) expose les méthodes suivantes :

| Méthode | Description |
|---|---|
| `__init__` | Initialise un dictionnaire `quantites` vide. |
| `ajouter(ref, qte)` | Ajoute `qte` unités à l'article identifié par `ref`. |
| `retirer(ref, qte)` | Retire `qte` unités de l'article `ref`. |
| `quantite(ref)` | Retourne la quantité actuelle de l'article `ref`. |
| `enregistrer(chemin)` | Sérialise le stock en JSON dans le fichier indiqué. |
| `charger(chemin)` | (classmethod) Restaure un `Depot` depuis un fichier JSON. |
