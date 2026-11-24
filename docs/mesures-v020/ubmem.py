"""Mémoire de ub 512 vs 2048 (instance d'essai :8085, b12418 Vulkan, réglages du préréglage de production) : tampons du
journal (modèle, KV, calcul), VRAM/GTT système avant/après, VmHWM du processus, lecture d'une invite de ~5 000 jetons."""
import glob, json, os, re, subprocess, time, urllib.request
BIN = os.path.expanduser("~/upstream/llama.cpp-b12418-vulkan/llama-b12418/llama-server")
DEV = glob.glob("/sys/class/drm/card*/device/mem_info_vram_used")[0].rsplit("/", 1)[0]
MOD = [("gpt-oss-20b", "gpt-oss-20b-MXFP4.gguf", 32768, True), ("qwen3.6-35b-a3b", "Qwen3.6-35B-A3B-UD-Q4_K_M.gguf", 32768, True),
       ("embed", "Qwen3-Embedding-0.6B-Q8_0.gguf", 8192, False), ("rerank", "Qwen3-Reranker-0.6B-Q8_0.gguf", 8192, False),
       ("gpt-oss-120b", "gpt-oss-120b-MXFP4.gguf", 32768, True)]
doc = open(os.path.expanduser("~/workspace/fygo-os/docs/BENCHMARKS.md")).read()
gi = lambda f: int(open(f"{DEV}/{f}").read()) / 2**30
mem = lambda: {"vram": round(gi("mem_info_vram_used"), 2), "gtt": round(gi("mem_info_gtt_used"), 2)}
def hwm(pid):
    s = open(f"/proc/{pid}/status").read()
    return {k: int(re.search(k + r":\s+(\d+)", s).group(1)) / 2**20 for k in ("VmRSS", "VmHWM")}
res = []
for nom, f, ctx, chat in MOD:
    if nom == "gpt-oss-120b" and (int(open(f"{DEV}/mem_info_vram_total").read()) - int(open(f"{DEV}/mem_info_vram_used").read())) / 2**30 < 75:
        res.append({"modele": nom, "ignore": "mémoire GPU libre < 75 Gio"}); continue
    for ub in (512, 2048):
        args = [BIN, "-m", os.path.expanduser("~/models/" + f), "--port", "8085", "--host", "127.0.0.1", "-c", str(ctx), "-ngl", "999", "-t", "8", "--parallel", "1", "--cache-ram", "0"]
        if not chat: args += ["--embedding"] if nom == "embed" else ["--reranking"]
        if ub != 512: args += ["-ub", str(ub), "-b", str(max(2048, ub))]
        log = f"{nom}-ub{ub}.log"; m0 = mem(); t0 = time.time()
        p = subprocess.Popen(args, stdout=open(log, "w"), stderr=subprocess.STDOUT)
        r = {"modele": nom, "ub": ub, "avant": m0}
        try:
            for _ in range(600):
                try:
                    if urllib.request.urlopen("http://127.0.0.1:8085/health", timeout=2).status == 200: break
                except Exception: time.sleep(0.5)
            r["chargement_s"] = round(time.time() - t0, 1); r["apres_chargement"] = mem()
            if chat:
                body = json.dumps({"messages": [{"role": "user", "content": "Résume en une phrase :\n" + doc[:15000]}], "max_tokens": 1, "cache_prompt": False}).encode()
                j = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8085/v1/chat/completions", body, {"Content-Type": "application/json"}), timeout=600))
                r["prompt_n"] = j.get("timings", {}).get("prompt_n"); r["prompt_ms"] = round(j.get("timings", {}).get("prompt_ms") or 0)
            r["apres_invite"] = mem(); r["processus_gio"] = hwm(p.pid)
        except Exception as e:
            r["erreur"] = str(e)[:200]
        finally:
            p.terminate(); p.wait(60)
        txt = open(log).read()
        r["tampons_mio"] = {k: round(sum(float(x) for x in re.findall(pat, txt)), 1) for k, pat in
                            (("modele", r"model buffer size =\s+([\d.]+) MiB"), ("kv", r"KV buffer size =\s+([\d.]+) MiB"),
                             ("calcul", r"compute buffer size =\s+([\d.]+) MiB"))}
        res.append(r); print(json.dumps(r, ensure_ascii=False), flush=True)
json.dump(res, open("ubmem.json", "w"), ensure_ascii=False, indent=1)
