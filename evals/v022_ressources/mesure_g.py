#!/usr/bin/env python3
"""V0.22 G — mesures réelles et courtes sur le routeur de PRODUCTION (:8080), sous le verrou GPU :
premier fragment à chaud / à froid (après déchargement), changements de modèle 20b → qwen3.6 → 120b → 20b,
VRAM et GTT, puissance amdgpu (PPT du SoC), températures ; état des modèles avant / après chaque étape.
Usage : flock ~/experiments/.gpu-bench.lock python3 mesure_g.py SORTIE.json"""
import glob, json, sys, time, urllib.request, urllib.error
KEY = open("/home/compte-dev/workspace/fygo-os/var/llm-api-key").read().strip()
H = {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"}
hw = {open(h + "/name").read().strip(): h for h in glob.glob("/sys/class/hwmon/hwmon*")}
G, K = hw["amdgpu"], hw["k10temp"]
DEV = glob.glob("/sys/class/drm/card*/device/mem_info_vram_used")[0].rsplit("/", 1)[0]
rd = lambda p: float(open(p).read().split()[0])
def capteurs():
    w = None
    for f in ("power1_average", "power1_input"):
        try: w = rd(f"{G}/{f}") / 1e6; break
        except Exception: pass
    return {"vram_gio": round(rd(f"{DEV}/mem_info_vram_used") / 2**30, 2), "gtt_gio": round(rd(f"{DEV}/mem_info_gtt_used") / 2**30, 2),
            "w": w, "gpu_c": rd(f"{G}/temp1_input") / 1000, "cpu_c": rd(f"{K}/temp1_input") / 1000}
def req(path, body=None, timeout=600):
    r = urllib.request.Request("http://127.0.0.1:8080" + path, json.dumps(body).encode() if body is not None else None, H)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as f: return f.status, json.load(f)
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:300]
def etats():
    return {m["id"]: (m.get("status") or {}).get("value") for m in req("/v1/models")[1]["data"]}
def premier(model):
    t0 = time.time(); first = None
    body = {"model": model, "stream": True, "max_tokens": 8, "messages": [{"role": "user", "content": "Dis bonjour."}]}
    r = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(), H)
    with urllib.request.urlopen(r, timeout=900) as f:
        for line in f:
            if first is None and line.startswith(b"data:") and b"delta" in line: first = time.time() - t0
    return round(first or -1, 2), round(time.time() - t0, 2)
def repos(n=15):
    v = []
    for _ in range(n): v.append(capteurs()["w"]); time.sleep(2)
    v = sorted(x for x in v if x is not None); return v[len(v) // 2] if v else None
OUT = []
def etape(nom, f=None, **kw):
    a = capteurs(); e0 = etats(); t0 = time.time(); res = f() if f else None
    OUT.append({"etape": nom, "t": time.strftime("%H:%M:%S"), "duree_s": round(time.time() - t0, 2), "resultat": res,
                "avant": a, "apres": capteurs(), "etats_avant": e0, "etats_apres": etats(), **kw})
    print(json.dumps(OUT[-1], ensure_ascii=False)[:400], flush=True)
etape("mise à l'état d'usage (seul 20b + embed chargés)", lambda: [req("/models/unload", {"model": m}) for m, v in etats().items() if v == "loaded" and m in ("gpt-oss-120b", "qwen3.6-35b-a3b")])
time.sleep(10)
etape("repos 20b chargé (garder chaud)", lambda: {"puissance_mediane_w": repos()})
for i in range(3): etape(f"20b à chaud {i+1}", lambda: premier("gpt-oss-20b"))
etape("déchargement 20b", lambda: req("/models/unload", {"model": "gpt-oss-20b"}))
time.sleep(5)
etape("repos 20b déchargé", lambda: {"puissance_mediane_w": repos()})
etape("20b à froid (chargement)", lambda: premier("gpt-oss-20b"))
etape("20b à chaud après rechargement", lambda: premier("gpt-oss-20b"))
etape("qwen3.6 (changement de modèle)", lambda: premier("qwen3.6-35b-a3b"))
etape("qwen3.6 à chaud", lambda: premier("qwen3.6-35b-a3b"))
etape("gpt-oss-120b (chargement, 20b et qwen chargés)", lambda: premier("gpt-oss-120b"))
etape("gpt-oss-120b à chaud", lambda: premier("gpt-oss-120b"))
etape("retour 20b", lambda: premier("gpt-oss-20b"))
etape("déchargement 120b et qwen (retour à l'état d'usage)", lambda: [req("/models/unload", {"model": m}) for m in ("gpt-oss-120b", "qwen3.6-35b-a3b")])
time.sleep(5); etape("état final")
json.dump(OUT, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
