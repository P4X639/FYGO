import calendar, json, math, time


def _calcul():
    ok, ko, evts = {}, {}, []
    def add(svc, ts, chemin, code, ms, user):
        ok[svc] = ok.get(svc, 0) + 1
        evts.append((svc, ts, chemin, code, ms, user))
    def rej(svc):
        ko[svc] = ko.get(svc, 0) + 1
    for line in open("web.log"):
        line = line.strip()
        if not line:
            continue
        p = line.split(" ")
        try:
            assert len(p) == 6 and p[4].endswith("ms") and p[5].startswith("user=") and p[5][5:]
            ts = calendar.timegm(time.strptime(p[0], "%Y-%m-%dT%H:%M:%SZ"))
            add("web", ts, p[2], int(p[3]), int(p[4][:-2]), p[5][5:])
        except (AssertionError, ValueError):
            rej("web")
    for line in open("api.jsonl"):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
            assert isinstance(d["status"], int) and isinstance(d["duration_s"], (int, float)) and isinstance(d["ts"], (int, float))
            add("api", int(d["ts"]), d["path"], d["status"], round(d["duration_s"] * 1000), d["user"])
        except (ValueError, KeyError, AssertionError, TypeError):
            rej("api")
    for i, line in enumerate(open("batch.csv")):
        line = line.strip()
        if not line or i == 0:
            continue
        p = line.split(";")
        try:
            assert len(p) == 7 and p[6]
            ts = calendar.timegm(time.strptime(p[0] + " " + p[1], "%d/%m/%Y %H:%M:%S"))
            add("batch", ts, p[3], int(p[4]), int(p[5]) // 1000, p[6])
        except (AssertionError, ValueError):
            rej("batch")
    par = {}
    for svc in ("web", "api", "batch"):
        e = [x for x in evts if x[0] == svc]
        d = sorted(x[4] for x in e)
        pc = lambda p: d[math.ceil(p / 100 * len(d)) - 1]
        par[svc] = {"requetes": len(e), "taux_erreur": round(sum(x[3] >= 500 for x in e) / len(e), 4), "p50_ms": pc(50), "p95_ms": pc(95)}
    ch = {}
    for x in evts:
        ch.setdefault(x[2], []).append(x[4])
    top = sorted(((sum(v) / len(v), c) for c, v in ch.items() if len(v) >= 500), reverse=True)[:3]
    heures = {}
    for x in evts:
        h = time.strftime("%Y-%m-%dT%H", time.gmtime(x[1]))
        heures[h] = heures.get(h, 0) + 1
    pointe = min(heures, key=lambda h: (-heures[h], h))
    users = set.intersection(*[{x[5] for x in evts if x[0] == s} for s in ("web", "api", "batch")])
    return {"lignes_valides": ok, "lignes_rejetees": ko, "par_service": par,
            "top_lents": [{"chemin": c, "moyenne_ms": round(m, 1)} for m, c in top],
            "heure_de_pointe": pointe, "utilisateurs_tous_services": sorted(users)}
