import json, sys
d = json.load(sys.stdin)
text, params, context = d.get("text", ""), d.get("params") or {}, d.get("context") or {}
import re, unicodedata
INVISIBLE = {"​": "espace sans chasse", "⁠": "gluon de mots", "﻿": "BOM", "­": "césure conditionnelle",
             "‎": "marque gauche-droite", "‏": "marque droite-gauche", "᠎": "séparateur mongol"}
BIDI = set("‪‫‬‭‮⁦⁧⁨⁩")
SPACES = set("            　")
lang = params.get("lang", "fr")
report = {"invisibles": 0, "bidi": 0, "espaces_exotiques": 0, "espaces_multiples": 0, "ponctuation_fr": 0, "lignes_protegees": 0, "tirets_insecables": 0, "nfc": False}

def clean(line):
    n = unicodedata.normalize("NFC", line)
    if n != line:
        report["nfc"] = True
    out = []
    for ch in n:
        if ch in INVISIBLE:
            report["invisibles"] += 1
        elif ch in BIDI:
            report["bidi"] += 1
        elif ch == "\u2011":
            report["tirets_insecables"] += 1; out.append("-")
        elif ch in SPACES:
            report["espaces_exotiques"] += 1; out.append(" ")
        elif unicodedata.category(ch) == "Cc" and ch not in "\t":
            report["invisibles"] += 1
        else:
            out.append(ch)
    s = "".join(out)
    lead = re.match(r"^[ \t]*", s).group(0)
    body, k = re.subn(r"(?<=\S) {2,}(?=\S)", " ", s[len(lead):])
    report["espaces_multiples"] += k
    if lang == "fr" and not re.search(r"https?://|`", body):
        body, a = re.subn(r"(?<=[\w»\)\]%]) ?([;!?])(?=\s|$)", " \\1", body)
        body, b = re.subn(r"(?<=[\w»\)\]%]) (:)(?=\s|$)", " \\1", body)
        body, c = re.subn(r"« ?(?=\S)", "« ", body)
        body, e = re.subn(r"(?<=\S) ?»", " »", body)
        report["ponctuation_fr"] += a + b + c + e
    return (lead + body).rstrip()

out, code, prot = [], False, False
for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
    if line.lstrip().startswith("```"):
        code = not code; out.append(line.rstrip()); continue
    if "<!-- provenance" in line or "-----BEGIN " in line:
        prot = True
    if code or prot or re.match(r"^\s*(Signature|Provenance)\s*:", line):
        report["lignes_protegees"] += not code
        out.append(line)
        if "-->" in line or "-----END " in line:
            prot = False
        continue
    out.append(clean(line))
text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip("\n") + ("\n" if text.endswith("\n") else "")

json.dump({"text": text, "report": report}, sys.stdout, ensure_ascii=False)
