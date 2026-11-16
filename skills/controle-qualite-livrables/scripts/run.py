import json, sys
d = json.load(sys.stdin)
text, params, context = d.get("text", ""), d.get("params") or {}, d.get("context") or {}
import re
issues = []
words = re.findall(r"[\wÀ-ÿ'’-]+", re.sub(r"```.*?```", "", text, flags=re.S))
if not text.strip():
    issues.append(("bloquant", "livrable vide"))
if params.get("min_words") and len(words) < int(params["min_words"]):
    issues.append(("bloquant", f"{len(words)} mots, minimum {params['min_words']}"))
if params.get("max_words") and len(words) > int(params["max_words"]):
    issues.append(("majeur", f"{len(words)} mots, maximum {params['max_words']}"))
low = text.lower()
for sec in params.get("sections", []):
    if not re.search(r"^#{1,6}\s*.*" + re.escape(sec.lower()), low, re.M) and not re.search(r"^\*\*" + re.escape(sec.lower()), low, re.M):
        issues.append(("majeur", f"section attendue absente : {sec}"))
for pat, label in ((r"\bTODO\b|\bFIXME\b|\bXXX\b|lorem ipsum|\[à compléter\]|\[\.\.\.\]|\(à préciser\)", "reste de brouillon"),
                   (r"<think>|</think>|<\|[a-z_]+\|>|\bas an ai\b|en tant qu'(?:ia|intelligence artificielle|modèle de langage)|\*\*\* (?:begin|end) patch", "artefact de modèle"),
                   (r"\]\(\s*\)|\]\(#\)", "lien vide")):
    m = re.search(pat, text, re.I)
    if m:
        issues.append(("majeur", f"{label} : « {m.group(0)[:40]} »"))
if text.count("```") % 2:
    issues.append(("majeur", "bloc de code non fermé"))
paras = [re.sub(r"\s+", " ", p).strip().lower() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 80]
if len(paras) != len(set(paras)):
    issues.append(("mineur", "paragraphe répété"))
if params.get("lang") == "fr" and len(words) >= 30:
    fr = sum(w.lower() in {"le", "la", "les", "des", "est", "et", "un", "une", "du", "en", "que", "pour", "dans", "sur", "par", "au", "avec", "qui", "sont"} for w in words) / len(words)
    en = sum(w.lower() in {"the", "is", "of", "and", "to", "in", "that", "for", "with", "are", "this", "on", "as", "it"} for w in words) / len(words)
    if en > fr:
        issues.append(("majeur", "le texte ne semble pas rédigé en français"))
report = {"ok": not any(g in ("bloquant", "majeur") for g, _ in issues), "mots": len(words), "defauts": [f"{g} : {m}" for g, m in issues],
          "bloquants": sum(g == "bloquant" for g, _ in issues), "majeurs": sum(g == "majeur" for g, _ in issues)}

json.dump({"text": text, "report": report}, sys.stdout, ensure_ascii=False)
