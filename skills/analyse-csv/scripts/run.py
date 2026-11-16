import json, sys
d = json.load(sys.stdin)
text, params, context = d.get("text", ""), d.get("params") or {}, d.get("context") or {}
import csv, io, statistics
sample = text[:4096]
try:
    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
except csv.Error:
    dialect = csv.excel
rows = [r for r in csv.reader(io.StringIO(text), dialect) if r]
report = {"lignes": 0, "colonnes": 0}
if len(rows) < 2:
    text = "CSV vide ou sans ligne de données."
else:
    head, body = rows[0], rows[1:]
    report = {"lignes": len(body), "colonnes": len(head), "numeriques": 0, "manquantes": 0}
    def num(v):
        try:
            return float(v.replace(" ", "").replace(" ", "").replace(" ", "").replace(",", ".")) if dialect.delimiter != "," else float(v)
        except ValueError:
            return None
    out = [f"**{len(body)} lignes, {len(head)} colonnes** (séparateur « {dialect.delimiter} »)", "",
           "| Colonne | Type | Manquantes | Min | Max | Moyenne | Médiane | Écart type | Modalités fréquentes |", "|---|---|---|---|---|---|---|---|---|"]
    for i, name in enumerate(head):
        vals = [r[i].strip() if i < len(r) else "" for r in body]
        present = [v for v in vals if v != ""]
        miss = len(vals) - len(present)
        report["manquantes"] += miss
        nums = [num(v) for v in present]
        f = lambda x: f"{x:.4g}".replace(".", ",")
        if present and all(n is not None for n in nums):
            report["numeriques"] += 1
            sd = statistics.stdev(nums) if len(nums) > 1 else 0.0
            out.append(f"| {name} | nombre | {miss} | {f(min(nums))} | {f(max(nums))} | {f(statistics.fmean(nums))} | {f(statistics.median(nums))} | {f(sd)} | |")
        else:
            counts = {}
            for v in present:
                counts[v] = counts.get(v, 0) + 1
            top = ", ".join(f"{k} ({v})" for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:4])
            out.append(f"| {name} | texte, {len(counts)} modalités | {miss} | | | | | | {top} |")
    text = "\n".join(out)

json.dump({"text": text, "report": report}, sys.stdout, ensure_ascii=False)
