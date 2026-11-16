import inspect, sys
src = open("analyse.py").read()
tete = src[:src.index("def max_simultanes")]
open("analyse.py", "w").write(tete.replace("import csv", "import bisect\nimport csv") + '''
def _tout(evts, fenetre=FENETRE, k=5):
    pts = sorted([(d, 1) for d, f, _ in evts] + [(f, -1) for d, f, _ in evts], key=lambda p: (p[0], p[1]))
    cur = best = 0
    for _, s in pts:
        cur += s
        best = max(best, cur)
    fins = sorted(f for _, f, _ in evts)
    n = len(evts)
    disjointes = sum(bisect.bisect_right(fins, d) for d, _, _ in evts)
    vu, retours, tot = {}, 0, {}
    for i, (d, f, u) in enumerate(evts):
        if u in vu and i - vu[u] <= fenetre:
            retours += 1
        vu[u] = i
        tot[u] = tot.get(u, 0) + f - d
    top = sorted(([u, t] for u, t in tot.items()), key=lambda x: (-x[1], x[0]))[:k]
    return best, n * (n - 1) // 2 - disjointes, retours, top


def max_simultanes(evts):
    return _tout(evts)[0]


def paires_chevauchantes(evts):
    return _tout(evts)[1]


def retours_rapides(evts, fenetre=FENETRE):
    return _tout(evts, fenetre)[2]


def plus_actifs(evts, k=5):
    return _tout(evts, k=k)[3]


def main(chemin="evenements.csv", sortie="resultat.json"):
    evts = charger(chemin)
    res = {"n": len(evts), "max_simultanes": max_simultanes(evts), "paires_chevauchantes": paires_chevauchantes(evts),
           "retours_rapides": retours_rapides(evts), "plus_actifs": plus_actifs(evts)}
    with open(sortie, "w") as f:
        json.dump(res, f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
''')
