# Évolution demandée : réservations

## Dépôt (`stock/depot.py`)
- `Depot.reserver(ref, qte, client) -> int` : bloque `qte` unités de `ref` pour `client` et retourne
  l'identifiant de la réservation. Les identifiants sont des entiers 1, 2, 3… jamais réutilisés,
  même après annulation et même après enregistrement puis rechargement du dépôt.
  `StockError` si `qte <= 0` ou si `qte` dépasse la quantité disponible.
- `Depot.disponible(ref) -> int` : quantité en stock moins la somme des réservations actives de `ref`.
- `Depot.annuler(id)` : supprime la réservation ; `StockError` si l'identifiant est inconnu ou déjà annulé.
- `Depot.honorer(id)` : la réservation est servie — la quantité réservée sort du stock et la
  réservation disparaît ; `StockError` si l'identifiant est inconnu.
- `Depot.reservations(client=None) -> list[dict]` : réservations actives, triées par identifiant,
  chacune `{"id": int, "ref": str, "qte": int, "client": str}` ; filtrées par client si précisé.
- `Depot.retirer` ne doit jamais entamer les unités réservées : il refuse (`StockError`) un retrait
  supérieur à la quantité disponible.

## Persistance
- `enregistrer` / `charger` conservent les réservations et le compteur d'identifiants.
- Un fichier à l'ancien format (seulement la clé `quantites`) doit toujours se charger.

## Ligne de commande (`stock/cli.py`)
- `reserver REF QTE CLIENT` : affiche l'identifiant seul sur la sortie standard.
- `annuler ID` et `honorer ID`.
- `liste` affiche désormais une ligne par référence, triée : `ref quantité disponible`
  (trois champs séparés par une espace).
- `reservations [--client CLIENT]` : une ligne par réservation active : `id ref qte client`.
- Comme aujourd'hui : code de retour 0 en cas de succès, 2 et message sur la sortie d'erreur pour
  une `StockError` ; en cas d'erreur, le fichier n'est pas modifié.

Les tests existants (`python3 -m unittest discover -s tests -t .`) doivent continuer à passer.
