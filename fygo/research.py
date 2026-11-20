"""Recherche documentaire en plusieurs étapes (mission V0.11, chantier RAG) — PROTOTYPE, désactivé par défaut.

Problèmes visés (mesurés sur les jeux 3 à 5) : le modèle cherche dans une seule base et passe à côté de l'extrait ; une
question à deux volets n'est cherchée qu'à moitié ; une absence d'extrait est confondue avec une absence d'information ;
deux sources qui divergent (article ancien, note de version récente) ne sont pas signalées.

Principe, déterministe et traçable :
  1. la question est découpée en sous-questions (celles que donne le modèle, sinon un découpage simple sur « et d'après… ») ;
  2. chaque sous-question est cherchée dans TOUTES les bases que le rôle peut lire (jamais au-delà : liste fournie par
     l'appelant, contrôlée côté serveur) ;
  3. si le meilleur extrait reste sous le seuil de pertinence du reclassement, une reformulation est essayée (requête
     doublée en anglais, puis mots-clés seuls) tant que le BUDGET de recherches n'est pas épuisé ;
  4. chaque sous-question reçoit un statut explicite : « preuve trouvée », « preuve insuffisante » (recherche faite, rien
     de pertinent) ou « recherche en échec » (erreur technique : ce n'est PAS une absence d'information) ;
  5. quand les extraits retenus viennent de plusieurs documents, leurs dates sont données pour permettre de signaler une
     divergence et la source la plus récente.
Le résultat garde la trace de chaque recherche (requête, bases, meilleur score, durée).
"""
from __future__ import annotations

import re
import time
from datetime import datetime

MIN_SCORE = 0.5            # même seuil que l'élargissement V0.10 (étalonné sur le jeu de développement, pas de validation)
BUDGET = 6                 # recherches au plus pour une question
PER_SUB = 3                # extraits retenus par sous-question
STOP = {"quel", "quelle", "quels", "quelles", "est", "sont", "le", "la", "les", "de", "des", "du", "un", "une", "et", "dans",
        "pour", "par", "sur", "avec", "que", "qui", "quoi", "comment", "pourquoi", "combien", "selon", "après", "d'après",
        "il", "elle", "on", "en", "au", "aux", "ce", "cette", "ces", "se", "ne", "pas", "plus", "faut", "fait", "the", "of", "a"}
SPLIT = re.compile(r",?\s+et\s+(?=(?:d['’]après|selon|dans|quel(?:le)?s?|comment|combien|pourquoi|que|qu['’])\b)", re.I)
DATE_IN_NAME = re.compile(r"(20\d\d)-(\d\d)-(\d\d)")


def split_question(q: str) -> list[str]:
    """Découpage simple d'une question à plusieurs volets ; une question simple reste entière."""
    parts = [p.strip(" ,;?") for p in SPLIT.split(q or "") if p and p.strip(" ,;?")]
    return [p + " ?" for p in parts] if len(parts) > 1 else [(q or "").strip()]


def keywords(q: str) -> str:
    words = [w for w in re.findall(r"[\w.\-/()?>]+", q or "") if w.lower().strip("?") not in STOP and len(w) > 1]
    return " ".join(words[:12])


def doc_date(hit: dict, store=None) -> str:
    """Date d'un document : celle de son nom (notes de veille « 2026-11-17-… »), sinon sa date d'indexation."""
    m = DATE_IN_NAME.search(hit.get("name") or "")
    if m:
        return "-".join(m.groups())
    if store is not None and hit.get("doc_id") is not None:
        rows = store.rows("SELECT ts FROM kb_docs WHERE id=?", (hit["doc_id"],))
        if rows:
            return datetime.fromtimestamp(rows[0]["ts"]).strftime("%Y-%m-%d") + " (indexation)"
    return "inconnue"


def score(h: dict) -> float:
    return float(h.get("rerank") if h.get("rerank") is not None else 0.0)


