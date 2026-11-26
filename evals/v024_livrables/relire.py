import json, sys
from pathlib import Path
from markitdown import MarkItDown
out = Path(sys.argv[1]); md = MarkItDown()
attendus = ["Nord", "1250.5", "1310.25", "+4,8 %", "Sud", "980", "1105.75", "+12,8 %", "Île-de-France", "2310.4", "2199.9", "−4,8 %", "Ouest", "15.5", "n.d."]
res = {}
for f in sorted(out.iterdir()):
    txt = md.convert(str(f)).text_content
    manq = [a for a in attendus if a not in txt]
    res[f.name] = {"octets": f.stat().st_size, "valeurs_retrouvees": f"{len(attendus) - len(manq)}/{len(attendus)}", "manquantes": manq}
print(json.dumps(res, ensure_ascii=False, indent=1))
