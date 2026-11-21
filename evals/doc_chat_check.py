"""Étape 10 du parcours documentaire (V0.12) : questions réelles posées au chat RAG sur les documents importés.

  FYGO_CONFIG=CONFIG_D_ESSAI flock ~/experiments/.gpu-bench.lock python3 evals/doc_chat_check.py BASE SORTIE.json

Lance l'adaptateur de chat de CE clone sur 127.0.0.1:8089 (jamais 8091/8092 : production), avec la configuration d'essai
(FYGO_CONFIG) dont le code FYGO lit lui-même les clés ; la clé de l'adaptateur d'essai est lue par ce script dans le dossier
de données de l'essai et n'est jamais affichée. Chaque question vise un fait d'un document fictif ; on vérifie que la
réponse contient le fait attendu et que les renvois désignent le bon document. L'adaptateur est arrêté à la fin.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8089
QUESTIONS = [
    ("Combien de jours ouvrés dure au maximum le prêt d'un outil portatif à l'atelier ?", r"\bcinq\b|\b5\b", "reglement-atelier.pdf"),
    ("Selon la dernière version de la procédure de maintenance, tous les combien faut-il graisser la scie à ruban ?", r"\b30\b", "procedure-maintenance.v2.docx"),
    ("Quel budget le bureau a-t-il voté pour l'aspirateur cyclonique ?", r"480", "notes-reunion-2026-10.txt"),
    ("Quel est l'état de l'outil OUT-017 dans l'inventaire ?", r"réparer", "inventaire-outils.csv"),
    ("Quel est le montant des cotisations dans les recettes du budget 2026 ?", r"6[\s\u00a0\u202f]?200", "budget-2026.xlsx"),
    ("Que contient le plan de l'atelier scanné ?", None, None),                     # non indexé (sans texte) : abstention attendue
]


def main() -> int:
    base, out = sys.argv[1], Path(sys.argv[2])
    sys.path.insert(0, str(ROOT))
    from fygo.config import Config
    data = Config().path("data", "var")
    env = {**os.environ, "FYGO_CHAT_ADAPTER_PORT": str(PORT)}
    log = open(out.with_suffix(".adaptateur.log"), "w")
    p = subprocess.Popen([sys.executable, "-m", "chat.adapter"], cwd=ROOT, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
    rows = []
    try:
        for _ in range(120):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", PORT)) == 0:
                    break
            time.sleep(0.5)
        key = (data / "chat-adapter-key").read_text().strip()         # jamais affichée
        for q, want, doc in QUESTIONS:
            body = json.dumps({"model": f"fygo-rag:{base}", "messages": [{"role": "user", "content": q}], "stream": False}).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", body,
                                         {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            t0 = time.time()
            try:
                r = json.loads(urllib.request.urlopen(req, timeout=600).read())
                text = r["choices"][0]["message"]["content"]
                model = r.get("model")
            except Exception as e:                                   # noqa: BLE001 — consigné
                text, model = f"ERREUR {type(e).__name__}: {str(e)[:200]}", None
            answer, _, sources = text.partition("\n\n---\n")
            ok_fact = bool(re.search(want, answer, re.I)) if want else ("ne permettent pas" in answer)
            ok_cite = (doc in sources) if doc else True
            rows.append({"question": q, "modele": model, "secondes": round(time.time() - t0, 1), "fait_trouve": ok_fact,
                         "renvoi_bon_document": ok_cite, "reponse": answer.strip()[:700], "sources": sources.strip()[:900]})
            print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    finally:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()
        log.close()
    res = {"base": base, "port": PORT, "date": time.strftime("%Y-%m-%d %H:%M"), "questions": len(rows),
           "faits_trouves": sum(r["fait_trouve"] for r in rows), "renvois_corrects": sum(r["renvoi_bon_document"] for r in rows), "detail": rows}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "detail"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
