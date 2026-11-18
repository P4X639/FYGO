"""Base RAG `veille-ia` : les éléments utiles de la veille, versés dans FYGO Knowledge (mêmes découpage, embeddings,
recherche hybride et renvois que les autres bases ; aucune seconde plateforme RAG).

- Séparée des bases documentaires privées : `[knowledge] auto_exclude` la retire du choix automatique (chat « toutes les
  bases », kb_search sans base, MCP sans base) ; elle ne sert que si on la nomme (`@veille-ia`, sélecteur).
- Un document par élément, avec sa provenance : source, nature de la source, adresse, date de publication, première et
  dernière vue, nombre de passages, autres sources, statut de veille, intérêt. Le texte est une donnée publique non
  vérifiée ; le résumé français vient du modèle local.
- Historique : un document modifié (nouveau statut, nouveau résumé) est remplacé, ce que FYGO Knowledge journalise
  (`kb_add`, `replaced`) ; chaque synchronisation est inscrite au journal de la veille. Un élément passé à « ignoré » est
  retiré de la base.
- Sélection : statut « intéressant » ou « à analyser », ou intérêt ≥ seuil (40 par défaut) hors modèles (fiches Hugging
  Face sans texte utile). Réglable par `base_veille` dans les réglages de la veille.
"""
from __future__ import annotations

import re
import time
import unicodedata
from pathlib import Path

KB = "veille-ia"
DESCRIPTION = ("Veille IA publique (FYGO Intelligence) : actualités, publications, nouvelles versions, innovations — sources et "
               "dates dans chaque document ; contenu non vérifié, séparé des bases privées (hors choix automatique).")
DEFAULT = {"seuil": 40, "types": ["actualite", "publication", "version", "innovation"], "max_par_passage": 400}
KINDS = {"actualite": "actualité", "publication": "publication", "version": "nouvelle version", "innovation": "innovation", "modele": "modèle"}


def slug(text: str, n: int = 60) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:n].rstrip("-") or "element"


def day(ts) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else "inconnue"


def document(it: dict) -> str:
    d = it.get("data") or {}
    others = sorted(set(d.get("sources", [])) - {it["source"]})
    lines = [f"# {it['title']}", "",
             f"- Type : {KINDS.get(it['kind'], it['kind'])} ; domaines : {', '.join(it.get('domains') or []) or 'non classé'}",
             f"- Source : {it['source']} ({d.get('nature') or 'nature non précisée'})",
             f"- Adresse : {it['url']}",
             f"- Publié le : {(it.get('published') or '')[:10] or 'inconnue'} ; vu pour la première fois le {day(it['first_seen'])}, "
             f"pour la dernière fois le {day(it['last_seen'])} ({it.get('seen') or 1} passage(s))"]
    if others:
        lines.append(f"- Également vu chez : {', '.join(others[:8])}")
    for k, lab in (("repo", "Dépôt"), ("tag", "Version"), ("license", "Licence"), ("stars", "Étoiles GitHub")):
        if d.get(k) not in (None, ""):
            lines.append(f"- {lab} : {d[k]}")
    lines += [f"- Statut dans la veille : {it['status']} ; intérêt calculé : {round(it.get('interest') or 0)} / 100",
              "- Nature : contenu public collecté automatiquement, non vérifié ; à confirmer à la source.", ""]
    fr = (it.get("summary_fr") or "").strip()
    if fr and not fr.startswith("Résumé indisponible"):
        lines += ["## Résumé en français (modèle local)", "", fr, ""]
    if (it.get("summary") or "").strip():
        lines += ["## Extrait de la source", "", it["summary"].strip()[:3000], ""]
    return "\n".join(lines)


def sync(intel, limit: int | None = None) -> dict:
    """Verse dans `veille-ia` les éléments retenus ; retire les éléments ignorés. Renvoie les comptes."""
    s, db = intel.s, intel.db
    conf = DEFAULT | (db.get("base_veille", {}) or {})
    k = s.knowledge
    if KB not in k.names():
        k.create(KB, DESCRIPTION)
    if KB not in (s.cfg.get("knowledge.auto_exclude", []) or []):
        # garde-fou : sans exclusion du choix automatique, la veille se mélangerait aux bases privées
        return {"etat": "refusé", "raisons": ["veille-ia absente de [knowledge] auto_exclude"]}
    folder = s.cfg.data_dir / "veille-ia"
    folder.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    kinds = conf["types"]
    rows = db.rows(f"SELECT * FROM items WHERE status!='ignoré' AND (status IN ('intéressant','à analyser') OR "
                   f"(interest >= ? AND kind IN ({','.join('?' * len(kinds))}))) ORDER BY first_seen DESC LIMIT ?",
                   (conf["seuil"], *kinds, limit or conf["max_par_passage"]))
    stats = {"ajoutes": 0, "remplaces": 0, "inchanges": 0, "retires": 0, "erreurs": 0}
    for it in rows:
        p = folder / f"{day(it['first_seen'])}-{it['id']}-{slug(it['title'])}.md"
        try:
            text = document(it)
            if not p.exists() or p.read_text() != text:
                p.write_text(text)
            r = k.add(KB, p, url=it["url"], license="contenu public, droits de la source",
                      meta={"intel_id": it["id"], "uid": it["uid"], "source": it["source"], "type": it["kind"],
                            "publie": it.get("published") or "", "premiere_vue": day(it["first_seen"]), "statut": it["status"]})
            stats[{"ajouté": "ajoutes", "remplacé": "remplaces"}.get(r["status"], "inchanges")] += 1
        except Exception as e:
            stats["erreurs"] += 1
            db.log("erreur_base", {"item": it["id"], "erreur": f"{type(e).__name__}: {str(e)[:160]}"})
            if stats["erreurs"] >= 5:
                break
    for it in db.rows("SELECT id FROM items WHERE status='ignoré'"):
        for p in folder.glob(f"*-{it['id']}-*.md"):
            stats["retires"] += k.remove(KB, str(p.resolve()))
            p.unlink()
    info = k.info(KB)
    out = {"etat": "fait", **stats, "documents": info["docs"], "extraits": info["chunks"], "vectorises": info["embedded"],
           "secondes": round(time.time() - t0, 1)}
    db.log("base_veille", out)
    return out
