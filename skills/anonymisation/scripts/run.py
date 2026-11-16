import json, sys
d = json.load(sys.stdin)
text, params, context = d.get("text", ""), d.get("params") or {}, d.get("context") or {}
import re
report, private = {}, {}
if params.get("restore"):
    n = 0
    for token, value in params["restore"].items():
        n += text.count(token); text = text.replace(token, value)
    report = {"restaures": n}
else:
    seen = {}
    def sub(kind, pattern, check=None, flags=0):
        global text
        def rep(m):
            v = m.group(0)
            if check and not check(v):
                return v
            key = (kind, v.lower())
            if key not in seen:
                seen[key] = f"[{kind}_{sum(1 for k in seen if k[0] == kind) + 1}]"
                private[seen[key]] = v
            report[kind.lower()] = report.get(kind.lower(), 0) + 1
            return seen[key]
        text = re.sub(pattern, rep, text, flags=flags)
    def luhn(v):
        ds = [int(c) for c in re.sub(r"\D", "", v)][::-1]
        return len(ds) >= 13 and sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(ds)) % 10 == 0
    for name in sorted(params.get("names", []), key=len, reverse=True):
        if name.strip():
            sub("PERSONNE", r"\b" + re.escape(name.strip()) + r"\b", flags=re.I)
    sub("EMAIL", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
    sub("IBAN", r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")
    sub("CARTE", r"\b(?:\d[ -]?){13,19}\b", luhn)
    sub("NIR", r"\b[12] ?\d{2} ?(?:0[1-9]|1[0-2]) ?(?:\d{2}|2[AB]) ?\d{3} ?\d{3}(?: ?\d{2})?\b")
    sub("TEL", r"(?<![\w.])(?:\+\d{1,3}[ .-]?(?:\(0\))?|0)[1-9](?:[ .-]?\d{2}){4}(?!\d)")
    sub("IP", r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
    report["total"] = sum(v for v in report.values())

out = {"text": text, "report": report}
if private:
    out["private"] = private
json.dump(out, sys.stdout, ensure_ascii=False)
