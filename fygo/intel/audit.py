"""Audit des sources de la veille et de l'Observatoire (V0.14) : chaque source en échec est classée en panne temporaire,
limitation de débit, changement de format, source supprimée ou déplacée, problème réseau ou accès refusé, à partir du
dernier message d'erreur et de l'historique du journal. Lecture seule : aucun accès réseau, rien n'est modifié.

Les dernières données valides restent en base : l'audit indique leur ancienneté (date du dernier succès)."""
from __future__ import annotations

import json
import re
import time

DAY = 86400.0
# (catégorie, motif sur le message d'erreur, explication, action recommandée) — premier motif qui correspond
CLASSES = [
    ("limitation de débit", r"\b429\b|rate limit|quota|too many requests|403 pour api\.github\.com/search",
     "la source limite le nombre de requêtes (sans jeton ou à cadence trop élevée)", "espacer les requêtes ou ajouter un jeton (décision)"),
    ("source supprimée ou déplacée", r"\b(404|410)\b|not found|gone",
     "l'adresse ne répond plus : page supprimée ou déplacée", "rechercher la nouvelle adresse officielle puis corriger la configuration"),
    ("changement de format", r"ParseError|not well-formed|JSONDecodeError|Expecting (value|property)|JSON illisible|"
     r"no element found|syntax error|format|KeyError|TypeError",
     "la réponse n'a plus la forme attendue (page HTML au lieu du flux, JSON modifié ou tronqué)",
     "relire la réponse brute ; si elle est valide aujourd'hui, c'était une réponse ponctuellement altérée"),
    ("panne temporaire", r"timed? ?out|Timeout|\b5\d\d\b|temporarily|Service Unavailable|incomplète|IncompleteRead|RemoteDisconnected",
     "la source n'a pas répondu à temps ou a renvoyé une erreur serveur", "aucune action si elle se rétablit à la collecte suivante"),
    ("problème réseau", r"URLError|Name or service not known|Temporary failure in name resolution|Connection refused|"
     r"Network is unreachable|ProxyError|Tunnel connection failed|SSL|certificate|hôte non approuvé",
     "la connexion n'a pas pu être établie (réseau local, DNS, proxy ou bac à sable)", "vérifier le réseau de la machine avant la source"),
    ("accès refusé", r"\b(401|403)\b|Forbidden|Unauthorized",
     "la source refuse l'accès sans authentification", "vérifier les conditions d'accès publiques"),
]


def classify(err: str) -> dict:
    for cat, rx, why, action in CLASSES:
        if re.search(rx, err or "", re.I):
            return {"categorie": cat, "explication": why, "action": action}
    return {"categorie": "indéterminée", "explication": "message d'erreur non reconnu", "action": "lire le journal de la source"}


def family(name: str) -> str:
    if name.startswith("obs:"):
        return "observatoire:" + name.split(":")[1]
    return "veille:" + name.split(":")[0]


def audit(db, now: float | None = None, days: int = 7) -> dict:
    now = now or time.time()
    since = now - days * DAY
    fails: dict[str, list] = {}
    for r in db.rows("SELECT ts, data FROM journal WHERE kind='erreur_source' AND ts>? ORDER BY ts", (since,)):
        d = r["data"] if isinstance(r["data"], dict) else json.loads(r["data"] or "{}")
        fails.setdefault(d.get("source", "?"), []).append((r["ts"], d.get("erreur", "")))
    out = []
    for s in db.rows("SELECT * FROM sources ORDER BY name"):
        ok, ets = s["last_ok"] or 0, s["last_error_ts"] or 0
        hist = fails.get(s["name"], [])
        failing = ets > ok
        row = {"nom": s["name"], "famille": family(s["name"]), "en_echec": failing,
               "dernier_succes": ok or None, "anciennete_donnees_j": round((now - ok) / DAY, 1) if ok else None,
               "echecs_periode": len(hist), "derniere_erreur": (s["last_error"] or "")[:200] if failing else "",
               "erreur_depuis": ets if failing else None}
        if failing:
            row.update(classify(s["last_error"] or ""))
            row["gravite"] = ("jamais réussie" if not ok else "durable" if now - ok > 3 * DAY else "récente")
            row["donnees"] = ("aucune donnée valide" if not ok else
                              f"dernières données valides conservées, du {time.strftime('%d/%m/%Y %H:%M', time.localtime(ok))}")
        elif hist:
            row.update(classify(hist[-1][1]))
            row["gravite"] = "rétablie"
            row["donnees"] = "à jour"
        else:
            row["gravite"] = "fiable"
        out.append(row)
    cats: dict[str, int] = {}
    for r in out:
        if r["en_echec"]:
            cats[r["categorie"]] = cats.get(r["categorie"], 0) + 1
    fam: dict[str, dict] = {}
    for r in out:
        f = fam.setdefault(r["famille"], {"sources": 0, "en_echec": 0, "retablies": 0})
        f["sources"] += 1
        f["en_echec"] += r["en_echec"]
        f["retablies"] += r["gravite"] == "rétablie"
    return {"genere": now, "periode_jours": days, "sources": len(out), "en_echec": sum(r["en_echec"] for r in out),
            "par_categorie": cats, "par_famille": fam, "detail": out,
            "note": "Classement d'après le dernier message d'erreur ; une source rétablie à la collecte suivante était en panne passagère."}
