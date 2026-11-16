import argparse
import sys

from .depot import Depot, StockError


def main(argv=None):
    ap = argparse.ArgumentParser(prog="stock")
    ap.add_argument("--fichier", default="depot.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nom in ("ajouter", "retirer"):
        p = sub.add_parser(nom)
        p.add_argument("ref")
        p.add_argument("qte", type=int)
    sub.add_parser("liste")
    p = sub.add_parser("reserver")
    p.add_argument("ref"); p.add_argument("qte", type=int); p.add_argument("client")
    for nom in ("annuler", "honorer"):
        sub.add_parser(nom).add_argument("id", type=int)
    sub.add_parser("reservations").add_argument("--client")
    a = ap.parse_args(argv)
    depot = Depot.charger(a.fichier)
    try:
        if a.cmd == "ajouter":
            depot.ajouter(a.ref, a.qte)
        elif a.cmd == "retirer":
            depot.retirer(a.ref, a.qte)
        elif a.cmd == "liste":
            for ref in sorted(depot.quantites):
                print(ref, depot.quantite(ref), depot.disponible(ref))
        elif a.cmd == "reserver":
            print(depot.reserver(a.ref, a.qte, a.client))
        elif a.cmd == "annuler":
            depot.annuler(a.id)
        elif a.cmd == "honorer":
            depot.honorer(a.id)
        elif a.cmd == "reservations":
            for r in depot.reservations(a.client):
                print(r["id"], r["ref"], r["qte"], r["client"])
    except StockError as e:
        print(f"erreur: {e}", file=sys.stderr)
        return 2
    depot.enregistrer(a.fichier)
    return 0


if __name__ == "__main__":
    sys.exit(main())
