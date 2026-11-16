import operator

from .errors import CalcError
from .parser import parse

BIN = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "**": operator.pow}
CMP = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq, "!=": operator.ne}
FUNCS = {"min": (min, 1, None), "max": (max, 1, None), "abs": (abs, 1, 1)}


def evaluate(node, env):
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "var":
        if node[1] not in env:
            raise CalcError(f"variable inconnue : {node[1]}")
        return env[node[1]]
    if kind == "neg":
        return -evaluate(node[1], env)
    if kind == "bin":
        a, b = evaluate(node[2], env), evaluate(node[3], env)
        try:
            r = BIN[node[1]](a, b)
        except ZeroDivisionError:
            raise CalcError("division par zéro") from None
        if isinstance(r, float) and r.is_integer() and node[1] == "/":
            return int(r)
        return r
    if kind == "cmp":
        return 1 if CMP[node[1]](evaluate(node[2], env), evaluate(node[3], env)) else 0
    if kind == "call":
        if node[1] not in FUNCS:
            raise CalcError(f"fonction inconnue : {node[1]}")
        fn, lo, hi = FUNCS[node[1]]
        args = [evaluate(a, env) for a in node[2]]
        if len(args) < lo or (hi is not None and len(args) > hi):
            raise CalcError(f"mauvais nombre d'arguments pour {node[1]}")
        return fn(args) if fn in (min, max) else fn(*args)
    if kind == "let":
        if node[1] in FUNCS or node[1] == "let":
            raise CalcError(f"nom réservé : {node[1]}")
        env[node[1]] = evaluate(node[2], env)
        return env[node[1]]
    raise CalcError("nœud inconnu")


def run(src, env=None):
    """Exécute un programme et retourne la valeur de sa dernière instruction."""
    env = {} if env is None else env
    value = None
    for stmt in parse(src):
        value = evaluate(stmt, env)
    return value
