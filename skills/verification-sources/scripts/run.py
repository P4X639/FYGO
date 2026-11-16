import json, sys
d = json.load(sys.stdin)
text, params, context = d.get("text", ""), d.get("params") or {}, d.get("context") or {}
import re
known = [str(s) for s in context.get("sources", [])]
known_low = " \n ".join(known).lower()
n_sources = int(context.get("numbered", 0) or 0)
cites = re.findall(r"\[(?:[\w-]+ · )[^\]\n]{1,120}\]", text)
urls = [u.rstrip(".,;") for u in re.findall(r"https?://[^\s)>\]]+", text)]
nums = sorted({int(n) for n in re.findall(r"\[(\d{1,2})\]", text)})
unknown = [c for c in dict.fromkeys(cites) if c.lower() not in known_low and re.sub(r" #\d+/\d+\]$", "", c).lower().lstrip("[") not in known_low]
unknown += [u for u in dict.fromkeys(urls) if u.lower() not in known_low and not any(k.lower().startswith(u.lower()[:40]) for k in known if k.startswith("http"))]
unknown += [f"[{n}]" for n in nums if n_sources and not 1 <= n <= n_sources]
body = re.sub(r"```.*?```", "", text, flags=re.S)
sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", body) if len(s.strip()) > 30]
claims = [s for s in sentences if re.search(r"\d+(?:[.,]\d+)? ?(?:%|x\b|×|fois|ms|GB|Go|tokens?/s|t/s|jetons)", s)]
uncited = [s for s in claims if not re.search(r"\[[^\]]+\]|https?://", s)]
report = {"renvois": len(cites) + len(nums), "adresses": len(urls), "inconnus": unknown[:20], "nb_inconnus": len(unknown),
          "affirmations_chiffrees": len(claims), "chiffrees_sans_renvoi": len(uncited), "exemples_sans_renvoi": [s[:140] for s in uncited[:5]],
          "ok": not unknown and (len(cites) + len(nums) + len(urls) > 0)}
if params.get("annotate"):
    note = (f"\n\n---\nVérification des sources : {report['renvois']} renvois, {len(urls)} adresses ; "
            f"{len(unknown)} renvoi(s) sans source consultée ; {len(uncited)} affirmation(s) chiffrée(s) sans renvoi sur {len(claims)}.")
    text = text.rstrip("\n") + note + "\n"

json.dump({"text": text, "report": report}, sys.stdout, ensure_ascii=False)
