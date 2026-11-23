"""Lot E — pages et API du dashboard : /dashboard/veille, /dashboard/innovations, /dashboard/optimisation,
/dashboard/inventaire, /dashboard/bancs ; /api/intel/*.

Écritures (POST) : JSON obligatoire (les navigateurs ne l'envoient d'une autre origine qu'après une pré-vérification CORS
que ce serveur n'accorde pas) et, si l'en-tête Origin est présent, origine locale du dashboard. Aucune écriture ne
modifie un service, n'installe ni ne télécharge : statuts, pondérations, lancement d'une collecte ou d'un banc.
"""
from __future__ import annotations

import json
import threading
import time
from urllib.parse import urlsplit

from ..config import ROOT
from .core import CRITERIA, DEFAULT_WEIGHTS, PHASES, Intel
from .sources import KINDS

PAGES = {"veille": ("actualite", "publication"), "innovations": ("innovation", "version", "modele")}
ITEM_STATUS = ("nouveau", "lu", "intéressant", "ignoré", "à analyser")
RECO_STATUS = ("proposée", "à évaluer", "adoptée", "rejetée", "reportée")
_lock = threading.Lock()
_intel: dict = {}
_jobs: dict = {}


def intel(system) -> Intel:
    with _lock:
        if "i" not in _intel:
            _intel["i"] = Intel(system)
        return _intel["i"]


def page() -> str:
    return (ROOT / "fygo" / "intel" / "intel.html").read_text()


def _job(name: str, fn) -> dict:
    """Une seule tâche de chaque sorte à la fois dans le processus ; le verrou de fichier protège aussi de la minuterie."""
    with _lock:
        j = _jobs.get(name)
        if j and j["thread"].is_alive():
            return {"accepte": False, "raison": "déjà en cours", "depuis": j["debut"]}

        def target():
            try:
                _jobs[name]["resultat"] = fn()
            except Exception as e:
                _jobs[name]["resultat"] = {"etat": "erreur", "erreur": f"{type(e).__name__}: {str(e)[:200]}"}
        t = threading.Thread(target=target, daemon=True)
        _jobs[name] = {"thread": t, "debut": time.time(), "resultat": None}
        t.start()
        return {"accepte": True}


def jobs() -> dict:
    return {k: {"en_cours": v["thread"].is_alive(), "debut": v["debut"], "resultat": v["resultat"]} for k, v in _jobs.items()}


def items(it: Intel, q: dict) -> dict:
    p = q.get("page", ["veille"])[0]
    kinds = PAGES.get(p, PAGES["veille"])
    where, args = [f"kind IN ({','.join('?' * len(kinds))})"], list(kinds)
    st = q.get("status", ["actifs"])[0]
    if st == "actifs":
        where.append("status != 'ignoré'")
    elif st != "tous":
        where.append("status = ?")
        args.append(st)
    if q.get("kind", [""])[0] in KINDS:
        where.append("kind = ?")
        args.append(q["kind"][0])
    if q.get("domain", [""])[0]:
        where.append("domains LIKE ?")
        args.append(f'%"{q["domain"][0]}"%')
    if q.get("q", [""])[0]:
        where.append("(title LIKE ? OR summary LIKE ? OR summary_fr LIKE ?)")
        args += [f"%{q['q'][0]}%"] * 3
    days = float(q.get("days", ["7"])[0] or 0)
    if days:
        where.append("first_seen > ?")
        args.append(time.time() - days * 86400)
    order = {"interet": "interest DESC", "date": "COALESCE(NULLIF(published,''), datetime(first_seen,'unixepoch')) DESC"}.get(q.get("sort", ["interet"])[0], "interest DESC")
    lim = min(int(q.get("limit", ["60"])[0]), 300)
    sql = " AND ".join(where)
    rows = it.db.rows(f"SELECT id, uid, kind, source, title, url, summary, summary_fr, published, first_seen, seen, domains, data, status, "
                      f"interest, interest_parts FROM items WHERE {sql} ORDER BY {order} LIMIT ?", (*args, lim))
    total = it.db.one(f"SELECT COUNT(*) AS n FROM items WHERE {sql}", tuple(args))["n"]
    doms = {}
    for r in it.db.rows(f"SELECT domains FROM items WHERE kind IN ({','.join('?' * len(kinds))}) AND first_seen > ?", (*kinds, time.time() - (days or 3650) * 86400)):
        for d in r["domains"]:
            doms[d] = doms.get(d, 0) + 1
    for r in rows:
        r["summary"] = r["summary"][:600]
        r["recos"] = it.db.rows("SELECT id, title, score, status FROM recos WHERE item_uid=?", (r["uid"],))
    return {"page": p, "total": total, "items": rows, "domaines": sorted(doms.items(), key=lambda x: -x[1]), "types": {k: KINDS[k] for k in kinds}}


