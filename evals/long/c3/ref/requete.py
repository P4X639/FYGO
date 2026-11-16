import csv
import os
import re


class RequeteError(Exception):
    pass


FUNCS = ("count", "sum", "avg", "min", "max")
SQL = re.compile(r"^\s*select\s+(?P<sel>.+?)\s+from\s+(?P<table>\w+)"
                 r"(?:\s+where\s+(?P<where>.+?))?(?:\s+group\s+by\s+(?P<group>\w+))?"
                 r"(?:\s+order\s+by\s+(?P<order>\w+)(?:\s+(?P<dir>asc|desc))?)?(?:\s+limit\s+(?P<limit>\S+))?\s*;?\s*$", re.I | re.S)
COND = re.compile(r"^\s*(\w+)\s*(<=|>=|!=|=|<|>)\s*('(?:[^']*)'|-?\d+(?:\.\d+)?)\s*$")
ITEM = re.compile(r"^\s*(?:(\w+)\s*\(\s*(\*|\w+)\s*\)|(\w+))(?:\s+as\s+(\w+))?\s*$", re.I)


def conv(v):
    if v is None or v == "":
        return None
    for f in (int, float):
        try:
            return f(v)
        except ValueError:
            pass
    return v


def num(v):
    return isinstance(v, (int, float))


def test(a, op, b):
    if a is None:
        return False
    if num(a) != num(b):
        return op == "!="
    return {"=": a == b, "!=": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def agg(fn, col, rows):
    if fn == "count" and col == "*":
        return len(rows)
    vals = [r[col] for r in rows if r[col] is not None]
    if fn == "count":
        return len(vals)
    if fn == "sum":
        s = sum(v for v in vals if num(v))
        return round(s, 2) if isinstance(s, float) else s
    if not vals:
        return None
    if fn == "avg":
        return round(sum(vals) / len(vals), 2)
    return min(vals) if fn == "min" else max(vals)


def executer(sql, dossier="."):
    m = SQL.match(sql)
    if not m:
        raise RequeteError("requête mal formée")
    path = os.path.join(dossier, m["table"] + ".csv")
    if not os.path.exists(path):
        raise RequeteError(f"table absente : {m['table']}")
    with open(path, newline="") as f:
        rd = csv.DictReader(f)
        cols = rd.fieldnames or []
        rows = [{c: conv(r.get(c)) for c in cols} for r in rd]

    def known(c):
        if c not in cols:
            raise RequeteError(f"colonne inconnue : {c}")
        return c

    if m["where"]:
        for part in re.split(r"\s+and\s+", m["where"], flags=re.I):
            c = COND.match(part)
            if not c:
                raise RequeteError("condition mal formée")
            col, op, raw = known(c[1]), c[2], c[3]
            val = raw[1:-1] if raw.startswith("'") else conv(raw)
            rows = [r for r in rows if test(r[col], op, val)]
    items = []
    if m["sel"].strip() == "*":
        items = [(None, c, c) for c in cols]
    else:
        for part in m["sel"].split(","):
            it = ITEM.match(part)
            if not it:
                raise RequeteError("liste mal formée")
            fn, arg, col, alias = it.groups()
            if fn:
                fn = fn.lower()
                if fn not in FUNCS or (arg == "*" and fn != "count"):
                    raise RequeteError("fonction inconnue")
                if arg != "*":
                    known(arg)
                items.append((fn, arg, alias or ("count" if arg == "*" else f"{fn}_{arg}")))
            else:
                items.append((None, known(col), alias or col))
    group = known(m["group"]) if m["group"] else None
    has_agg = any(fn for fn, _, _ in items)
    if group or has_agg:
        buckets = {}
        if group:
            for r in rows:
                buckets.setdefault(r[group], []).append(r)
        else:
            buckets[None] = rows
        out, src = [], []
        for key, rs in buckets.items():
            out.append({alias: (agg(fn, col, rs) if fn else (rs[0][col] if rs else None)) for fn, col, alias in items})
            src.append(rs[0] if rs else {})
    else:
        out, src = [{alias: r[col] for _, col, alias in items} for r in rows], rows
    if m["order"]:
        k = m["order"]
        if not (out and k in out[0]) and k not in cols and k not in [a for _, _, a in items]:
            raise RequeteError(f"colonne inconnue : {k}")
        pairs = [((o[k] if k in o else s.get(k)), o) for o, s in zip(out, src)]
        some = [p for p in pairs if p[0] is not None]
        none = [p for p in pairs if p[0] is None]
        some.sort(key=lambda p: p[0], reverse=(m["dir"] or "").lower() == "desc")
        out = [o for _, o in some + none]
    if m["limit"] is not None:
        if not m["limit"].isdigit():
            raise RequeteError("LIMIT non entier")
        out = out[: int(m["limit"])]
    return out
