#!/usr/bin/env python3
"""Mesure sur le routeur de PRODUCTION (:8080) : lecture d'une invite de ~5 000 jetons (premier jeton) et débit de
génération, pour gpt-oss-20b et qwen3.6-35b-a3b. 1 échauffement + 3 mesures par modèle, préfixe aléatoire (pas de
cache d'invite). VRAM système avant / après. Usage : ubprod.py ETIQUETTE SORTIE.json"""
import glob, json, os, sys, time, uuid, urllib.request
REPO = os.path.expanduser("~/workspace/fygo-os")
KEY = open(f"{REPO}/var/llm-api-key").read().strip()
DEV = glob.glob("/sys/class/drm/card*/device/mem_info_vram_used")[0].rsplit("/", 1)[0]
vram = lambda: round(int(open(f"{DEV}/mem_info_vram_used").read()) / 2**30, 2)
doc = open(f"{REPO}/docs/BENCHMARKS.md").read()[:15000]
def call(model, content, n):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": n,
                       "cache_prompt": False, "temperature": 0}).encode()
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", body,
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
    t0 = time.time(); j = json.load(urllib.request.urlopen(req, timeout=900)); t = j.get("timings", {})
    return {"total_s": round(time.time() - t0, 2), "prompt_n": t.get("prompt_n"), "prompt_ms": round(t.get("prompt_ms") or 0),
            "predicted_n": t.get("predicted_n"), "tg_tok_s": round(t.get("predicted_per_second") or 0, 1)}
res = {"etiquette": sys.argv[1], "debut": time.strftime("%F %T"), "vram_avant": vram(), "modeles": {}}
for m in ("gpt-oss-20b", "qwen3.6-35b-a3b"):
    runs = []
    for i in range(4):
        r = call(m, f"[{uuid.uuid4()}] Résume en une phrase le document suivant.\n\n{doc}", 1)
        g = call(m, f"[{uuid.uuid4()}] Écris un paragraphe de 150 mots sur l'histoire de l'informatique.", 200)
        r["tg_tok_s"] = g["tg_tok_s"]; r["echauffement"] = i == 0; runs.append(r); print(m, r, flush=True)
    mes = [r for r in runs if not r["echauffement"]]
    res["modeles"][m] = {"runs": runs, "prompt_ms_med": sorted(x["prompt_ms"] for x in mes)[1],
                         "tg_med": sorted(x["tg_tok_s"] for x in mes)[1], "vram_apres": vram()}
res["fin"] = time.strftime("%F %T")
json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
print(json.dumps({m: (v["prompt_ms_med"], v["tg_med"]) for m, v in res["modeles"].items()}), res["vram_avant"])
