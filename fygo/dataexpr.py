"""Colonnes calculées DÉCLARATIVES pour `fygo data` (V0.10) — aucun `eval`, aucun `exec`.

Une colonne calculée s'écrit « nom = expression ». L'expression est analysée par un petit analyseur à descente récursive
contre une grammaire fermée, puis évaluée par un interpréteur d'arbre :

    expr   := terme (("+" | "-") terme)*
    terme  := facteur (("*" | "/") facteur)*
    facteur:= ("-" | "+") facteur | nombre | colonne | fonction "(" args ")" | "(" expr ")"
    colonne:= identifiant (lettres, chiffres, « _ », accents) | [nom avec espaces]

Fonctions (liste fermée) : mois(date) → « AAAA-MM » ; annee(date) → entier ; trimestre(date) → « AAAA-T1 » ;
jour(date) → « AAAA-MM-JJ » ; defaut(x, valeur) → x, ou valeur si x est manquant ; arrondi(x, n) ; abs(x).

Règle des manquants (documentée, docs/DATA-V010.md) : une variable manquante (cellule vide ou marqueur NA/null/-) rend le
résultat **manquant** (comme NULL en SQL), sauf sous `defaut(…)`. Une division par zéro rend aussi le résultat manquant. Les
deux cas sont **comptés** par variable dans le résultat (« exclusions ») : jamais d'exclusion silencieuse.
"""
from __future__ import annotations

import math
import re

FUNCS = {"mois": 1, "annee": 1, "trimestre": 1, "jour": 1, "defaut": 2, "arrondi": 2, "abs": 1}
MAX_EXPR = 300            # caractères d'une expression
MAX_NODES = 60            # nœuds de l'arbre
MAX_CALCS = 8             # colonnes calculées par opération

_TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|(?P<br>\[[^\[\]]{1,200}\])|"
                    r"(?P<id>[A-Za-z_À-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ]*)|(?P<op>[-+*/(),]))")
_NAME = re.compile(r"[A-Za-z_À-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ]*")


class ExprError(ValueError):
    pass


def _tokens(s: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    s = s.rstrip()
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m or m.end() == pos:
            raise ExprError(f"caractère non autorisé à la position {pos + 1} : « {s[pos:pos + 10]} »")
        kind = m.lastgroup
        val = m.group(kind)
        out.append((kind, val[1:-1].strip() if kind == "br" else val))
        pos = m.end()
    return out


class _Parser:
    def __init__(self, toks, columns):
        self.t, self.i, self.columns, self.n = toks, 0, columns, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self, val=None):
        tok = self.peek()
        if tok[0] is None or (val is not None and tok[1] != val):
            raise ExprError(f"« {val} » attendu" if val else "expression incomplète")
        self.i += 1
        return tok

    def node(self, *x):
        self.n += 1
        if self.n > MAX_NODES:
            raise ExprError(f"expression trop longue (> {MAX_NODES} éléments)")
        return x

    def expr(self):
        left = self.term()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            left = self.node("bin", op, left, self.term())
        return left

    def term(self):
        left = self.factor()
        while self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            left = self.node("bin", op, left, self.factor())
        return left

    def factor(self):
        kind, val = self.peek()
        if val in ("-", "+"):
            self.take()
            f = self.factor()
            return self.node("neg", f) if val == "-" else f
        if kind == "num":
            self.take()
            v = float(val)
            return self.node("num", int(val) if re.fullmatch(r"\d+", val) else v)
        if val == "(":
            self.take("(")
            e = self.expr()
            self.take(")")
            return e
        if kind == "id" and self.i + 1 < len(self.t) and self.t[self.i + 1][1] == "(" and val in FUNCS:
            self.take()
            self.take("(")
            args = [self.expr()]
            while self.peek()[1] == ",":
                self.take(",")
                args.append(self.expr())
            self.take(")")
            if len(args) != FUNCS[val]:
                raise ExprError(f"{val}() attend {FUNCS[val]} argument(s)")
            return self.node("fn", val, args)
        if kind in ("id", "br"):
            self.take()
            if val not in self.columns:
                if kind == "id" and self.peek()[1] == "(":
                    raise ExprError(f"fonction inconnue « {val} » ({', '.join(FUNCS)})")
                raise ExprError(f"colonne inconnue « {val} »")
            return self.node("col", val)
        raise ExprError(f"élément inattendu « {val} »" if val else "expression incomplète")


