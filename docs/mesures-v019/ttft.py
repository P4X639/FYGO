"""Premier jeton sur invite longue : instance d'essai llama-server :8085 (b12418 Vulkan), gpt-oss-20b, ub 512 vs 2048."""
import json, subprocess, sys, time, urllib.request, os, statistics
BIN = os.path.expanduser("~/upstream/llama.cpp-b12418-vulkan/llama-b12418/llama-server")
M = os.path.expanduser("~/models/gpt-oss-20b-MXFP4.gguf")
doc = open(os.path.expanduser("~/workspace/fygo-os/docs/BENCHMARKS.md")).read()
out = {}
for ub in (512, 2048):
    args = [BIN, "-m", M, "--port", "8085", "--host", "127.0.0.1", "-c", "32768", "-ngl", "999", "-t", "8", "--parallel", "1", "--no-cache-prompt" if False else "--cache-ram", "0"]
    if ub != 512: args += ["-ub", str(ub), "-b", str(max(2048, ub))]
    log = open(f"serveur-ub{ub}.log", "w")
    p = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(240):
            try:
                if urllib.request.urlopen("http://127.0.0.1:8085/health", timeout=2).status == 200: break
            except Exception: time.sleep(0.5)
        res = []
        for i in range(6):
            # invite différente à chaque fois (pas de réutilisation du cache) : ≈ 4 000 jetons de documentation
            txt = doc[i * 1500: i * 1500 + 15000]
            body = json.dumps({"messages": [{"role": "user", "content": "Résume en une phrase :\n" + txt}], "max_tokens": 1, "cache_prompt": False}).encode()
            t = time.time()
            r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8085/v1/chat/completions", body, {"Content-Type": "application/json"}), timeout=300))
            tm = r.get("timings", {})
            res.append({"e2e_s": round(time.time() - t, 3), "prompt_n": tm.get("prompt_n"), "prompt_ms": tm.get("prompt_ms"), "prompt_tps": tm.get("prompt_per_second")})
        out[ub] = res
    finally:
        p.terminate(); p.wait(30)
for ub, res in out.items():
    r = res[1:]   # premier passage = chauffe
    print(ub, "jetons", statistics.median(x["prompt_n"] for x in r), "lecture médiane ms", round(statistics.median(x["prompt_ms"] for x in r)),
          "t/s", round(statistics.median(x["prompt_tps"] for x in r)), "bout en bout s", statistics.median(x["e2e_s"] for x in r))
json.dump(out, open("ttft.json", "w"), indent=1)
