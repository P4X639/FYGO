import json


class StockError(Exception):
    pass


class Depot:
    """Stock d'articles identifiés par une référence (chaîne)."""

    def __init__(self):
        self.quantites = {}

    def ajouter(self, ref, qte):
        if qte <= 0:
            raise StockError("quantité invalide")
        self.quantites[ref] = self.quantites.get(ref, 0) + qte

    def retirer(self, ref, qte):
        if qte <= 0:
            raise StockError("quantité invalide")
        if self.quantites.get(ref, 0) < qte:
            raise StockError(f"stock insuffisant pour {ref}")
        self.quantites[ref] -= qte

    def quantite(self, ref):
        return self.quantites.get(ref, 0)

    def enregistrer(self, chemin):
        with open(chemin, "w") as f:
            json.dump({"quantites": self.quantites}, f)

    @classmethod
    def charger(cls, chemin):
        d = cls()
        try:
            with open(chemin) as f:
                d.quantites = json.load(f)["quantites"]
        except FileNotFoundError:
            pass
        return d