def parse_calc(spec: str, columns: list[str]) -> dict:
    """« nom = expression » → {"nom", "expression" (texte normalisé), "arbre", "variables"}."""
    if not isinstance(spec, str) or "=" not in spec:
        raise ExprError(f"colonne calculée illisible : « {spec} » (forme : nom = expression)")
    name, _, ex = spec.partition("=")
    name, ex = name.strip(), ex.strip()
    if not _NAME.fullmatch(name):
        raise ExprError(f"nom de colonne calculée invalide : « {name} » (lettres, chiffres, _)")
    if name in columns:
        raise ExprError(f"la colonne « {name} » existe déjà")
    if not ex or len(ex) > MAX_EXPR:
        raise ExprError(f"expression vide ou trop longue (> {MAX_EXPR} caractères)")
    p = _Parser(_tokens(ex), columns)
    tree = p.expr()
    if p.i != len(p.t):
        raise ExprError(f"élément inattendu « {p.t[p.i][1]} »")
    return {"nom": name, "expression": ex, "arbre": tree, "variables": sorted(_vars(tree))}


def _vars(n) -> set:
    if n[0] == "col":
        return {n[1]}
    if n[0] == "num":
        return set()
    if n[0] == "neg":
        return _vars(n[1])
    if n[0] == "bin":
        return _vars(n[2]) | _vars(n[3])
    return set().union(*(_vars(a) for a in n[2]))


class Missing(Exception):
    """Résultat manquant : `cause` = variable manquante, « division par zéro » ou « type »."""

    def __init__(self, cause: str):
        self.cause = cause


def evaluate(tree, get):
    """`get(colonne)` rend la valeur typée (int, float, datetime, bool, str) ou None si manquante."""
    k = tree[0]
    if k == "num":
        return tree[1]
    if k == "col":
        v = get(tree[1])
        if v is None:
            raise Missing(tree[1])
        return v
    if k == "neg":
        v = evaluate(tree[1], get)
        if not _isnum(v):
            raise Missing("type")
        return -v
    if k == "bin":
        a, b = evaluate(tree[2], get), evaluate(tree[3], get)
        if not (_isnum(a) and _isnum(b)):
            raise Missing("type")
        op = tree[1]
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if b == 0:
            raise Missing("division par zéro")
        return a / b
    fn, args = tree[1], tree[2]
    if fn == "defaut":
        try:
            return evaluate(args[0], get)
        except Missing as e:
            if e.cause in ("type", "division par zéro"):
                raise
            return evaluate(args[1], get)
    v = evaluate(args[0], get)
    if fn in ("mois", "annee", "trimestre", "jour"):
        if not hasattr(v, "year"):
            raise Missing("type")
        return {"mois": f"{v.year:04d}-{v.month:02d}", "annee": v.year,
                "trimestre": f"{v.year:04d}-T{(v.month - 1) // 3 + 1}", "jour": f"{v.year:04d}-{v.month:02d}-{v.day:02d}"}[fn]
    if not _isnum(v):
        raise Missing("type")
    if fn == "abs":
        return abs(v)
    nd = evaluate(args[1], get)
    if not isinstance(nd, int) or not 0 <= nd <= 10:
        raise Missing("type")
    return round(v, nd)


def _isnum(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and (not isinstance(v, float) or math.isfinite(v))


def to_cell(v) -> str:
    """Valeur calculée → cellule texte relisible SANS perte (repr d'un flottant : aller-retour exact)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "vrai" if v else "faux"
    if isinstance(v, float):
        if not math.isfinite(v):
            return ""
        if v == int(v) and abs(v) < 1e15:
            return repr(v)                     # « 12.0 » : reste décimal (pas d'entier qui changerait le type de la colonne)
        return repr(v)
    return str(v)
