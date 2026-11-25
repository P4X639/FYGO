#!/usr/bin/env python3
"""Construit evals/fygo_docs_20.json (V0.20, docs/V020-FYGO-DOCS.md) : 20 questions sur l'utilisation et l'administration de
FYGO, surtout les fonctions V0.13 à V0.20. Les clés attendues sont VÉRIFIÉES par programme dans les extraits oracles de la
NOUVELLE indexation de fygo-docs (base désignée par FYGO_CONFIG) : un extrait oracle contient toutes les clés.
Préférence aux extraits de GUIDE.md, FAQ.md, ADMINISTRATION.md, puis CHANGELOG.md. Échec si une question n'a pas d'oracle.
Usage : FYGO_CONFIG=…/fygo-var-new.toml python3 evals/construire_fygo_docs_20.py > evals/fygo_docs_20.json
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "evals"))
from audit_run import has_keys  # noqa: E402
from fygo.config import Config  # noqa: E402

Q = [
    ("surveillance", "À quelle fréquence le collecteur de la Surveillance de FYGO relève-t-il l'état de la machine ?", ["5 min"]),
    ("surveillance", "Dans quel fichier de données la Surveillance de FYGO enregistre-t-elle ses mesures ?", ["surveillance.db"]),
    ("surveillance", "Quel onglet de la page Surveillance affiche le bilan chiffré des chantiers de la V0.19 ?", ["Efficacité"]),
    ("surveillance", "Les notifications ntfy de la Surveillance sont-elles en service actuellement ?", ["ntfy", "désactiv|inactiv"]),
    ("surveillance", "Quel script produit le bilan d'observation de la surveillance sur les dernières 24 heures ?", ["surveillance-bilan.py"]),
    ("surveillance", "Depuis la V0.20, comment le bilan de surveillance compte-t-il une fenêtre où aucun passage n'a eu lieu ?", ["interruption"]),
    ("surveillance", "Quel minuteur ponctuel lié au bilan de surveillance a été retiré le 25/11 ?", ["fygo-surveillance-bilan"]),
    ("observatoire", "À quelle heure l'Observatoire IA fait-il sa collecte automatique quotidienne ?", ["7 h 40"]),
    ("observatoire", "Quelle option de « fygo intel observatoire » affiche l'état et le résumé sans lancer de collecte ?", ["--resume"]),
    ("observatoire", "Quel onglet de l'Observatoire IA propose des pistes pour la feuille de route de FYGO, et installe-t-il quelque chose ?", ["Pistes FYGO"]),
    ("reseau", "Combien de secondes au plus les collectes planifiées attendent-elles la résolution DNS après le démarrage de la machine ?", ["300"]),
    ("reseau", "Quel code de sortie signale l'absence de DNS avant une collecte planifiée, et après quel délai systemd relance-t-il la collecte ?", ["75", "10 min"]),
    ("performances", "Quelle valeur du réglage ubatch du serveur de modèles est en production depuis le 25 novembre ?", ["2048"]),
    ("performances", "De combien la lecture de l'invite de qwen3.6 a-t-elle été accélérée par ubatch = 2048 en production ?", ["24"]),
    ("missions", "Depuis la V0.19, à quelle condition une mission est-elle déclarée « terminée » ?", ["critères de sortie"]),
    ("missions", "Comment FYGO affiche-t-il une mission dont le processus est vivant mais n'écrit plus rien ?", ["bloquée"]),
    ("desactive", "Quel palier de FYGO Assistant est en service, puisque le palier 5 n'est pas activé ?", ["palier 4"]),
    ("desactive", "Quelle est la valeur du réglage identity, qui contrôle l'identité web dans fygo.toml ?", ["off"]),
    ("version", "Comment FYGO détermine-t-il la version « en production » affichée sur le portail ?", ["étiquette", "chargé"]),
    ("administration", "Quelle commande systemctl liste les minuteurs de FYGO ?", ["list-timers"]),
]
PREF = ["GUIDE.md", "FAQ.md", "ADMINISTRATION.md", "CHANGELOG.md"]


def main() -> int:
    db = sqlite3.connect(f"file:{Config().db_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    rows = db.execute("SELECT c.id, c.text, d.name FROM kb_chunks c JOIN kb_docs d ON d.id=c.doc_id WHERE c.kb='fygo-docs'").fetchall()
    out, manque = [], []
    for i, (cat, q, keys) in enumerate(Q, 1):
        cands = [r for r in rows if has_keys(r["text"], keys)]
        cands.sort(key=lambda r: (PREF.index(r["name"]) if r["name"] in PREF else 9, r["id"]))
        if not cands:
            manque.append(q)
            continue
        out.append({"id": f"d-{i:02d}", "cat": cat, "q": q, "attendu": "repondre", "keys": keys, "oracle": [cands[0]["id"]],
                    "doc": cands[0]["name"], "base": "fygo-docs"})
    if manque:
        print("sans oracle :", *manque, sep="\n  ", file=sys.stderr)
        return 1
    json.dump({"version": 1, "date": "2026-11-25",
               "note": "Jeu INDÉPENDANT n° fygo-docs-20 (mission V0.20, chantier B) : 20 questions sur l'utilisation et l'administration "
                       "de FYGO, surtout V0.13 à V0.20 ; clés vérifiées par programme dans les extraits oracles de la NOUVELLE "
                       "indexation de fygo-docs (evals/construire_fygo_docs_20.py) ; gelé avant toute mesure.",
               "questions": out}, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
