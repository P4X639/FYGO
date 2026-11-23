"""FYGO Surveillance (V0.18) : centre de surveillance local, léger, persistant et indépendant de Claude Code.

- collector.py : un passage du collecteur (services, minuteurs, ressources, modèles, RAG, Observatoire, missions,
  sécurité et sauvegardes, journaux) → mesures, contrôles, incidents dédupliqués, événements regroupés, corrélations ;
- store.py : var/surveillance.db et sa rétention ; redact.py : expurgation des secrets ;
- api.py : consultation en lecture seule (/api/surveillance/*) ; page : fygo/surveillance.html (/surveillance).

CLI : python3 -m fygo surveillance collecte | etat | incidents | integrite DOSSIER | notifier --essai | purge
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path


def db_path(cfg) -> Path:
    p = cfg.get("surveillance.base")
    return Path(p).expanduser() if p else cfg.data_dir / "surveillance.db"


def add_parser(sub) -> None:
    p = sub.add_parser("surveillance", help="centre de surveillance : collecte (un passage), etat, incidents, integrite DOSSIER, "
                                            "notifier --essai, purge — sans LLM, lecture seule de la production")
    p.add_argument("action", choices=["collecte", "etat", "incidents", "integrite", "notifier", "purge"])
    p.add_argument("dossier", nargs="?", help="integrite : dossier ~/backups/fygo-full-… à vérifier")
    p.add_argument("--base", help="chemin de surveillance.db (défaut : var/surveillance.db)")
    p.add_argument("--essai", action="store_true", help="notifier : affiche le message sans rien envoyer")


def cli(a) -> int:
    from ..config import Config
    from .collector import Collector, notification_text, settings
    from .api import View
    from .store import SurvDB
    cfg = Config()
    path = Path(a.base).expanduser() if a.base else db_path(cfg)
    s = settings(cfg.get)
    if a.action == "collecte":
        db = SurvDB(path)
        r = Collector(cfg, db).run()
        print(json.dumps(r, ensure_ascii=False, default=str))
        return 0
    if a.action == "purge":
        db = SurvDB(path)
        print(json.dumps(db.purge(time.time(), s["retention"]), ensure_ascii=False))
        return 0
    if a.action == "integrite":
        if not a.dossier:
            print("dossier requis : python3 -m fygo surveillance integrite ~/backups/fygo-full-…", file=sys.stderr)
            return 2
        root = Path(__file__).resolve().parents[2]
        t0 = time.time()
        p = subprocess.run([sys.executable, "-I", str(root / "scripts" / "fygo-snapshot.py"), "--verify", a.dossier],
                           capture_output=True, text=True, timeout=900)
        lines = [l for l in (p.stdout + "\n" + p.stderr).splitlines() if l.strip()]
        last = lines[-1] if lines else ""                         # bilan « N/N — version » du script de vérification
        db = SurvDB(path)
        db.set_state("integrite", {"etat": "vérifiée" if p.returncode == 0 else "échec", "date": t0, "dossier": Path(a.dossier).name,
                                   "resultat": last[:200], "duree_s": round(time.time() - t0, 1)})
        db.commit()
        print(last)
        return p.returncode
    try:
        v = View(SurvDB(path, readonly=True), s["intervalle_s"])
    except FileNotFoundError:
        print("aucune mesure : lancer d'abord `python3 -m fygo surveillance collecte`", file=sys.stderr)
        return 1
    if a.action == "etat":
        o = v.overview()
        print(f"état global : {o['etat_global']} ({o['fraicheur']['etat']})")
        print(f"services actifs : {', '.join(o['services_actifs']) or 'aucun'} ; indisponibles : {', '.join(o['services_indisponibles']) or 'aucun'}")
        for i in o["incidents_ouverts"]:
            print(f"  [{i['niveau']}] n° {i['id']} depuis {time.strftime('%d/%m %H:%M', time.localtime(i['ouvert']))} : {i['titre']}")
        return 0 if o["etat_global"] in ("ok", "avertissement") else 1
    if a.action == "incidents":
        print(json.dumps(v.incidents(None, 50), ensure_ascii=False, default=str, indent=1))
        return 0
    if a.action == "notifier":
        todo = [i for i in v.incidents("ouvert") if not i.get("notifie")]
        n = s["ntfy"]
        for i in todo:
            print(notification_text(i))
        print(f"{len(todo)} message(s) ; ntfy {'actif' if n.get('actif') else 'INACTIF (accord du propriétaire requis)'} ; "
              f"{'aucun envoi (--essai)' if a.essai or not n.get('actif') else 'envoi au prochain passage du collecteur'}")
        return 0
    return 2
