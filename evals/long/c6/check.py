import random
from planif import planifier, chemin_critique, PlanError, CycleError
assert issubclass(CycleError, PlanError)
T = {"fondations": {"duree": 4}, "murs": {"duree": 6, "apres": ["fondations"]}, "toit": {"duree": 3, "apres": ["murs"]},
     "elec": {"duree": 2, "apres": ["murs"], "priorite": 5}, "plomberie": {"duree": 2, "apres": ["murs"]},
     "jardin": {"duree": 5, "priorite": -1}, "peinture": {"duree": 2, "apres": ["elec", "plomberie", "toit"]}}
assert planifier(T, 2) == _plan(T, 2) == {"debut": {"fondations": 0, "jardin": 0, "murs": 4, "elec": 10, "plomberie": 10, "toit": 12, "peinture": 15},
                                           "ouvrier": {"fondations": 0, "jardin": 1, "murs": 0, "elec": 0, "plomberie": 1, "toit": 0, "peinture": 0}, "fin": 17}, planifier(T, 2)
assert chemin_critique(T) == ["fondations", "murs", "toit", "peinture"]
assert planifier({}, 3) == {"debut": {}, "ouvrier": {}, "fin": 0} and chemin_critique({}) == []
assert chemin_critique({"b": {"duree": 2}, "a": {"duree": 2}, "c": {"duree": 1, "apres": ["a", "b"]}}) == ["a", "c"]
assert chemin_critique({"z": {"duree": 5}, "a": {"duree": 2}, "b": {"duree": 3, "apres": ["a"]}}) == ["a", "b"]
r = random.Random(6)
for _ in range(200):
    noms = [f"t{i:02d}" for i in range(r.randint(1, 14))]
    r.shuffle(noms)
    t = {}
    for i, n in enumerate(noms):
        t[n] = {"duree": r.randint(1, 6)}
        if i and r.random() < 0.7: t[n]["apres"] = r.sample(noms[:i], r.randint(1, min(3, i)))
        if r.random() < 0.5: t[n]["priorite"] = r.randint(-2, 3)
    k = r.randint(1, 4)
    got, want = planifier(t, k), _plan(t, k)
    assert got == want, f"ouvriers={k}\n taches={t}\n obtenu={got}\n attendu={want}"
    assert chemin_critique(t) == _critique(t), (t, chemin_critique(t), _critique(t))
def leve(exc, f, *a):
    try:
        f(*a)
    except exc as e:
        return e
    except Exception as e:
        raise AssertionError(f"{type(e).__name__} au lieu de {exc.__name__} pour {a}")
    raise AssertionError(f"{exc.__name__} attendue pour {a}")
for bad in ({"a": {"duree": 0}}, {"a": {"duree": 1.5}}, {"a": {"duree": 2, "apres": ["x"]}}, {"a": {}}):
    e = leve(PlanError, planifier, bad, 1); assert not isinstance(e, CycleError)
    leve(PlanError, chemin_critique, bad)
leve(PlanError, planifier, {"a": {"duree": 1}}, 0)
for cyc in ({"a": {"duree": 1, "apres": ["a"]}}, {"a": {"duree": 1, "apres": ["b"]}, "b": {"duree": 1, "apres": ["c"]}, "c": {"duree": 1, "apres": ["a"]}, "d": {"duree": 1}},
            {"x": {"duree": 1}, "p": {"duree": 2, "apres": ["x", "q"]}, "q": {"duree": 2, "apres": ["p"]}, "r": {"duree": 1, "apres": ["q"]}}):
    for f, a in ((planifier, (cyc, 2)), (chemin_critique, (cyc,))):
        c = leve(CycleError, f, *a).cycle
        assert c and len(set(c)) == len(c) and all(c[(i + 1) % len(c)] in cyc[c[i]].get("apres", []) for i in range(len(c))), (cyc, c)
