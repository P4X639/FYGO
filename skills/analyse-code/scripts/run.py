import json, sys
d = json.load(sys.stdin)
text, params, context = d.get("text", ""), d.get("params") or {}, d.get("context") or {}
import ast
report = {"syntaxe_ok": True, "fonctions": 0, "complexite_max": 0, "constats": 0}
issues = []
try:
    tree = ast.parse(text)
except SyntaxError as e:
    report.update(syntaxe_ok=False, constats=1)
    text = f"**Erreur de syntaxe** ligne {e.lineno} : {e.msg}"
else:
    imported, used, rows = {}, set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                imported[(a.asname or a.name).split(".")[0]] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                imported[a.asname or a.name] = node.lineno
        elif isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            pass
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            cx = 1 + sum(isinstance(n, (ast.If, ast.For, ast.While, ast.ExceptHandler, ast.With, ast.IfExp, ast.comprehension, ast.Assert)) or
                         (isinstance(n, ast.BoolOp) and len(n.values) > 1) for n in ast.walk(node))
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            rows.append((node.name, node.lineno, length, cx))
            if cx > 10:
                issues.append((3, node.lineno, f"fonction `{node.name}` : complexité {cx}"))
            if not ast.get_docstring(node) and not node.name.startswith("_") and length > 5:
                issues.append((4, node.lineno, f"fonction `{node.name}` sans docstring"))
            for dflt in node.args.defaults + node.args.kw_defaults:
                if isinstance(dflt, (ast.List, ast.Dict, ast.Set)):
                    issues.append((2, node.lineno, f"fonction `{node.name}` : argument par défaut modifiable"))
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            issues.append((2, node.lineno, "`except:` nu (masque toutes les erreurs)"))
        if isinstance(node, ast.Call):
            fn = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
            if fn in ("eval", "exec"):
                issues.append((2, node.lineno, f"appel à `{fn}`"))
            if any(k.arg == "shell" and isinstance(k.value, ast.Constant) and k.value.value is True for k in node.keywords):
                issues.append((2, node.lineno, "`shell=True`"))
    names_in_attrs = {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    for name, line in imported.items():
        if name not in used and name not in names_in_attrs and name != "*" and "__all__" not in text:
            issues.append((4, line, f"import `{name}` inutilisé"))
    issues.sort()
    report.update(fonctions=len(rows), complexite_max=max([r[3] for r in rows], default=0), constats=len(issues),
                  risques=sum(1 for i in issues if i[0] == 2), lignes=text.count("\n") + 1)
    out = [f"**{report['lignes']} lignes, {len(rows)} fonctions, complexité maximale {report['complexite_max']}, {len(issues)} constats**", ""]
    if rows:
        out += ["| Fonction | Ligne | Longueur | Complexité |", "|---|---|---|---|"] + [f"| `{n}` | {l} | {ln} | {cx} |" for n, l, ln, cx in sorted(rows, key=lambda r: -r[3])[:15]] + [""]
    out += [f"- gravité {g}, ligne {l} : {m}" for g, l, m in issues] or ["Aucun constat."]
    text = "\n".join(out)

json.dump({"text": text, "report": report}, sys.stdout, ensure_ascii=False)
