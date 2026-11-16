import bisect, csv, json


def _rapide(evts, fenetre=5000, k=5):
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
    return {"n": n, "max_simultanes": best, "paires_chevauchantes": n * (n - 1) // 2 - disjointes, "retours_rapides": retours, "plus_actifs": top}


def _charger(chemin):
    with open(chemin) as f:
        return [(int(r["debut"]), int(r["fin"]), r["utilisateur"]) for r in csv.DictReader(f)]
