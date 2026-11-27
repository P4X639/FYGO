# Revue de la demande

## Résumé des exigences (DEMANDE.md)

- **Gestion des réservations**
  - `Depot.reserver(ref, qte, client) -> int` : bloque `qte` unités de `ref` pour `client` et renvoie un identifiant unique (entier croissant, jamais réutilisé). Lève `StockError` si `qte <= 0` ou si la quantité demandée dépasse la disponibilité.
  - `Depot.disponible(ref) -> int` : retourne la quantité en stock moins la somme des réservations actives pour `ref`.
  - `Depot.annuler(id)` : supprime la réservation. Lève `StockError` si l’identifiant est inconnu ou déjà annulé.
  - `Depot.honorer(id)` : sert la réservation – la quantité réservée sort du stock et la réservation disparaît. Lève `StockError` si l’identifiant est inconnu.
  - `Depot.reservations(client=None) -> list[dict]` : liste des réservations actives, triées par identifiant. Chaque entrée est `{"id": int, "ref": str, "qte": int, "client": str}`. Filtrage par client possible.
  - `Depot.retirer` ne doit jamais retirer des unités réservées : il refuse (`StockError`) un retrait supérieur à la quantité disponible.

- **Persistance**
  - `enregistrer` / `charger` doivent conserver les réservations et le compteur d’identifiants.
  - Un fichier au format ancien (seulement la clé `quantites`) doit toujours être chargé.

- **Interface en ligne de commande (`stock/cli.py`)**
  - `reserver REF QTE CLIENT` : affiche l’identifiant seul.
  - `annuler ID` et `honorer ID`.
  - `liste` : affiche une ligne par référence, triée : `ref quantité disponible` (trois champs séparés par un espace).
  - `reservations [--client CLIENT]` : une ligne par réservation active : `id ref qte client`.
  - Code de retour 0 en cas de succès, 2 et message d’erreur sur la sortie d’erreur pour une `StockError`. En cas d’erreur, le fichier n’est pas modifié.

- **Tests existants** doivent continuer à passer.

## Résumé des tests (tests/test_stock.py)

- **`test_ajout_retrait`**
  - Crée un `Depot`, ajoute 10 vis, retire 4 vis, vérifie que la quantité restante est 6.
  - Tente de retirer 7 vis (plus que disponible) et s’attend à une exception `StockError`.

- **`test_cli`**
  - Utilise un répertoire temporaire et un fichier JSON `d.json`.
  - Appelle `main` avec `--fichier d.json ajouter clou 5` et attend un code de retour 0.
  - Appelle `main` avec `--fichier d.json retirer clou 9` et attend un code de retour 2 (erreur `StockError`).
  - Charge le dépôt depuis `d.json` et vérifie que la quantité de `clou` est toujours 5.

Ces tests vérifient la persistance via le fichier JSON et la gestion correcte des erreurs de retrait.

---

[base · document #9e9af48b31fd0c351394762ff1656203467ef860]