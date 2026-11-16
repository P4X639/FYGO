"""Analyse d'un journal d'événements (intervalles [debut, fin[ en secondes).

Usage : python3 analyse.py [fichier.csv] [sortie.json]
"""
import csv
import json
import sys

FENETRE = 5000


def charger(chemin):
    with open(chemin) as f:
        return [(int(r["debut"]), int(r["fin"]), r["utilisateur"]) for r in csv.DictReader(f)]


def max_simultanes(evts):
    """Plus grand nombre d'événements en cours au même instant ([debut, fin[ : fin exclue)."""
    best = 0
    for d, f, _ in evts:
        n = 0
        for d2, f2, _ in evts:
            if d2 <= d < f2:
                n += 1
        best = max(best, n)
    return best


def paires_chevauchantes(evts):
    """Nombre de paires d'événements distincts qui se chevauchent."""
    n = 0
    for i in range(len(evts)):
        for j in range(i + 1, len(evts)):
            if evts[i][0] < evts[j][1] and evts[j][0] < evts[i][1]:
                n += 1
    return n


def retours_rapides(evts, fenetre=FENETRE):
    """Nombre d'événements dont l'utilisateur figure déjà parmi les `fenetre` événements précédents (ordre du fichier)."""
    n = 0
    for i in range(len(evts)):
        if evts[i][2] in [e[2] for e in evts[max(0, i - fenetre):i]]:
            n += 1
    return n


def plus_actifs(evts, k=5):
    """Les k utilisateurs au plus grand temps cumulé, [nom, total] ; à égalité, ordre alphabétique."""
    noms = []
    for e in evts:
        if e[2] not in noms:
            noms.append(e[2])
    totaux = [[u, sum(f - d for d, f, v in evts if v == u)] for u in noms]
    totaux.sort(key=lambda x: (-x[1], x[0]))
    return totaux[:k]


def main(chemin="evenements.csv", sortie="resultat.json"):
    evts = charger(chemin)
    res = {"n": len(evts), "max_simultanes": max_simultanes(evts), "paires_chevauchantes": paires_chevauchantes(evts),
           "retours_rapides": retours_rapides(evts), "plus_actifs": plus_actifs(evts)}
    with open(sortie, "w") as f:
        json.dump(res, f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
