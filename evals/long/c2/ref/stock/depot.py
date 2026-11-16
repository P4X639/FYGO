import json


class StockError(Exception):
    pass


class Depot:
    def __init__(self):
        self.quantites = {}
        self.resa = {}
        self.prochain = 1

    def ajouter(self, ref, qte):
        if qte <= 0:
            raise StockError("quantité invalide")
        self.quantites[ref] = self.quantites.get(ref, 0) + qte

    def disponible(self, ref):
        return self.quantites.get(ref, 0) - sum(r["qte"] for r in self.resa.values() if r["ref"] == ref)

    def retirer(self, ref, qte):
        if qte <= 0:
            raise StockError("quantité invalide")
        if self.disponible(ref) < qte:
            raise StockError(f"stock insuffisant pour {ref}")
        self.quantites[ref] -= qte

    def quantite(self, ref):
        return self.quantites.get(ref, 0)

    def reserver(self, ref, qte, client):
        if qte <= 0 or qte > self.disponible(ref):
            raise StockError("réservation impossible")
        i = self.prochain
        self.prochain += 1
        self.resa[i] = {"id": i, "ref": ref, "qte": qte, "client": client}
        return i

    def annuler(self, i):
        if i not in self.resa:
            raise StockError("réservation inconnue")
        del self.resa[i]

    def honorer(self, i):
        if i not in self.resa:
            raise StockError("réservation inconnue")
        r = self.resa.pop(i)
        self.quantites[r["ref"]] -= r["qte"]

    def reservations(self, client=None):
        return [dict(r) for i, r in sorted(self.resa.items()) if client is None or r["client"] == client]

    def enregistrer(self, chemin):
        with open(chemin, "w") as f:
            json.dump({"quantites": self.quantites, "reservations": list(self.resa.values()), "prochain": self.prochain}, f)

    @classmethod
    def charger(cls, chemin):
        d = cls()
        try:
            with open(chemin) as f:
                data = json.load(f)
        except FileNotFoundError:
            return d
        d.quantites = data["quantites"]
        d.resa = {r["id"]: r for r in data.get("reservations", [])}
        d.prochain = data.get("prochain", 1)
        return d
