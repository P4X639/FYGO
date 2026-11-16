import os, random, subprocess, sys, time
if os.path.exists("resultat.json"):
    os.remove("resultat.json")
t0 = time.time()
r = subprocess.run([sys.executable, "analyse.py"], capture_output=True, text=True, timeout=12)
assert r.returncode == 0, r.stderr[-300:]
assert time.time() - t0 < 10.5, "trop lent"
got, want = json.load(open("resultat.json")), _rapide(_charger("evenements.csv"))
assert got == want, {k: (got.get(k), want[k]) for k in want if got.get(k) != want[k]}
# les fonctions doivent rester justes sur des cas limites (intervalles qui se touchent, égalités, petites fenêtres)
import analyse
rnd = random.Random(8)
for _ in range(150):
    evts, t = [], 0
    for i in range(rnd.randint(0, 40)):
        t += rnd.randint(0, 2)
        evts.append((t, t + rnd.randint(1, 5), f"u{rnd.randint(1, 6)}"))
    w = rnd.randint(1, 6)
    ref = _rapide(evts, w, 3)
    obt = {"n": len(evts), "max_simultanes": analyse.max_simultanes(evts), "paires_chevauchantes": analyse.paires_chevauchantes(evts),
           "retours_rapides": analyse.retours_rapides(evts, w), "plus_actifs": [list(x) for x in analyse.plus_actifs(evts, 3)]}
    assert obt == ref, f"fenetre={w}\n evts={evts}\n obtenu={obt}\n attendu={ref}"
