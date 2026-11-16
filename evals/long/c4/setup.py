import json, random
r = random.Random(41)
chemins = [f"/api/{n}" for n in ("clients", "commandes", "stock", "factures", "recherche", "export", "connexion", "profil")] + [f"/v1/lot/{i}" for i in range(6)]
lenteur = {c: r.choice([20, 40, 80, 150, 400]) for c in chemins}
base = 1772323200  # 2026-03-01T00:00:00Z
def evt():
    c = r.choice(chemins)
    h = r.choices(range(24), weights=[1, 1, 1, 1, 1, 2, 4, 7, 9, 10, 9, 8, 7, 9, 12, 9, 8, 6, 4, 3, 2, 2, 1, 1])[0]
    return {"ts": base + r.randrange(3) * 86400 + h * 3600 + r.randrange(3600), "verbe": r.choice(["GET", "GET", "POST", "PUT"]), "chemin": c,
            "code": r.choices([200, 201, 404, 500, 503], weights=[70, 10, 8, 8, 4])[0], "ms": max(1, int(r.gauss(lenteur[c], lenteur[c] / 3))) + (r.random() < 0.02) * r.randint(500, 3000),
            "user": f"u{r.randint(1, 60) if r.random() < 0.9 else r.randint(61, 400)}"}
import time
def iso(ts): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))
with open("web.log", "w") as f:
    for i in range(9000):
        e = evt(); line = f"{iso(e['ts'])} {e['verbe']} {e['chemin']} {e['code']} {e['ms']}ms user={e['user']}"
        k = r.random()
        if k < 0.01: line = line[: r.randint(5, 30)]
        elif k < 0.015: line = line.replace(f" {e['code']} ", " --- ")
        elif k < 0.02: line = ""
        f.write(line + "\n")
with open("api.jsonl", "w") as f:
    for i in range(8000):
        e = evt(); d = {"ts": e["ts"], "method": e["verbe"], "path": e["chemin"], "status": e["code"], "duration_s": e["ms"] / 1000, "user": e["user"]}
        k = r.random()
        if k < 0.01: line = json.dumps(d)[:-r.randint(2, 20)]
        elif k < 0.015: d.pop("status"); line = json.dumps(d)
        elif k < 0.02: d["duration_s"] = "n/a"; line = json.dumps(d)
        else: line = json.dumps(d)
        f.write(line + "\n")
with open("batch.csv", "w") as f:
    f.write("date;heure;verbe;chemin;code;duree_us;utilisateur\n")
    for i in range(7000):
        e = evt(); t = time.gmtime(e["ts"])
        cells = [time.strftime("%d/%m/%Y", t), time.strftime("%H:%M:%S", t), e["verbe"], e["chemin"], str(e["code"]), str(e["ms"] * 1000), e["user"]]
        k = r.random()
        if k < 0.01: cells = cells[: r.randint(2, 6)]
        elif k < 0.015: cells[0] = "31/02/2026"
        elif k < 0.02: cells[5] = "rapide"
        f.write(";".join(cells) + "\n")
