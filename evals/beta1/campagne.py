#!/usr/bin/env python3
"""Bêta 1 (28/11/2026) — jeu n° 14, protocole docs/BETA-PREPARATION.md § 3, figé avant la mesure.

Quatre bras, un passage chacun, dans l'ordre du protocole : Rapide à froid, Rapide à chaud, Approfondi à froid,
Approfondi à chaud. Instance d'essai beta1 uniquement : adaptateur :8097 (profil rc5 de la production), routeur d'essai
:8099 (preset identique à la production), base = copie du jeu 14. La production (8080/8091) n'est jamais appelée.

À froid : le modèle du bras est déchargé du routeur D'ESSAI (/models/unload) avant la 1re question ; pendant cette
question, un fil échantillonne l'état du routeur toutes les 0,25 s (chargement → prêt) pour isoler le temps de
chargement. À chaud : même passage, enchaîné sans pause.
Reprise : chaque question est écrite dès qu'elle est finie (res/<bras>.json) ; une question déjà mesurée n'est jamais
rejouée. Fin : fichier res/fin.
Usage : FYGO_CONFIG=…/beta1/fygo.toml python3 campagne.py
"""
import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path.home() / "experiments" / "essais" / "beta1" / "src"
os.environ.setdefault("FYGO_AUDIT_EXP_URL", "http://127.0.0.1:8097/v1/chat/completions")
assert os.environ["FYGO_AUDIT_EXP_URL"].startswith("http://127.0.0.1:8097/"), "adaptateur d'essai seulement"
assert "beta1" in os.environ.get("FYGO_CONFIG", ""), "FYGO_CONFIG doit désigner l'essai beta1"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "evals"))
import audit_run as AR  # noqa: E402

ROUTER = "http://127.0.0.1:8099"
KEY = (Path.home() / "workspace" / "fygo-os" / "var" / "llm-api-key").read_text().strip()
JEU = SRC / "evals" / "validation_set_14.json"
DEEP = "qwen3.6-35b-a3b"
BRAS = [("rapide-froid", None, "gpt-oss-20b", True), ("rapide-chaud", None, "gpt-oss-20b", False),
        ("approfondi-froid", DEEP, DEEP, True), ("approfondi-chaud", DEEP, DEEP, False)]
RES = HERE / "res"
RES.mkdir(exist_ok=True)


def router(path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(ROUTER + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def etats() -> dict:
    return {m["id"]: (m.get("status") or {}).get("value") for m in router("/models").get("data", [])}


def echantillonner(stop: threading.Event, out: list, t0: float):
    last = None
    while not stop.is_set():
        try:
            e = etats()
        except Exception as x:                      # le routeur peut être occupé : noté, pas masqué
            e = {"erreur": type(x).__name__}
        if e != last:
            out.append({"t": round(time.time() - t0, 2), "etats": e})
            last = e
        stop.wait(0.25)


def main():
    qs = json.loads(JEU.read_text())["questions"]
    for nom, modele_env, modele, froid in BRAS:
        f = RES / f"{nom}.json"
        d = json.loads(f.read_text()) if f.exists() else {"bras": nom, "jeu": "evals/validation_set_14.json",
                                                           "conditions": ["assistant_exp"], "resultats": {}, "debut": time.strftime("%F %T")}
        if modele_env:
            os.environ["FYGO_AUDIT_ASSISTANT_MODEL"] = modele_env
        else:
            os.environ.pop("FYGO_AUDIT_ASSISTANT_MODEL", None)
        for i, q in enumerate(qs):
            if q["id"] in d["resultats"]:
                continue
            ech = None
            if froid and i == 0:
                d["avant_dechargement"] = etats()
                if d["avant_dechargement"].get(modele) not in (None, "unloaded"):
                    router("/models/unload", {"model": modele})
                    time.sleep(2)
                d["apres_dechargement"] = etats()
                ech, stop = [], threading.Event()
                th = threading.Thread(target=echantillonner, args=(stop, ech, time.time()), daemon=True)
                th.start()
            t = time.time()
            try:
                r = AR.run_one(q, "assistant_exp")
            except Exception as e:
                r = {"erreur": f"{type(e).__name__}: {str(e)[:200]}", "texte": "", "abstention": False}
            if ech is not None:
                stop.set(); th.join(2)
                r["routeur_echantillons"] = ech
            r["debut_epoch"] = round(t, 2)
            d["resultats"][q["id"]] = {"q": q["q"], "cat": q["cat"], "attendu": q["attendu"], "assistant_exp": r}
            tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1)); tmp.replace(f)
            print(f"{time.strftime('%T')} {nom} {i + 1}/{len(qs)} {q['id']} {r.get('total_s')} s", file=sys.stderr, flush=True)
        d["fin"] = time.strftime("%F %T")
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    (RES / "fin").write_text(time.strftime("%F %T") + "\n")


if __name__ == "__main__":
    main()
