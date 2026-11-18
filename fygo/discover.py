"""Page « Découvrir FYGO » : fiche d'identité, histoire, guide, FAQ et recherche dans la documentation.

Tout ce qui peut être lu à la source l'est à chaque appel, rien n'est recopié à la main :
- versions et canal : fygo/version.py ; branche, dernier commit, étiquettes, historique : Git (lecture seule) ;
- dépôt distant : `[project] git_remote` (vide = « Non renseigné ») et `git remote` (aucun aujourd'hui). Renseigner ce champ
  n'envoie rien : aucune publication n'est jamais déclenchée par FYGO ;
- licence de FYGO : un fichier LICENSE / COPYING à la racine, ou `[project] license` ; sinon « Non définie » ;
- directives du propriétaire : titres datés de CLAUDE.md ; versions : docs/CHANGELOG.md ;
- guide : docs/GUIDE.md (commandes vérifiées par scripts/check-admin-guide.py docs/GUIDE.md) ; FAQ : docs/FAQ.md ;
- documents consultables : ceux de la base `fygo-docs` (contrôlée contre les secrets à l'indexation), et eux seuls.
Les modules, modèles, bases, composants, maturité et feuille de route viennent de /api/dashboard (fygo/dashboard.py).
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .version import ROOT, info as version_info

DOCS = ROOT / "docs"


def _git(*args: str) -> str:
    try:
        p = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=5)
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def license_info(cfg) -> dict:
    files = [p.name for p in ROOT.iterdir() if p.is_file() and re.match(r"(?i)^(licen[cs]e|copying)(\.|$)", p.name)]
    declared = (cfg.get("project.license", "") or "").strip() if cfg else ""
    if files or declared:
        return {"definie": True, "valeur": declared or files[0], "source": "fygo.toml [project] license" if declared else files[0]}
    return {"definie": False, "valeur": "Non définie", "source": "aucun fichier LICENSE ni COPYING à la racine, aucune licence déclarée"}


def identity(cfg) -> dict:
    v = version_info()
    remotes = sorted({l.split()[0] for l in _git("remote", "-v").splitlines() if l.strip()})
    declared = (cfg.get("project.git_remote", "") or "").strip() if cfg else ""
    last = _git("log", "-1", "--format=%h%x1f%ad%x1f%s", "--date=format:%Y-%m-%d %H:%M").split("\x1f")
    first = _git("log", "--reverse", "--format=%ad", "--date=short").split("\n")[0]
    return {
        "nom": "FYGO OS",
        "version": v,
        "depot_local": str(ROOT),
        "depot_distant": declared or "Non renseigné",
        "depot_distant_detail": ("déclaré dans fygo.toml [project] git_remote (information seulement : FYGO ne publie rien)" if declared
                                 else "aucun dépôt distant configuré" + (f" (remotes Git : {', '.join(remotes)})" if remotes else "")),
        "branche": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "dernier_commit": {"hash": last[0], "date": last[1], "sujet": last[2]} if len(last) == 3 else None,
        "premier_commit": first,
        "commits": int(_git("rev-list", "--count", "HEAD") or 0),
        "commits_assistant_ia": sum(1 for l in _git("log", "--format=%b").splitlines() if l.startswith("Co-Authored-By: Claude")),
        "licence": license_info(cfg),
    }


def history() -> dict:
    tags = []
    for l in _git("for-each-ref", "refs/tags", "--sort=creatordate",
                  "--format=%(refname:short)\x1f%(creatordate:short)\x1f%(subject)").splitlines():
        p = l.split("\x1f")
        if len(p) == 3:
            tags.append({"etiquette": p[0], "date": p[1], "titre": p[2]})
    days = {}
    for d in _git("log", "--format=%ad", "--date=short").splitlines():
        days[d] = days.get(d, 0) + 1
    versions = []
    ch = DOCS / "CHANGELOG.md"
    if ch.exists():
        cur = None
        for line in ch.read_text().splitlines():
            m = re.match(r"^## (\S+) — (.+)$", line)
            if m:
                cur = {"version": m.group(1), "quand": m.group(2), "points": []}
                versions.append(cur)
            elif cur is not None and line.startswith("- ") and len(cur["points"]) < 4:
                cur["points"].append(line[2:].strip())
    directives = []
    cl = ROOT / "CLAUDE.md"
    for line in (cl.read_text().splitlines() if cl.exists() else []):
        m = re.match(r"^## (Directive.+?)\s*\((propriétaire), (\d{4}-\d{2}-\d{2})\)", line)
        if m:
            directives.append({"titre": m.group(1).strip(), "date": m.group(3)})
    return {"etiquettes": tags, "commits_par_jour": [{"jour": k, "n": days[k]} for k in sorted(days)], "versions": versions,
            "directives": directives}


def _sections(path: Path, level: str) -> list[dict]:
    """Découpe un document Markdown en sections (titre de niveau `level`, corps)."""
    if not path.exists():
        return []
    out, cur = [], None
    for line in path.read_text().splitlines():
        if line.startswith(level + " ") and not line.startswith(level + "#"):
            cur = {"titre": line[len(level) + 1:].strip(), "texte": []}
            out.append(cur)
        elif cur is not None:
            cur["texte"].append(line)
    for s in out:
        s["texte"] = "\n".join(s["texte"]).strip()
        s["id"] = re.sub(r"[^a-z0-9]+", "-", s["titre"].lower().translate(str.maketrans("àâäéèêëîïôöùûüç", "aaaeeeeiioouuuc"))).strip("-")[:60]
    return out


def guide() -> list[dict]:
    return _sections(DOCS / "GUIDE.md", "##")


def faq() -> list[dict]:
    return _sections(DOCS / "FAQ.md", "###")


def readable_docs(system) -> list[str]:
    """Documents consultables depuis la page : ceux de la base fygo-docs (contrôlés contre les secrets à l'indexation)."""
    try:
        return sorted({d["name"] for d in system.knowledge.documents("fygo-docs")})
    except Exception:
        return []


def doc(system, name: str) -> str | None:
    if name not in readable_docs(system):
        return None
    for p in (DOCS / name, ROOT / name):
        if p.is_file() and p.resolve().parent in (DOCS.resolve(), ROOT.resolve()):
            return p.read_text()
    return None


def search(system, q: str, k: int = 6) -> dict:
    q = (q or "").strip()[:300]
    if not q:
        return {"resultats": []}
    try:
        r = system.knowledge.search(q, "fygo-docs", k=k)
    except Exception as e:                                       # base absente ou moteur indisponible : recherche lexicale seule
        try:
            r = system.knowledge.search(q, "fygo-docs", k=k, mode="lexical", rerank=False)
        except Exception:
            return {"resultats": [], "erreur": type(e).__name__}
    return {"resultats": [{"document": h["name"], "section": h["section"], "renvoi": h["cite"], "extrait": h["text"][:500]} for h in r["hits"]],
            "mode": r.get("mode"), "ms": r["timings"].get("total_ms")}


def payload(system) -> dict:
    from .dashboard import features
    return {"identite": identity(system.cfg), "histoire": history(), "guide": guide(), "faq": faq(), "documents": readable_docs(system),
            "fonctions_v02": features(),
            "assistant": system.cfg.get("intel.assistant_url", "http://127.0.0.1:8092")}