def summary(system, it: Intel) -> dict:
    day0 = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    last = it.db.one("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
    prev = it.db.one("SELECT started FROM runs WHERE status IN ('terminé','partiel') ORDER BY id DESC LIMIT 1 OFFSET 1")
    since = prev["started"] if prev else day0
    count = lambda kinds, t: it.db.one(f"SELECT COUNT(*) AS n FROM items WHERE kind IN ({','.join('?' * len(kinds))}) AND first_seen > ?", (*kinds, t))["n"]
    src = it.db.rows("SELECT * FROM sources ORDER BY name")
    return {"derniere_execution": last, "occupation": it.busy(), "taches": jobs(), "minuterie": timer_state(),
            "nouveaux": {p: count(k, since) for p, k in PAGES.items()}, "depuis": since,
            "total": {p: count(k, 0) for p, k in PAGES.items()},
            "a_lire": it.db.one("SELECT COUNT(*) AS n FROM items WHERE status='à analyser'")["n"],
            "interessants": it.db.one("SELECT COUNT(*) AS n FROM items WHERE status='intéressant'")["n"],
            "recos": it.db.rows("SELECT status, COUNT(*) AS n FROM recos GROUP BY status"),
            "top_reco": it.db.rows("SELECT id, title, score, coverage FROM recos WHERE status IN ('proposée','à évaluer') ORDER BY score DESC LIMIT 3"),
            "sources": {"total": len(src), "en_erreur": [s for s in src if s["last_error_ts"] and (s["last_ok"] or 0) < s["last_error_ts"]]},
            "inventaire": it.db.one("SELECT id, ts, sha, json_array_length(changes) AS changements FROM inventory ORDER BY id DESC LIMIT 1"),
            "dernier_banc": it.db.one("SELECT id, ts, model, label, status, results FROM benches ORDER BY id DESC LIMIT 1"),
            "base": _base_info(system),
            "assistant": system.cfg.get("intel.assistant_url", "http://127.0.0.1:8092")}


def _base_info(system) -> dict | None:
    """État de la base veille-ia (documents, extraits, dernière mise à jour) ; None si elle n'existe pas."""
    try:
        i = system.knowledge.info("veille-ia")
        return {"documents": i["docs"], "extraits": i["chunks"], "vectorises": i["embedded"], "maj": i["updated"],
                "hors_choix_auto": "veille-ia" in (system.cfg.get("knowledge.auto_exclude", []) or [])}
    except Exception:
        return None


def timer_state() -> dict:
    import subprocess
    try:
        res = {}
        for unit in ("fygo-intel-collect.timer", "fygo-intel-synthesis.timer"):
            out = subprocess.run(["systemctl", "--user", "show", unit, "-p", "ActiveState", "-p", "NextElapseUSecRealtime",
                                  "-p", "LastTriggerUSec"], capture_output=True, text=True, timeout=5).stdout
            res[unit.split("-")[2].split(".")[0]] = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
        return res
    except (OSError, subprocess.TimeoutExpired):
        return {}


def inventory(it: Intel, q: dict) -> dict:
    lst = it.db.rows("SELECT id, ts, sha, json_array_length(changes) AS changements FROM inventory ORDER BY id DESC LIMIT 60")
    want = int(q.get("id", [lst[0]["id"] if lst else 0])[0] or 0)
    cur = it.db.one("SELECT * FROM inventory WHERE id=?", (want,))
    return {"liste": lst, "courant": cur}


def handle_get(system, path: str, q: dict):
    it = intel(system)
    if path == "/api/intel/summary":
        return 200, summary(system, it)
    if path == "/api/intel/items":
        return 200, items(it, q)
    if path == "/api/intel/recos":
        st = q.get("status", ["ouvertes"])[0]
        cond = "status IN ('proposée','à évaluer')" if st == "ouvertes" else "1" if st == "toutes" else "status = ?"
        rows = it.db.rows(f"SELECT * FROM recos WHERE {cond} ORDER BY score DESC", () if st in ("ouvertes", "toutes") else (st,))
        for r in rows:
            r["item"] = it.db.one("SELECT id, title, url, source, published, kind FROM items WHERE uid=?", (r["item_uid"],)) if r["item_uid"] else None
        return 200, {"recos": rows, "poids": it.weights(), "criteres": CRITERIA, "defaut": DEFAULT_WEIGHTS,
                     "historique": it.db.rows("SELECT id, title, status, status_ts FROM recos WHERE status NOT IN ('proposée') ORDER BY COALESCE(status_ts, updated) DESC LIMIT 40")}
    if path == "/api/intel/inventory":
        return 200, inventory(it, q)
    if path == "/api/intel/runs":
        return 200, {"runs": it.db.rows("SELECT id, day, started, ended, status, trigger, phases, errors FROM runs ORDER BY id DESC LIMIT 30"),
                     "sources": it.db.rows("SELECT * FROM sources ORDER BY name"),
                     "journal": it.db.rows("SELECT * FROM journal WHERE kind LIKE 'erreur%' ORDER BY id DESC LIMIT 50"),
                     "synthese": (it.db.one("SELECT synthesis FROM runs WHERE synthesis!='' ORDER BY id DESC LIMIT 1") or {}).get("synthesis", "")}
    if path == "/api/intel/benches":
        return 200, {"benches": it.db.rows("SELECT * FROM benches ORDER BY id DESC LIMIT 40"),
                     "modeles": [n for n, m in system.cfg.models().items() if m.file and "chat" in (m.capabilities or [])]}
    if path == "/api/intel/compare":
        from .bench import compare
        try:
            return 200, compare(it, int(q.get("a", ["0"])[0]), int(q.get("b", ["0"])[0]))
        except (KeyError, ValueError):
            return 404, {"error": "banc inconnu"}
    if path == "/api/intel/fiches":                     # centre d'innovations : fiches décisionnelles, lecture seule (ADR-064)
        from .fiches import fiches
        return 200, fiches(it.db.path)
    if path == "/api/intel/settings":
        return 200, {"poids": it.weights(), "interets": it.interests(), "sources": it.sources(), "phases": PHASES}
    return 404, {"error": "introuvable"}


def handle_post(system, path: str, body: dict, origin: str | None, host_port: tuple):
    if origin and urlsplit(origin).netloc not in (f"127.0.0.1:{host_port[1]}", f"localhost:{host_port[1]}"):
        return 403, {"error": "origine refusée"}
    it = intel(system)
    if path == "/api/intel/item":
        st = body.get("status")
        if st not in ITEM_STATUS:
            return 400, {"error": "statut invalide"}
        n = it.db.execute("UPDATE items SET status=?, status_ts=? WHERE id=?", (st, time.time(), int(body["id"]))).rowcount
        it.db.log("statut_element", {"id": int(body["id"]), "statut": st})
        return (200, {"ok": True}) if n else (404, {"error": "élément inconnu"})
    if path == "/api/intel/reco":
        st = body.get("status")
        if st not in RECO_STATUS:
            return 400, {"error": "statut invalide"}
        n = it.db.execute("UPDATE recos SET status=?, status_ts=? WHERE id=?", (st, time.time(), int(body["id"]))).rowcount
        it.db.log("decision", {"reco": int(body["id"]), "statut": st, "note": str(body.get("note", ""))[:300]})
        return (200, {"ok": True}) if n else (404, {"error": "recommandation inconnue"})
    if path == "/api/intel/weights":
        try:
            w = DEFAULT_WEIGHTS if body.get("defaut") else body.get("poids") or {}
            return 200, {"poids": it.set_weights(dict(w))}
        except (ValueError, TypeError):
            return 400, {"error": "pondérations invalides"}
    if path == "/api/intel/run":
        phases = tuple(p for p in (body.get("phases") or PHASES) if p in PHASES)
        trigger = "reprise" if body.get("reprise") else "manuel"
        return 202, _job("execution", lambda: it.run(phases or PHASES, trigger, log=lambda m: None))
    if path == "/api/intel/bench":
        why = it.busy()
        if why:
            return 409, {"error": "occupé", "raisons": why}
        from .bench import PROFILES, run_bench
        model = body.get("model")
        profile = body.get("profile") if body.get("profile") in PROFILES else "rapide"
        reco = int(body["reco"]) if body.get("reco") else None
        return 202, _job("banc", lambda: run_bench(it, model=model, repeat=max(1, min(int(body.get("repeat", 3)), 5)),
                                                   label=str(body.get("label") or "dashboard")[:60], reco_id=reco,
                                                   profile=profile))
    return 404, {"error": "introuvable"}


# ---------- V0.13 — Observatoire IA (lecture seule ; la collecte se lance par `python3 -m fygo intel observatoire`)
def observatoire(system):
    from .observatoire import Observatoire
    db = intel(system).db                       # avant de prendre le verrou : intel() le prend aussi (verrou non réentrant)
    with _lock:
        if "o" not in _intel:
            _intel["o"] = Observatoire(db)
        return _intel["o"]


def obs_page() -> str:
    return (ROOT / "fygo" / "intel" / "observatoire.html").read_text()


def handle_obs_get(system, path: str, q: dict):
    from . import observatoire as ob
    o = observatoire(system)
    arg = lambda k, d="": (q.get(k, [d])[0] or d)[:200]
    if path == "/api/observatoire/resume":
        return 200, o.summary()
    if path == "/api/observatoire/github":
        return 200, {"depots": o.github(arg("domaine"), arg("categorie"), arg("utile") == "1"), "domaines": list(ob.GH_DOMAINS),
                     "interets_fygo": ob.FYGO_INTERESTS}
    if path == "/api/observatoire/modeles":
        return 200, o.models(arg("fournisseur"), arg("type"), arg("produit"), arg("statut"), arg("q"), arg("hors_sujet") == "1", arg("categorie"))
    if path == "/api/observatoire/benchmarks":
        return 200, {"registre": ob.BENCHMARKS, "usages": ob.USAGES, "dimensions": ob.DIMENSIONS, "classement": o.ranking(arg("usage", "code"))}
    if path == "/api/observatoire/tarifs":
        return 200, {"api": o.prices(arg("fournisseur"), arg("q")), "abonnements": o.subscriptions(),
                     "local": o.local_measures(), "reference": {**ob.REFERENCE_SCENARIO, "modeles": ob.REFERENCE_MODELES},
                     "officiels": {p["nom"]: v for p in ob.PROVIDERS for k, v in p["pages"].items() if k.startswith("tarif")}}
    if path == "/api/observatoire/sources":
        from .audit import audit
        return 200, audit(o.db)
    if path == "/api/observatoire/qualite":                      # V0.19 : audit chiffré de la qualité des données (lecture seule)
        from .obs_audit import audit_db
        with o.db._lock:
            return 200, audit_db(o.db.db, o.clock())
    if path == "/api/observatoire/pistes":
        return 200, o.pistes()
    if path == "/api/observatoire/tendances":                    # V0.17
        return 200, o.github_trends(arg("domaine"))
    if path == "/api/observatoire/matrice":
        return 200, o.matrix()
    if path == "/api/observatoire/comparer":
        return 200, o.compare(arg("q"))
    if path == "/api/observatoire/recommandations":
        return 200, o.recommendations()
    if path == "/api/observatoire/controle":
        return 200, o.controle()
    if path == "/api/observatoire/historique":
        sec, key = arg("section"), arg("cle")
        if sec not in ob.SECTIONS or not key:
            return 400, {"error": "section ou clé invalide"}
        return 200, {"section": sec, "cle": key, "versions": o.history(sec, key)}
    if path == "/api/observatoire/simulateur":
        try:
            num = lambda k, d: float(arg(k, str(d)))
            rows = o.latest("tarifs", arg("modele"))
            if not rows:
                return 404, {"error": "modèle inconnu"}
            return 200, {"modele": rows[0]["key"], "prix": {k: rows[0]["data"].get(k) for k in ("entree", "sortie", "cache_lecture", "devise")},
                         **ob.simulate(rows[0]["data"], num("requetes", 1000), num("jetons_entree", 2000), num("jetons_sortie", 500),
                                       num("part_cache", 0))}
        except ValueError:
            return 400, {"error": "paramètres numériques invalides"}
    return 404, {"error": "introuvable"}
