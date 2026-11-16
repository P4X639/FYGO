def _valide(taches, ouvriers=1):
    if not isinstance(ouvriers, int) or ouvriers < 1:
        return "plan"
    for n, t in taches.items():
        if not isinstance(t.get("duree"), int) or isinstance(t.get("duree"), bool) or t["duree"] < 1:
            return "plan"
        if any(a not in taches for a in t.get("apres", [])):
            return "plan"
    etat = {}
    def visite(n, pile):
        etat[n] = 1
        for a in taches[n].get("apres", []):
            if etat.get(a) == 1:
                return pile[pile.index(a):] if a in pile else [a]
            if a not in etat:
                c = visite(a, pile + [a])
                if c:
                    return c
        etat[n] = 2
    for n in sorted(taches):
        if n not in etat:
            c = visite(n, [n])
            if c:
                return c
    return None


def _plan(taches, ouvriers):
    debut, ouv, fin, libre_a, t = {}, {}, {}, [0] * ouvriers, 0
    while len(debut) < len(taches):
        pretes = sorted((n for n in taches if n not in debut and all(a in fin and fin[a] <= t for a in taches[n].get("apres", []))),
                        key=lambda n: (-taches[n].get("priorite", 0), n))
        for n in pretes:
            libres = [i for i in range(ouvriers) if libre_a[i] <= t]
            if not libres:
                break
            debut[n], ouv[n] = t, libres[0]
            fin[n] = libre_a[libres[0]] = t + taches[n]["duree"]
        futurs = [x for x in libre_a if x > t]
        if len(debut) < len(taches):
            t = min(futurs)
    return {"debut": debut, "ouvrier": ouv, "fin": max(fin.values(), default=0)}


def _critique(taches):
    memo = {}
    def best(n):          # meilleure chaîne se terminant par n : (durée, liste)
        if n not in memo:
            cands = [best(a) for a in taches[n].get("apres", [])]
            top = max((c[0] for c in cands), default=0)
            pre = min((c[1] for c in cands if c[0] == top), default=[])
            memo[n] = (top + taches[n]["duree"], pre + [n])
        return memo[n]
    allc = [best(n) for n in taches]
    top = max((c[0] for c in allc), default=0)
    return min((c[1] for c in allc if c[0] == top), default=[])


class PlanError(Exception):
    pass


class CycleError(PlanError):
    def __init__(self, cycle):
        super().__init__("cycle : " + " -> ".join(cycle))
        self.cycle = cycle


def _controle(taches, ouvriers=1):
    v = _valide(taches, ouvriers)
    if v == "plan":
        raise PlanError("plan invalide")
    if v:
        raise CycleError(v)


def planifier(taches, ouvriers):
    _controle(taches, ouvriers)
    return _plan(taches, ouvriers)


def chemin_critique(taches):
    _controle(taches)
    return _critique(taches)
