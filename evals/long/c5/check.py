import difflib, random
src = open("correctif.py").read()
assert "difflib" not in src and "subprocess" not in src and "os.system" not in src, "difflib et commandes externes interdits dans correctif.py"
from correctif import appliquer, inverser, CorrectifError
def d(a, b, n=3):
    return "\n".join(difflib.unified_diff(a, b, "a", "b", lineterm="", n=n))
r = random.Random(5)
mots = ["alpha", "beta", "", "gamma delta", "  indenté", "-tiret", "+plus", "@@ faux", "x"]
cas = [([], ["a"]), (["a"], []), (["a", "b", "c"], ["a", "b", "c"]), (["a"], ["b"]), ([], []), (["a", "b"], ["x", "a", "b"]), (["a", "b"], ["a", "b", "y"]),
       (["", "", "a"], ["", "a", ""]), ([str(i) for i in range(60)], [str(i) for i in range(60) if i % 17] + ["fin"])]
for _ in range(300):
    a = [r.choice(mots) + str(r.randint(0, 3)) * r.randint(0, 1) for _ in range(r.randint(0, 40))]
    b = list(a)
    for _ in range(r.randint(0, 6)):
        k = r.random(); i = r.randint(0, len(b))
        if k < 0.4: b.insert(i, r.choice(mots))
        elif k < 0.8 and b: del b[min(i, len(b) - 1)]
        elif b: b[min(i, len(b) - 1)] = r.choice(mots) + "!"
    cas.append((a, b))
for a, b in cas:
    for n in (3, 0, 1):
        diff, copie = d(a, b, n), list(a)
        got = appliquer(a, diff)
        assert got == b, f"n={n}\n a={a}\n b={b}\n obtenu={got}\n diff=\n{diff}"
        assert a == copie, "appliquer ne doit pas modifier son argument"
        back = appliquer(b, inverser(diff))
        assert back == a, f"inverser : n={n}\n a={a}\n b={b}\n obtenu={back}"
a = ["un", "deux", "trois", "quatre"]
diff = d(a, ["un", "DEUX", "trois", "quatre"])
assert appliquer(a, "\n".join(diff.split("\n")[2:])) == ["un", "DEUX", "trois", "quatre"], "les lignes --- / +++ peuvent manquer"
for texte, mauvais in ((["un", "2", "trois", "quatre"], diff), (["un", "deux", "TROIS", "quatre"], diff), (["un"], diff), (a, diff.replace("@@ -1,4", "@@ -1,x")), (a, diff.replace("@@ -1,4 +1,4", "@@ -1,2 +1,4"))):
    try:
        appliquer(texte, mauvais)
    except CorrectifError:
        pass
    except Exception as e:
        raise AssertionError(f"{type(e).__name__} au lieu de CorrectifError")
    else:
        raise AssertionError(f"aurait dû lever CorrectifError : {texte}")
