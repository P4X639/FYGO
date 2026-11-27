"""V0.28 (A5) — signalement d'anomalie par l'utilisateur, sans contenu de conversation.

Un signalement est un évènement `signalement` du journal : date, origine (chat ou portail), compte (étiquette, jamais le
courriel), version de FYGO et la courte description que l'utilisateur a lui-même écrite (500 caractères au plus). Ni la
conversation, ni les documents, ni les réponses du modèle ne sont enregistrés. Lecture : page Signalements (Surveillance),
`GET /api/signalements` (permission `supervision.lire`).
"""
from __future__ import annotations

import re
import time

KIND = "signalement"
MAX = 500
COMMAND = re.compile(r"^\s*/signaler\b\s*(.*)$", re.I | re.S)


def wanted(text: str) -> bool:
    return bool(COMMAND.match(text or ""))


def propre(texte: str) -> str:
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(texte or "")).strip()
    return t[:MAX]


def enregistrer(store, description: str, origine: str, par: str, page: str = "") -> dict:
    from .version import info
    try:
        i = info()
        ver = " ".join(str(x) for x in (i.get("production_tag") or i.get("stable_tag"), str(i.get("commit") or "")[:10]) if x)
    except Exception:
        ver = ""
    data = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "origine": origine if origine in ("chat", "portail") else "autre",
            "par": str(par or "")[:60], "version": str(ver)[:40], "description": propre(description)}
    if page:
        data["page"] = re.sub(r"[^A-Za-z0-9/_.#-]", "", str(page))[:80]
    data["id"] = store.event(KIND, data, actor=data["origine"])
    return data


def liste(store, n: int = 100) -> dict:
    import json
    rows = store.rows("SELECT id, data FROM events WHERE kind=? ORDER BY id DESC LIMIT ?", (KIND, max(1, min(int(n), 500))))
    out = []
    for r in rows:
        try:
            d = json.loads(r["data"])
        except ValueError:
            continue
        out.append({k: d.get(k) for k in ("date", "origine", "par", "version", "description", "page")} | {"id": r["id"]})
    total = store.rows("SELECT COUNT(*) AS n FROM events WHERE kind=?", (KIND,))[0]["n"]
    return {"total": total, "signalements": out}


def reponse_chat(adapter, text: str) -> str:
    """Réponse à `/signaler …` dans FYGO Chat."""
    desc = propre(COMMAND.match(text or "").group(1))
    if not desc:
        return ("Pour signaler un problème, écrivez `/signaler` suivi d'une courte description, par exemple : "
                "« /signaler le fichier Excel ne s'ouvre pas ». Seul ce texte est enregistré, avec la date ; "
                "la conversation n'est pas transmise.")
    d = enregistrer(adapter.system.store, desc, "chat", adapter.who().tag)
    return (f"Merci, votre signalement n° {d['id']} est enregistré ({d['date']}). Seuls la date, votre description et la "
            "version de FYGO sont conservés ; la conversation n'est pas transmise. L'administrateur le verra dans la "
            "page Signalements du portail.")
