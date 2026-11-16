import calc
from calc import run, CalcError
def same(src, want, env=None):
    got = run(src, env)
    assert got == want and type(got) is type(want), (src, got, want)
same("1 + 2 * 3", 7); same("3.14", 3.14); same("1.5 + 1.5", 3.0)
same("10 - 3 - 2", 5); same("10 - 3 + 2", 9); same("8 / 4 / 2", 1)
same("2 ** 3 ** 2", 512); same("-2 ** 2", -4); same("2 ** -1", 0.5); same("(1 + 2) ** 2", 9)
same("6 / 3", 2); same("7 / 2", 3.5); same("1 < 2", 1); same("2 <= 1", 0); same("3 != 3", 0); same("2 >= 2", 1); same("4 == 4", 1)
same("min(4, 2, 9)", 2); same("max(1)", 1); same("max(1, 5, 3, 2)", 5); same("abs(-3)", 3); same("abs(2 - 5) * 2", 6)
same("let x = 4; let y = x * 2; y - x - 1", 3); same("let a = 2;", 2)
env = {"t": 10}
same("let u = t / 4; u", 2.5, env); assert env == {"t": 10, "u": 2.5}, env
for bad in ("", "1 +", "inconnu + 1", "1 / 0", "abs(1, 2)", "min()", "f(1)", "let min = 3", "2 $ 3", "(1 + 2", "1 2", "let = 3", "1 / (2 - 2)"):
    try:
        run(bad)
    except CalcError:
        pass
    except Exception as e:
        raise AssertionError(f"{bad!r} lève {type(e).__name__} au lieu de CalcError")
    else:
        raise AssertionError(f"{bad!r} aurait dû lever CalcError")
