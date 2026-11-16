import json, sys
d = json.load(sys.stdin)
text, params, context = d.get("text", ""), d.get("params") or {}, d.get("context") or {}
import re
mode = params.get("mode", "entities")
if mode == "json":
    report = {"valide": False}
    src = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip())
    start = min([i for i in (src.find("{"), src.find("[")) if i >= 0], default=-1)
    if start >= 0:
        dec = json.JSONDecoder()
        for candidate in (src[start:], re.sub(r",\s*([}\]])", r"\1", src[start:])):
            try:
                obj, _ = dec.raw_decode(candidate)
                missing = [k for k in params.get("required", []) if not (isinstance(obj, dict) and k in obj)]
                report = {"valide": not missing, "cles_manquantes": missing, "repare": candidate is not src[start:] and candidate != src[start:],
                          "type": type(obj).__name__}
                if not missing:
                    text = json.dumps(obj, ensure_ascii=False, indent=2)
                break
            except ValueError as e:
                report["erreur"] = str(e)[:120]
    else:
        report["erreur"] = "aucun objet JSON dans le texte"
else:
    uniq = lambda xs: list(dict.fromkeys(x.strip() for x in xs))
    months = "janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre"
    data = {
        "dates": uniq(re.findall(rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}/\d{{1,2}}/\d{{2,4}}|\d{{1,2}}(?:er)? (?:{months}) \d{{4}})\b", text, re.I)),
        "montants": uniq(re.findall(r"\b\d{1,3}(?:[   .]\d{3})*(?:,\d{1,2})? ?(?:€|euros?|EUR|\$|USD|k€|M€)", text)),
        "pourcentages": uniq(re.findall(r"\b\d+(?:[.,]\d+)? ?%", text)),
        "courriels": uniq(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)),
        "adresses_web": uniq(re.findall(r"https?://[^\s)>\]]+", text)),
        "champs": {m.group(1).strip(): m.group(2).strip() for m in re.finditer(r"^[-*\s]*([A-Za-zÀ-ÿ][\wÀ-ÿ '’-]{1,40}?)\s*:\s+(\S.{0,200})$", text, re.M)},
    }
    report = {k: len(v) for k, v in data.items()}
    text = json.dumps(data, ensure_ascii=False, indent=2)

json.dump({"text": text, "report": report}, sys.stdout, ensure_ascii=False)
