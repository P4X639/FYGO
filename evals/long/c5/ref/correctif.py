import re


class CorrectifError(Exception):
    pass


HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def blocs(diff):
    out, cur = [], None
    for line in diff.split("\n") if diff else []:
        if line.startswith("@@"):
            m = HUNK.match(line)
            if not m:
                raise CorrectifError("en-tête de bloc mal formé")
            d, n, D, N = (int(x) if x is not None else 1 for x in m.groups())
            cur = [d, n, D, N, []]
            out.append(cur)
        elif cur is None:
            if line.startswith(("---", "+++")) or line == "":
                continue
            raise CorrectifError("ligne hors bloc")
        else:
            cur[4].append(line if line else " ")
    for d, n, D, N, body in out:
        while body and body[-1] == " " and sum(x[0] != "+" for x in body) > n:
            body.pop()
        if any(x[0] not in " -+" for x in body) or sum(x[0] != "+" for x in body) != n or sum(x[0] != "-" for x in body) != N:
            raise CorrectifError("bloc incohérent avec son en-tête")
    return out


def appliquer(lignes, diff):
    out, pos = [], 0
    for d, n, D, N, body in blocs(diff):
        start = d - 1 if n else d
        if start < pos or start > len(lignes):
            raise CorrectifError("bloc hors du texte")
        out += lignes[pos:start]
        pos = start
        for x in body:
            if x[0] == "+":
                out.append(x[1:])
                continue
            if pos >= len(lignes) or lignes[pos] != x[1:]:
                raise CorrectifError(f"le texte ne correspond pas en ligne {pos + 1}")
            if x[0] == " ":
                out.append(lignes[pos])
            pos += 1
    return out + lignes[pos:]


def inverser(diff):
    res = []
    for line in diff.split("\n") if diff else []:
        m = HUNK.match(line)
        if m:
            d, n, D, N = m.groups()
            res.append("@@ -" + D + ("," + N if N is not None else "") + " +" + d + ("," + n if n is not None else "") + " @@")
        elif line.startswith("--- "):
            res.append("+++ " + line[4:])
        elif line.startswith("+++ "):
            res.append("--- " + line[4:])
        elif line.startswith("+"):
            res.append("-" + line[1:])
        elif line.startswith("-"):
            res.append("+" + line[1:])
        else:
            res.append(line)
    # en-têtes dans l'ordre conventionnel
    if len(res) > 1 and res[0].startswith("+++ ") and res[1].startswith("--- "):
        res[0], res[1] = res[1], res[0]
    return "\n".join(res)
