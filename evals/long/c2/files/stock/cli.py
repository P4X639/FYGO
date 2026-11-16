"""Ligne de commande : python3 -m stock.cli --fichier depot.json <commande> …"""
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
    a = ap.parse_args(argv)
    depot = Depot.charger(a.fichier)
    try:
        if a.cmd == "ajouter":
            depot.ajouter(a.ref, a.qte)
        elif a.cmd == "retirer":
            depot.retirer(a.ref, a.qte)
        elif a.cmd == "liste":
            for ref in sorted(depot.quantites):
                print(ref, depot.quantite(ref))
    except StockError as e:
        print(f"erreur: {e}", file=sys.stderr)
        return 2
    depot.enregistrer(a.fichier)
    return 0


if __name__ == "__main__":
    sys.exit(main())