def research(knowledge, question: str, allowed: list[str], subs: list[str] | None = None, budget: int = BUDGET,
             min_score: float = MIN_SCORE, per_sub: int = PER_SUB) -> dict:
    """Recherche en plusieurs étapes dans les bases `allowed` (déjà filtrées par les droits du rôle)."""
    if not allowed:
        return {"status": "aucune base", "subs": [], "trace": [], "budget": budget, "used": 0}
    subs = [s.strip() for s in (subs or []) if isinstance(s, str) and s.strip()][:4] or split_question(question)
    kbs = knowledge.auto_names(allowed) or list(allowed)
    trace, used, out = [], 0, []
    for sq in subs:
        attempts = [("telle quelle", sq, False), ("doublée en anglais", sq, True), ("mots-clés", keywords(sq), False)]
        best, status, err = [], "preuve insuffisante", None
        for how, query, bil in attempts:
            if used >= budget:
                break
            if not query.strip() or (how == "mots-clés" and query.strip() == sq.strip()):
                continue
            used += 1
            t0 = time.time()
            try:
                r = knowledge.search(query, kbs, k=5, bilingual=bil)
            except Exception as e:                   # l'échec technique n'est pas une absence d'information
                err = f"{type(e).__name__}: {str(e)[:160]}"
                trace.append({"sub": sq, "how": how, "query": query, "kbs": kbs, "error": err, "ms": round((time.time() - t0) * 1000)})
                continue
            hits = r["hits"]
            partial = "embed_ms" not in r.get("timings", {}) or not r.get("timings", {}).get("reranked", False)
            top = max([score(h) for h in hits] or [0.0])
            trace.append({"sub": sq, "how": how, "query": query, "kbs": kbs, "top": round(top, 3), "n": len(hits),
                          "partial": partial, "ms": round((time.time() - t0) * 1000)})
            seen = {h["id"] for h in best}
            best = sorted(best + [h for h in hits if h["id"] not in seen], key=lambda h: -score(h))
            if top >= min_score:
                status, err = "preuve trouvée", None
                break
            if partial:
                err = "recherche partielle (sémantique ou reclassement indisponible)"
        if err and status != "preuve trouvée" and not any(score(h) > 0 for h in best):
            status = "recherche en échec"
        keep = [h for h in best if score(h) >= min_score][:per_sub] if status == "preuve trouvée" else best[:2]
        out.append({"sub": sq, "status": status, "error": err, "hits": keep})
    docs = {}
    for s in out:
        if s["status"] == "preuve trouvée":
            for h in s["hits"]:
                docs.setdefault((h["kb"], h["name"]), doc_date(h, getattr(knowledge, "store", None)))
    overall = ("preuve trouvée" if all(s["status"] == "preuve trouvée" for s in out) else
               "recherche en échec" if any(s["status"] == "recherche en échec" for s in out) else "preuve partielle"
               if any(s["status"] == "preuve trouvée" for s in out) else "preuve insuffisante")
    return {"status": overall, "subs": out, "trace": trace, "budget": budget, "used": used,
            "documents": [{"kb": k, "doc": d, "date": v} for (k, d), v in docs.items()]}


def render(res: dict, untrusted: str = "") -> str:
    """Texte rendu au modèle : statut par sous-question, extraits avec renvoi exact, consignes de prudence, trace."""
    if res["status"] == "aucune base":
        return "(aucune base de connaissances accessible)"
    lines = [f"RECHERCHE EN PLUSIEURS ÉTAPES — {res['used']} recherche(s) sur un budget de {res['budget']} ; statut global : "
             f"{res['status'].upper()}."]
    for i, s in enumerate(res["subs"], 1):
        lines.append(f"\n## Volet {i} : {s['sub']}\n→ {s['status'].upper()}"
                     + (f" ({s['error']})" if s.get("error") and s["status"] != "preuve trouvée" else ""))
        if s["status"] == "preuve trouvée":
            for h in s["hits"]:
                lines.append(f"{h['cite']}{' (' + h['section'] + ')' if h.get('section') else ''}\n{h['text'][:1400]}")
        elif s["status"] == "preuve insuffisante":
            lines.append("Aucun extrait assez pertinent dans les bases autorisées après reformulation. Réponds que les documents "
                         "ne contiennent pas cette information (ne la tire pas de ta mémoire comme si elle venait des documents).")
        else:
            lines.append("La recherche a échoué pour une raison technique : dis-le, sans conclure que l'information n'existe pas.")
    if len(res.get("documents") or []) > 1:
        lines.append("\nDocuments retenus et leur date : " + " ; ".join(f"{d['doc']} ({d['kb']}) : {d['date']}" for d in res["documents"])
                     + ". Si ces sources donnent des valeurs différentes pour la même chose, donne les deux avec leur renvoi et "
                       "signale laquelle est la plus récente.")
    lines.append("\nTrace : " + " | ".join(f"{t['how']} « {t['query'][:60]} » → " + (f"erreur {t['error'][:40]}" if t.get("error") else f"{t['top']}")
                                           for t in res["trace"]))
    return (untrusted or "") + "\n".join(lines)
