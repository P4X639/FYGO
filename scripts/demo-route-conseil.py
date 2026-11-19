#!/usr/bin/env python3
"""Démonstration RÉELLE du routage en mode conseil (V0.9) sur une COPIE des données de production.

- Données : `--data` (copie de var/fygo.db : scores mesurés et journal llm pour les durées médianes) ; jamais la base de
  production. La clé du llama-server est lue par FYGO_KEY_FILE_LOCAL (jamais affichée).
- État de la machine réel : `GET /models`, `GET /slots` du llama-server de production, mémoire GPU (sysfs).
- Par défaut, AUCUNE génération : pour chaque demande, le choix réel de Brain.pick puis `advise()` (journal route_advice).
- `--generer N` : en plus, N appels réels courts par Brain.chat (mode conseil actif), à lancer sous
  `flock ~/experiments/.gpu-bench.lock` ; refusé si le choix réel est gpt-oss-120b (pas de chargement de 120b).

Usage : FYGO_KEY_FILE_LOCAL=~/workspace/fygo-os/var/llm-api-key python3 scripts/demo-route-conseil.py --data var --tours 3
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.advisory import advise, report  # noqa: E402
from fygo.config import Config  # noqa: E402
from fygo.system import System  # noqa: E402

# (catégorie de l'appel telle que l'emploient les appelants de Brain.chat, demande)
DEMANDES = [
    ("reasoning", "Bonjour, peux-tu te présenter en une phrase ?"),
    ("reasoning", "Pourquoi le ciel est-il bleu ? Explique en détail."),
    ("reasoning", "Compare les avantages de SQLite et PostgreSQL pour une petite application."),
    ("code", "Écris une fonction Python qui fusionne deux listes triées."),
    ("reasoning", "Écris un script bash qui compte les lignes de chaque fichier .py."),
    ("extraction", "Extrais au format JSON le nom, la date et le montant de cette facture : ..."),
    ("reasoning", "Résume ce compte rendu de réunion en cinq points."),
    ("agent", "Mission : rédige un rapport.md sur l'état des sauvegardes."),
    ("reasoning", "Calcule la probabilité d'obtenir deux six avec deux dés."),
    ("reasoning", "Quelle est la capitale de l'Australie ?"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="dossier de données (COPIE)")
    ap.add_argument("--tours", type=int, default=1)
    ap.add_argument("--pause", type=float, default=0.0)
    ap.add_argument("--generer", type=int, default=0)
    a = ap.parse_args()
    data = Path(a.data).resolve()
    if (data / "fygo.db").resolve() == (Path.home() / "workspace/fygo-os/var/fygo.db").resolve():
        raise SystemExit("refus : base de production")
    cfg = Config(ROOT / "fygo.toml", {"paths.data": str(data), "routing.advisory": True})
    s = System(cfg)
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "conseils": [], "generations": []}
    for t in range(a.tours):
        for cat, text in DEMANDES:
            msgs = [{"role": "user", "content": text}]
            real = s.brain.pick(cat, "quality", "chat").name
            e = advise(s.brain, cat, msgs, None, real, f"Brain.pick(« {cat} », quality)", actor="demo-conseil")
            out["conseils"].append({"tour": t, "categorie": cat, "reel": real, "conseil": e.get("conseil"), "accord": e.get("accord"),
                                    "profil": e.get("profil"), "ms": e["duree_conseil_ms"], "erreur": e.get("erreur"),
                                    "file": {c["modele"]: [c.get("file_en_cours"), c.get("duree_mediane_s")] for c in e.get("candidats", [])
                                             if "file_en_cours" in c},
                                    "explication": e.get("explication", [])[:3]})
        if a.pause and t < a.tours - 1:
            time.sleep(a.pause)
    for i in range(a.generer):
        cat, text = DEMANDES[i % len(DEMANDES)]
        real = s.brain.pick(cat, "quality", "chat").name
        if real == "gpt-oss-120b":
            out["generations"].append({"categorie": cat, "refus": "choix réel gpt-oss-120b : pas de chargement"})
            continue
        t0 = time.time()
        r = s.brain.chat(cat, [{"role": "user", "content": text}], max_tokens=64, actor="demo-conseil")
        out["generations"].append({"categorie": cat, "modele_utilise": r["model"], "secondes": round(time.time() - t0, 2)})
    out["rapport"] = report(s.store, 1)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
