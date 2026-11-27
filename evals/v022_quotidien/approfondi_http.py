#!/usr/bin/env python3
"""V0.22 A — scénarios quotidiens posés à l'adaptateur de PRODUCTION (:8091) par HTTP seulement, comme Open WebUI :
aucune ouverture de la base de production ; seuls les scénarios sans base d'essai (essai-j3), sans base de l'utilisateur
et sans lancement effectif de mission (M1 exclu ; M2 et M3 s'arrêtent à la proposition, M2 refusée).
Usage : python3 approfondi_http.py SORTIE.json PORT FICHIER_CLE [MODELE]  (V0.28 : essai du budget du mode approfondi)"""
import json, re, statistics, sys, time, urllib.request, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import quotidien_v021 as q
KEY = Path(sys.argv[3]).read_text().strip()
URL = f"http://127.0.0.1:{sys.argv[2]}/v1/chat/completions"
MODELE = sys.argv[4] if len(sys.argv) > 4 else None   # V0.28 : impose le modèle (mode approfondi)
import os
IDS = os.environ.get("IDS", "G1 G2 G3 G4 P1 P2 P3 P4 P5 P6 S2 R1 R2 R3 C1 C2 C3 C4 M2 M3 X2 X3 N2 N3").split()   # V0.28 : IDS= pour les 8 autres
out = []
for x in [s for s in q.SC if s["id"] in IDS]:
    msgs, texts, secs, cid = [], [], [], "v028-appr-" + uuid.uuid4().hex[:8]
    for tour in x["tours"]:
        msgs.append({"role": "user", "content": tour})
        body = {"model": MODELE or x["modele"], "messages": msgs, "chat_id": cid}
        r = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
        t0 = time.time()
        with urllib.request.urlopen(r, timeout=900) as f: t = json.load(f)["choices"][0]["message"]["content"]
        secs.append(round(time.time() - t0, 1)); texts.append(t); msgs.append({"role": "assistant", "content": t})
    tools = re.findall(r"_⚙ (\w+)\(", "\n".join(texts))
    v = q.grade(x, texts, tools)
    if x["nature"] == "proposition_refusee": v = "juste" if "Proposition de mission" in texts[0] else "faux : pas de proposition"
    if x["nature"] == "proposition": v = "juste" if "Proposition de mission" in texts[-1] else "faux : pas de proposition"
    out.append({"id": x["id"], "categorie": x["categorie"], "secondes": secs, "verdict": v, "outils": tools, "reponses": texts, "citations": sum(len(set(re.findall(r"/extrait/(\d+)", t))) for t in texts), "recherches": sum(1 for t in tools if t.startswith("kb_"))})
    print(x["id"], v, secs, flush=True)
lat = [s for o in out for s in o["secondes"]]
json.dump({"resume": {"date": time.strftime("%F %T"), "n": len(out), "justes_auto": sum(o["verdict"].startswith(("juste", "abstention juste", "limite")) for o in out),
           "latence_mediane_s": statistics.median(lat), "latence_max_s": max(lat)}, "lignes": out}, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
